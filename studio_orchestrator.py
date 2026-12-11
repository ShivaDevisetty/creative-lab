"""Project-scoped V10 requests and capability-based planning."""
import os
from pathlib import Path
import re
import shutil
from typing import Literal

from pydantic import Field, model_validator

import execution
import local_providers
import motion
import ollama_inference as inference
import production
import studio
from studio_documents import Document

Purpose = Literal["video", "advertisement", "cartoon", "logo", "graphic", "writing", "custom"]
Mode = Literal["hybrid", "auto", "manual", "multi-style", "combination"]
VISUAL = {".mp4", ".mov", ".mkv", ".webm", ".png", ".jpg", ".jpeg", ".webp"}
MOVING = {".mp4", ".mov", ".mkv", ".webm"}
AUDIO = MOVING | {".wav", ".mp3", ".m4a", ".flac"}
VIDEO_PURPOSES = {"video", "advertisement", "cartoon"}
LOOKS = ["neutral", "warm", "cool", "monochrome", "vivid", "soft"]
LOOK_NAMES = dict(zip(LOOKS, ["Natural", "Warm", "Cool", "Monochrome", "Vivid", "Soft"]))


class Requirement(Document):
    text: str = Field(default="", max_length=16000)
    mode: Mode = "hybrid"
    purpose: Purpose | None = None
    title: str = Field(default="", max_length=90)
    audience: str = Field(default="", max_length=180)
    style: str = Field(default="", max_length=1500)
    negative: str = Field(default="", max_length=1500)
    reference_notes: str = Field(default="", max_length=1500)
    final_notes: str = Field(default="", max_length=1500)
    caption: str = Field(default="", max_length=200)
    footage: list[str] = Field(default_factory=list, max_length=12)
    references: list[str] = Field(default_factory=list, max_length=8)
    reference_urls: list[str] = Field(default_factory=list, max_length=6)
    overlay: str = ""
    soundtrack: str = ""
    rights: bool = False
    duration: float | None = Field(default=None, ge=1, le=120)
    width: int | None = Field(default=None, ge=64, le=3840, multiple_of=2)
    height: int | None = Field(default=None, ge=64, le=3840, multiple_of=2)
    preview_count: int | None = Field(default=None, ge=1, le=6)
    preview_start: float = Field(default=0, ge=0, le=120)
    preview_length: float | None = Field(default=None, ge=.5, le=30)
    language: str = Field(default="auto", pattern=r"^(auto|[a-z]{2,3})$")
    format: Literal["auto", "mp4", "svg", "png", "txt", "md"] = "auto"
    quality: Literal["standard", "high"] = "standard"
    local_model: str = Field(default="", max_length=120)
    planning_model: str = Field(default="", max_length=120)

    @model_validator(mode="after")
    def validate_inputs(self):
        if (self.width is None) != (self.height is None):
            raise ValueError("Set both dimensions or leave both blank")
        for name in [*self.footage, *self.references, self.overlay, self.soundtrack]:
            if name:
                production.filename(name)
        if len(set(self.footage)) != len(self.footage) or len(set(self.references)) != len(self.references):
            raise ValueError("List each footage or reference file only once")
        if any(len(url) > 2048 or not url.startswith("https://") for url in self.reference_urls):
            raise ValueError("Reference notes accept HTTPS links up to 2,048 characters")
        return self


class Choices(Document):
    revision: int = Field(ge=1)
    engines: dict[str, str] = Field(default_factory=dict, max_length=8)
    profile: Literal["recommendations", "planning"] = "recommendations"


class Advice(Document):
    purpose: Purpose
    audience: str = Field(max_length=160)
    summary: str = Field(min_length=1, max_length=500)
    framing: Literal["fit", "fill", "defer"]


def model_services(draft, config):
    if os.getenv("STUDIO_LOCAL_INFERENCE") != "1":
        return {}
    status = local_providers.status("ollama")
    if not status.get("inference"):
        return {}
    available = {item["name"]: item for item in status["models"] if item.get("reviewed")}
    wanted = {"planning": draft.planning_model or config.planning_model,
              "writing": draft.local_model or config.writing_model, "vision": config.vision_model}
    return {role: name for role, name in wanted.items() if name in available and
            ("vision" if role == "vision" else "completion") in available[name]["capabilities"]}


def advise(draft, config, services, profile, project):
    if draft.mode == "manual" or os.getenv("STUDIO_LOCAL_INFERENCE") != "1":
        return None
    model = services.get("planning")
    if not model:
        return {"profile": profile, "warning": "Local model unavailable. Studio used capability rules."}
    detected = draft.purpose or intent(draft.text)
    prompt = (
        "Interpret this creative brief. Classify the primary deliverable as video, advertisement, cartoon, logo, graphic, writing or custom. "
        "A reel, clip or montage is video. A product ad is advertisement. A wordmark or logotype is logo. "
        "Use fit to preserve the full frame, fill to crop to the requested shape, or defer when unspecified. "
        "Preserve explicit user instructions. Audience can be empty. Return one JSON object with purpose, audience, summary and framing. "
        "Keep the summary under 300 characters. Do not include tools, URLs or actions. "
        + ("Confirmed production category: " + detected + ". " if detected != "custom" else "")
        + "\nCreative brief:\n" + draft.text
    )
    try:
        result = inference.chat(model, profile, prompt, config=config, schema=Advice, project=project)
    except ValueError as error:
        return {"model": model, "profile": profile, "warning": str(error)}
    return {"model": model, "profile": profile, "proposal": result["structured"], "metrics": result["metrics"]}


class QueueRequest(Document):
    revision: int = Field(ge=1)
    slot: int | None = Field(default=None, ge=1, le=6)


class VersionRequest(Document):
    variant: str = Field(pattern=r"^[a-f0-9]{32}$")
    approved: bool = False


class Annotation(Document):
    variant: str = Field(pattern=r"^[a-f0-9]{32}$")
    time: float = Field(ge=0, le=120)
    text: str = Field(min_length=1, max_length=2000)


class Combine(Document):
    base: str = Field(pattern=r"^[a-f0-9]{32}$")
    look: str = Field(pattern=r"^[a-f0-9]{32}$")
    audio: str = Field(pattern=r"^[a-f0-9]{32}$")
    captions: str = Field(pattern=r"^[a-f0-9]{32}$")


class Revision(Document):
    variant: str = Field(pattern=r"^[a-f0-9]{32}$")
    start: float = Field(ge=0, le=120)
    end: float = Field(gt=0, le=120)
    caption: str = Field(max_length=200)
    note: str = Field(default="", max_length=1000)


def intent(text):
    # A deliverable noun near the start takes precedence over mentions inside the brief.
    ranked = {
        "logo": r"\b(?:logo|logotype|wordmark)\b",
        "writing": r"\b(?:rewrite|proofread|write|writing|article|blog post|copyedit|script only)\b",
        "cartoon": r"\b(?:cartoon|animated character|character animation)\b",
        "advertisement": r"\b(?:ad(?:vertisement)?|product promo|commercial)\b",
        "video": r"\b(?:videos?|reels?|footage|documentary|montage|films?|timeline|shorts)\b",
        "graphic": r"\b(?:graphic|poster|image|illustration|social card|thumbnail)\b",
    }
    matches = [(match.start(), key) for key, pattern in ranked.items()
               if (match := re.search(pattern, text, flags=re.IGNORECASE))]
    return min(matches)[1] if matches else "custom"


def number_from_prompt(text, pattern, lower, upper):
    found = re.search(pattern, text, flags=re.IGNORECASE)
    if not found:
        return None
    value = float(found[1])
    return value if lower <= value <= upper else None


def dimensions(requirement, purpose):
    if requirement.width is not None:
        return requirement.width, requirement.height
    match = re.search(r"\b(\d{2,4})\s*[×x]\s*(\d{2,4})\b", requirement.text, re.IGNORECASE)
    if match:
        width, height = map(int, match.groups())
        if not (64 <= width <= 3840 and 64 <= height <= 3840 and width % 2 == height % 2 == 0):
            raise ValueError("Use even dimensions between 64 and 3840 pixels")
        return width, height
    sizes = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350)}
    for ratio, size in sizes.items():
        if re.search(r"\b" + ratio + r"\b", requirement.text):
            return size
    if purpose in {"logo", "graphic"}:
        return 1080, 1080
    if re.search(r"\b(?:vertical|reel|shorts|tiktok)\b", requirement.text, re.IGNORECASE):
        return 1080, 1920
    return 1920, 1080


def wants_no(requirement, terms):
    return bool(re.search(r"\b(?:no|without|omit|skip)\s+(?:any\s+)?(?:" + terms + r")\b",
                          requirement.text + " " + requirement.negative, flags=re.IGNORECASE))


def transcriber():
    path = os.getenv("STUDIO_WHISPER_MODEL")
    return bool(shutil.which("whisper-cli") and path and Path(path).is_file()
                and Path(path + ".approval.json").is_file())


def candidate(key, label, detail, ready, remediation="", score=90):
    return {"id": key, "name": label, "reason": detail, "ready": bool(ready),
            "remediation": "" if ready else remediation, "score": score if ready else None}


def row(key, label, options, choices, dependencies=()):
    options = sorted(options, key=lambda item: item["score"] or -1, reverse=True)
    ready = [item["id"] for item in options if item["ready"]]
    chosen = choices.get(key) if choices.get(key) in ready else next(iter(ready), None)
    return {"id": key, "purpose": label, "selected": chosen, "options": options, "depends_on": list(dependencies),
            "override_error": choices[key] + " is no longer eligible" if key in choices and choices[key] not in ready else ""}


def plan(draft, revision, overrides=None, *, assistance=None, services=None):
    """Return a bounded plan with explicit eligibility and human-visible constraints."""
    if not draft.text.strip():
        raise ValueError("Enter the original creative request first")
    overrides = overrides or {}
    services = services or {}
    proposal = (assistance or {}).get("proposal", {})
    purpose = draft.purpose or intent(draft.text)
    if purpose == "custom" and draft.purpose is None:
        purpose = proposal.get("purpose", purpose)
    is_video = purpose in VIDEO_PURPOSES
    ffmpeg = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    raster = bool(shutil.which("node") and (motion.ROOT / "studio-web/node_modules/@resvg/resvg-js/package.json").is_file())
    duration = draft.duration
    count = draft.preview_count
    width, height = (None, None) if purpose in {"writing", "custom"} else dimensions(draft, purpose)
    if is_video:
        duration = duration or number_from_prompt(draft.text, r"\b(\d+(?:\.\d+)?)\s*[- ]?\s*(?:seconds?|secs?|s)\b", 1, 120) or 8
        explicit = number_from_prompt(draft.text, r"\b([1-6])\s+(?:playable\s+)?(?:previews?|variations?)\b", 1, 6)
        count = count or int(explicit or 4)
    else:
        duration, count = None, 1
    output = draft.format if draft.format != "auto" else ("mp4" if is_video else "txt" if purpose == "writing" else "svg")

    stages = []
    blockers = []
    advisories = []
    if (assistance or {}).get("warning"):
        advisories.append("Model assistance unavailable. " + assistance["warning"])
    if draft.reference_urls:
        advisories.append("Reference links are stored for handoff. Import authorized media into the project for local analysis.")
    if draft.footage or draft.references:
        if not draft.rights:
            blockers.append("Confirm that you can use the selected project media.")
        vision = services.get("vision")
        visual = any(Path(name).suffix.lower() in VISUAL for name in [*draft.references, *draft.footage])
        stages.append(row("reference", "Measure reference footage", [
            candidate("ffmpeg-analysis", "FFmpeg scene analysis", "Sample cut candidates, colors and audio timing locally.",
                      ffmpeg, "Install FFmpeg and ffprobe."),
            candidate("ollama-vision", "FFmpeg + " + (vision or "local vision model"),
                      "Add model observations about up to two sampled images or keyframes to the measured report.",
                      ffmpeg and vision and visual and draft.rights,
                      "Enable offline Ollama, select an installed reviewed vision model and authorize a visual source.",
                      score=96 if draft.references and draft.mode != "manual" else 86)
        ], overrides))
    if is_video:
        if purpose != "cartoon" and not draft.footage:
            blockers.append("Select project footage or stills for this video.")
        if any(Path(name).suffix.lower() not in VISUAL for name in draft.footage):
            blockers.append("Footage must be a video or a supported still image.")
        if not wants_no(draft, "captions?|subtitles?") and re.search(r"\b(transcribe|transcription|speech to text)\b", draft.text, flags=re.I):
            stages.append(row("speech", "Transcribe the selected footage", [
                candidate("whisper-cpp", "whisper.cpp", "Create timestamped local captions using an approved model.", transcriber(),
                          "Configure whisper-cli and STUDIO_WHISPER_MODEL with its matching approval record.")
            ], overrides, ("reference",) if stages else ()))
        if purpose == "cartoon":
            stages.append(row("intro", "Animate an original character", [
                candidate("studio-cartoon", "Creative Lab vector animation", "Render an original, stylized moving character with editable motion parameters.",
                          ffmpeg and bool(motion.motion_backend()), "Install FFmpeg and the Studio rasterizer.")
            ], overrides))
        elif purpose == "advertisement" or re.search(r"\b(?:intro|title card|animated title)\b", draft.text, flags=re.I):
            stages.append(row("intro", "Build a title sequence", [
                candidate("studio-motion", "Creative Lab motion", "Render an animated SVG title and compose it with your footage.",
                          ffmpeg and bool(motion.motion_backend()), "Install FFmpeg and the Studio rasterizer.", score=94),
                candidate("resvg-title", "resvg title card", "Rasterize a static title card for the same video slot.",
                          ffmpeg and raster, "Install the frontend dependencies.", score=82),
            ], overrides))
        suggested = proposal.get("framing")
        if re.search(r"\b(?:uncropped|no crop|preserve (?:the )?(?:full|whole) frame|padding)\b", draft.text + " " + draft.negative, re.I):
            suggested = "fit"
        stages.append(row("edit", "Frame and render the video", [
            candidate("ffmpeg-fit", "FFmpeg fit", "Keeps the complete frame with padding when aspect ratios differ.", ffmpeg,
                      "Install FFmpeg and ffprobe.", score=98 if suggested == "fit" else 96 if purpose == "video" else 91),
            candidate("ffmpeg-fill", "FFmpeg fill", "Fills the frame with a centered crop for footage with room around the subject.", ffmpeg,
                      "Install FFmpeg and ffprobe.", score=98 if suggested == "fill" else 96 if purpose == "advertisement" else 86),
        ], overrides, [item["id"] for item in stages]))
        if output != "mp4":
            blockers.append("Choose MP4 for this production.")
        if draft.preview_start >= duration:
            blockers.append("The preview start must fall inside the requested duration.")
    elif purpose in {"logo", "graphic"}:
        if output == "svg":
            options = [candidate("studio-svg", "Editable SVG", "Build a self-contained vector design without fonts or network downloads.", True)]
        elif output == "png":
            options = [candidate("resvg-design", "resvg", "Export the editable vector design as local PNG.", raster,
                                 "Install the Studio frontend dependencies.")]
        else:
            options = []
            blockers.append("Choose SVG or PNG for a graphic.")
        stages.append(row("design", "Compose and export a design", options, overrides))
    elif purpose == "writing":
        if output not in {"txt", "md"}:
            blockers.append("Choose text or Markdown for a writing request.")
        model = services.get("writing")
        local_model_ready = draft.rights and bool(model)
        stages.append(row("write", "Review and format supplied text", [
            candidate("studio-editorial", "Local editorial checks", "Preserve the supplied text and report suggestions for review.", True),
            candidate("ollama-editorial", model or "Ollama writing", "Draft text with the configured local writing model.",
                      local_model_ready,
                      "Enable offline Ollama, confirm rights and select a reviewed writing model.", score=96),
        ], overrides))
    else:
        blockers.append("Describe the expected artifact or choose a deliverable under constraints.")

    for stage in stages:
        if not stage["selected"]:
            blockers.append(stage["purpose"] + " has no eligible engine.")
        if stage["override_error"]:
            advisories.append(stage["override_error"] + ". Review the updated recommendation.")
    if (draft.overlay or draft.soundtrack) and not draft.rights:
        blockers.append("Confirm your rights to the selected overlay and soundtrack.")
    if draft.overlay and Path(draft.overlay).suffix.lower() not in VISUAL:
        blockers.append("Select a supported image or video for the overlay.")
    if draft.soundtrack and Path(draft.soundtrack).suffix.lower() not in AUDIO:
        blockers.append("Select supported audio for the soundtrack.")
    return {"revision": revision, "planner": ("Ollama · " + assistance["model"] if proposal else "Local capability rules"),
            "assistance": assistance, "models": services, "purpose": purpose, "output": output,
            "duration": duration, "width": width, "height": height, "count": count, "stages": stages,
            "blockers": list(dict.fromkeys(blockers)), "advisories": advisories,
            "assumptions": {"audience": draft.audience or proposal.get("audience") or "Unspecified", "dimensions": "Explicit or inferred from request and purpose",
                            "keep_audio": not wants_no(draft, "audio|sound|music"), "quality": draft.quality}}


def state_path(project):
    path = production.local_file(studio.existing(project), "production-v10.json")
    if path.resolve() != path:
        raise ValueError("Linked production settings are unavailable")
    return path


def state(project):
    return production.read(state_path(project), {"version": 1, "revision": 0, "draft": Requirement().model_dump(),
                                                "plan": None, "history": [], "annotations": [], "choices": {}})


def save(project, data):
    production.save(state_path(project), data)


def inputs(project, draft):
    return {name: execution.src(project, name) for name in dict.fromkeys(
        [*draft.footage, *draft.references, *filter(None, [draft.overlay, draft.soundtrack])])}


def current(project, revision):
    snapshot = state(project)
    if snapshot["revision"] != revision or not snapshot["plan"]:
        raise ValueError("The requirement changed. Analyze the latest revision before continuing.")
    return snapshot
