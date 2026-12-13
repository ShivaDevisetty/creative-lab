"""Creative Lab production tools: one typed contract for the local API, the CLI, the MCP server and chat.

Every tool validates its arguments with a schema and runs a fixed, existing production operation (the render queue,
narration, ComfyUI workflows, the reel pipeline). No tool runs a shell command or code supplied by a model.
"""
import json
import random
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

import brand_kits
import comfy
import production
import studio

SLUG = r"^[a-z0-9][a-z0-9-]{0,62}$"
NAME = r"^[A-Za-z0-9][A-Za-z0-9 ._()-]{0,127}$"
LOGO_STYLE = ("one single flat vector logo mark, centered on a plain white background, simple bold shapes, minimal, "
              "high contrast, professional brand identity, symbol only without any lettering, no mockup, no photo")
# SDXL cannot spell, so logo marks are drawn without text; the name is set as real type in the logo editor.
LOGO_NEGATIVE = "text, letters, words, typography, lettering, writing, caption, multiple logos, grid, collage, set, sheet, pattern, " + comfy.NEGATIVE


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateProject(Args):
    title: str = Field(min_length=1, max_length=80)


class GenerateImage(Args):
    kit: str = Field(default="", pattern=r"^$|^[a-z0-9][a-z0-9-]{0,39}$", description="Brand kit to follow (slug); empty for none")
    project: str = Field(pattern=SLUG)
    prompt: str = Field(min_length=3, max_length=1500)
    aspect: Literal["1:1", "16:9", "9:16", "4:5", "3:2", "2:3"] = "1:1"
    count: int = Field(default=1, ge=1, le=4)
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)
    steps: int = Field(default=28, ge=8, le=50)


class EditImage(Args):
    project: str = Field(pattern=SLUG)
    source: str = Field(pattern=NAME, description="An image in the project's source or exports folder")
    prompt: str = Field(min_length=3, max_length=1500, description="What the whole edited image should show")
    strength: float = Field(default=.5, ge=.15, le=1, description="How much may change: low keeps the composition")
    region: list[float] | None = Field(default=None, min_length=4, max_length=4,
                                       description="Only change this box: x, y, width, height as fractions of the image")
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)
    count: int = Field(default=1, ge=1, le=4)


class GenerateLogo(Args):
    kit: str = Field(default="", pattern=r"^$|^[a-z0-9][a-z0-9-]{0,39}$", description="Brand kit to follow (slug); empty for none")
    project: str = Field(pattern=SLUG)
    brand: str = Field(min_length=1, max_length=60)
    idea: str = Field(default="", max_length=400)
    colors: str = Field(default="", max_length=120)
    count: int = Field(default=4, ge=1, le=4)


class GenerateVideo(Args):
    kit: str = Field(default="", pattern=r"^$|^[a-z0-9][a-z0-9-]{0,39}$", description="Brand kit to follow (slug); empty for none")
    project: str = Field(pattern=SLUG)
    prompt: str = Field(min_length=3, max_length=1500)
    aspect: Literal["16:9", "9:16", "1:1"] = "16:9"
    seconds: float = Field(default=3, ge=1, le=5)
    reference: str | None = Field(default=None, pattern=NAME, description="Optional photo to animate: it becomes the first frame")
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)


class CreateReel(Args):
    kit: str = Field(default="", pattern=r"^$|^[a-z0-9][a-z0-9-]{0,39}$", description="Brand kit to follow (slug); empty for none")
    project: str = Field(pattern=SLUG)
    brief: str = Field(min_length=3, max_length=4000)
    seconds: int = Field(default=30, ge=10, le=120)
    aspect: Literal["9:16", "16:9", "1:1", "4:5"] = "9:16"
    voice: str | None = Field(default=None, pattern=r"^[ab][fm]_[a-z]{2,20}$", description="Kokoro voice; default: the kit's or af_heart")
    captions: bool = True
    visuals: Literal["generated", "cards"] = "generated"
    provider: str = Field(default="ollama", max_length=40)
    model: str = Field(default="", max_length=200)
    series: str = Field(default="", pattern=r"^[a-z0-9-]{0,40}$")
    plan: dict | None = None
    editable: list[int] | None = Field(default=None, max_length=14, description="With a plan: scene numbers whose narration may be reworded to fit the length")
    sources: list[str] = Field(default_factory=list, max_length=20, description="References for the facts in the brief; kept with the reel")
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)


class GenerateVoice(Args):
    project: str = Field(pattern=SLUG)
    text: str = Field(min_length=1, max_length=8000)
    voice: str = Field(default="af_heart", pattern=r"^[ab][fm]_[a-z]{2,20}$")
    speed: float = Field(default=1.0, ge=.5, le=2)


class Write(Args):
    request: str = Field(min_length=1, max_length=8000)
    provider: str = Field(default="ollama", max_length=40)
    model: str = Field(default="", max_length=200)


class JobRef(Args):
    job: str = Field(pattern=r"^[a-f0-9]{32}$")


class SearchAssets(Args):
    project: str = Field(pattern=SLUG)
    query: str = Field(default="", max_length=200)


class ExportProject(Args):
    project: str = Field(pattern=SLUG)


def output_name(prefix, suffix):
    return f"{prefix}-{time.strftime('%Y%m%d-%H%M%S')}-{random.randrange(16**4):04x}{suffix}"


def project_file(project, name):
    """A project image by name, from source or exports; exports are copied into source so jobs can read them."""
    base = studio.existing(project)
    for folder in ("source", "exports"):
        path = production.local_file(studio.directory(base, folder), name)
        if path.is_file() and path.resolve() == path:
            if folder == "exports":
                target = production.local_file(studio.directory(base, "source"), name)
                if not target.exists():
                    shutil.copyfile(path, target)
            return name
    raise ValueError(f"{name} is not in this project")


def png_mask(width, height, box):
    """Greyscale PNG, white inside box (x0, y0, x1, y1 in pixels), black elsewhere: standard library only."""
    import struct, zlib
    x0, y0, x1, y1 = box
    inside = b"\0" + b"\0" * x0 + b"\xff" * (x1 - x0) + b"\0" * (width - x1)
    outside = b"\0" + b"\0" * width
    raw = b"".join(inside if y0 <= y < y1 else outside for y in range(height))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def mask_file(project, source, region):
    """A white box on black, the size of the source image, saved as a source asset for a region edit."""
    import execution
    base = studio.directory(studio.existing(project), "source")
    video = next(s for s in execution.probe(production.local_file(base, source))["streams"] if s.get("codec_type") == "video")
    width, height = int(video["width"]), int(video["height"])
    x, y, w, h = region
    if not (0 <= x < 1 and 0 <= y < 1 and 0 < w <= 1 - x + 1e-6 and 0 < h <= 1 - y + 1e-6):
        raise ValueError("The region must lie inside the image")
    box = (round(x * width), round(y * height), min(width, round((x + w) * width)), min(height, round((y + h) * height)))
    name = output_name("mask", ".png")
    production.local_file(base, name).write_bytes(png_mask(width, height, box))
    return name


def need(kind):
    state = comfy.status()
    if not state["installed"]:
        raise ValueError("Local generation needs ComfyUI. Install it in Settings > Generation Engines.")
    if not state[f"{kind}_ready"]:
        raise ValueError(f"Local {kind} generation needs the approved {'SDXL' if kind == 'image' else 'Wan 2.1 VACE'} model pack.")


def jobs_payload(rows, kind, extra=None):
    return {"jobs": [{"id": r["id"], "output": r["output"], "status": r["status"], "kind": kind, **(extra or {})} for r in rows]}


def run(name, raw, queue):
    """Validate and run one tool. queue: the Studio job queue (studio_jobs.Queue)."""
    model = TOOLS[name][0]
    a = model.model_validate(raw)
    if name == "create_project":
        slug = re.sub(r"[^a-z0-9]+", "-", a.title.lower()).strip("-")[:40] or "project"
        slug = f"{slug}-{random.randrange(16**4):04x}"
        studio.new(slug)
        with queue.db() as db:
            db.execute("INSERT INTO projects(slug,title) VALUES(?,?)", (slug, a.title))
        return {"project": slug, "title": a.title}
    if name in ("generate_image", "edit_image", "generate_logo"):
        need("image")
        studio.existing(a.project)
        seed = a.seed if getattr(a, "seed", None) is not None else random.randrange(2**31)
        kit = brand_kits.load(a.kit) if getattr(a, "kit", "") else None
        if name == "generate_logo":
            idea = re.sub(re.escape(a.brand), "the brand", a.idea, flags=re.I) if a.brand.strip() else a.idea
            # The name stays out of the prompt: SDXL turns any name into misspelt lettering.
            colors = a.colors or (brand_kits.color_words(kit) if kit else "")
            prompt = f"Logo symbol. {idea}. {('Colours: ' + colors + '.') if colors else ''} {LOGO_STYLE}"
            params = [{"prompt": prompt[:1500], "aspect": "1:1", "seed": seed + n, "negative": brand_kits.negative(kit, LOGO_NEGATIVE)}
                      for n in range(a.count)]
        elif name == "edit_image":
            source = project_file(a.project, a.source)
            mask = mask_file(a.project, source, a.region) if a.region else None
            params = [{"prompt": a.prompt, "aspect": "1:1", "seed": seed + n, "source": source, "mask": mask,
                       "denoise": a.strength if not mask else max(a.strength, .75)} for n in range(a.count)]
        else:
            params = [{"prompt": brand_kits.prompt(kit, a.prompt)[:1500], "aspect": a.aspect, "seed": seed + n, "steps": a.steps,
                       "negative": brand_kits.negative(kit, comfy.NEGATIVE)} for n in range(a.count)]
        rows = queue.submit_many(a.project, [{"operation": "generate-image", "output": output_name("image", ".png"), "params": p}
                                             for p in params])
        return jobs_payload(rows, "image", {"engine": "SDXL base 1.0 via ComfyUI (local)", "seed": seed, "prompt": params[0]["prompt"],
                                            **({"logo": a.brand, "kit": a.kit} if name == "generate_logo" else {})})
    if name == "vectorize_logo":
        import logo_vector
        source = production.local_file(studio.directory(studio.existing(a.project), "exports"), a.source)
        if not source.is_file():
            source = project_file(a.project, a.source)
        kit = brand_kits.load(a.kit) if a.kit else None
        report = logo_vector.export(source, studio.directory(studio.existing(a.project), "exports"), name=a.name, kit=kit, colors=a.colors)
        record = production.state(a.project) / "logo-vectors"
        record.mkdir(exist_ok=True)
        production.save(record / f"{Path(a.source).stem}.json", report)
        return report
    if name == "generate_video":
        need("video")
        studio.existing(a.project)
        seed = a.seed if a.seed is not None else random.randrange(2**31)
        kit = brand_kits.load(a.kit) if a.kit else None
        params = {"prompt": brand_kits.prompt(kit, a.prompt)[:1500], "aspect": a.aspect, "seconds": a.seconds, "seed": seed,
                  "reference": project_file(a.project, a.reference) if a.reference else None}
        if kit and kit.avoid:
            params["negative"] = brand_kits.negative(kit, comfy.VIDEO_NEGATIVE)
        rows = [queue.submit(a.project, {"operation": "generate-video", "output": output_name("video", ".mp4"), "params": params})]
        return jobs_payload(rows, "video", {"engine": "Wan 2.1 VACE 1.3B via ComfyUI (local)", "seed": seed, "prompt": a.prompt})
    if name == "create_reel":
        studio.existing(a.project)
        params = a.model_dump(exclude={"project"})
        params["seed"] = a.seed if a.seed is not None else random.randrange(2**31)
        params["voice"] = a.voice or (brand_kits.load(a.kit).narration.voice if a.kit else "af_heart")
        params["series"] = a.series or f"reel-{random.randrange(16**6):06x}"
        for optional in ("plan", "editable"):
            if params[optional] is None:
                params.pop(optional)
        rows = [queue.submit(a.project, {"operation": "reel", "output": output_name("reel", ".mp4"), "params": params})]
        return jobs_payload(rows, "video", {"engine": "reel pipeline", "series": params["series"], "seed": params["seed"]})
    if name == "enhance_media":
        import enhance
        source = project_file(a.project, a.source)
        facts = enhance.plan(production.local_file(studio.directory(studio.existing(a.project), "source"), source), a.upscale, a.interpolate)
        suffix = ".png" if facts["still"] else ".mp4"
        rows = [queue.submit(a.project, {"operation": "enhance", "output": output_name("enhanced", suffix),
                                         "params": {"source": source, "upscale": a.upscale, "interpolate": a.interpolate}})]
        return jobs_payload(rows, "image" if facts["still"] else "video",
                            {"engine": " + ".join(filter(None, ["Real-ESRGAN x4plus via ComfyUI" if a.upscale > 1 else "",
                                                                "FFmpeg motion interpolation" if a.interpolate else ""]))})
    if name == "generate_voice":
        import narration
        studio.existing(a.project)
        doc = narration.Narration(voice=a.voice, speed=a.speed, sentences=[narration.Sentence(text=t) for t in narration.split(a.text)])
        if not narration.status()["ready"]:
            raise ValueError("Kokoro is not installed and approved on this machine")
        rows = [queue.submit(a.project, {"operation": "narration", "output": output_name("narration", ".wav"),
                                         "params": {"narration": doc.model_dump()}})]
        return jobs_payload(rows, "audio", {"engine": f"Kokoro-82M ({a.voice}), local"})
    if name == "write":
        import providers
        answer = providers.chat(a.provider, [{"role": "user", "content": a.request}], model=a.model, purpose="writing")
        return {"text": answer["text"], "provider": answer["provider"], "model": answer["model"]}
    if name == "get_job_status":
        job = queue.get(a.job)
        return {k: job.get(k) for k in ("id", "project", "status", "phase", "progress", "output", "error")}
    if name == "cancel_job":
        queue.cancel(queue.get(a.job)["id"])
        return {"cancelled": a.job}
    if name == "search_assets":
        base = studio.existing(a.project)
        notes = production.read(production.state(a.project) / "auto-broll.json", {})
        words = a.query.lower().split()
        rows = []
        for folder in ("source", "exports"):
            for path in sorted(studio.directory(base, folder).glob("*")):
                text = (path.name + " " + str((notes.get(path.name) or {}).get("description", ""))).lower()
                if path.is_file() and not path.name.startswith("v8-stage-") and all(w in text for w in words):
                    rows.append({"folder": folder, "name": path.name, "bytes": path.stat().st_size,
                                 "description": (notes.get(path.name) or {}).get("description", "")})
        return {"assets": rows[:200]}
    if name == "export_project":
        studio.existing(a.project)
        rows = [queue.submit(a.project, {"operation": "project-bundle", "output": output_name("bundle", ".zip"), "params": {}})]
        return jobs_payload(rows, "file")
    raise ValueError("Unknown tool")


class VectorizeLogo(Args):
    project: str = Field(pattern=SLUG)
    source: str = Field(pattern=NAME, description="A generated logo image in the project")
    name: str = Field(default="", max_length=60, description="Brand name for the editable lockup; empty for the mark only")
    kit: str = Field(default="", pattern=r"^$|^[a-z0-9][a-z0-9-]{0,39}$", description="Brand kit for colours and typography")
    colors: int = Field(default=8, ge=2, le=16, description="Most colours to trace")


class EnhanceMedia(Args):
    project: str = Field(pattern=SLUG)
    source: str = Field(pattern=NAME, description="An image or video in the project")
    upscale: Literal[1, 2, 4] = Field(default=2, description="Real-ESRGAN upscale factor; 1 for none")
    interpolate: bool = Field(default=False, description="Video only: double the frame rate with motion-compensated interpolation")


TOOLS = {
    "create_project": (CreateProject, "Create a project folder for new work."),
    "generate_image": (GenerateImage, "Generate images from a prompt with SDXL (local, ComfyUI)."),
    "edit_image": (EditImage, "Edit an image: image-to-image, or regenerate only a box region."),
    "generate_logo": (GenerateLogo, "Generate logo concepts with SDXL (local)."),
    "vectorize_logo": (VectorizeLogo, "Trace a logo image into SVG paths (VTracer): transparent PNG, colour variants and an editable lockup."),
    "generate_video": (GenerateVideo, "Generate a short video clip with Wan 2.1 VACE 1.3B (local); optional photo to animate (used as the first frame)."),
    "create_reel": (CreateReel, "Create a narrated, captioned reel from a brief, or re-render one from a revised plan."),
    "enhance_media": (EnhanceMedia, "Optional: upscale an image or short video with Real-ESRGAN and/or double a video's frame rate; "
                                    "writes a before/after comparison."),
    "generate_voice": (GenerateVoice, "Narrate text with Kokoro (local)."),
    "write": (Write, "Write or revise text with the chosen AI provider."),
    "get_job_status": (JobRef, "Read a job's status and output."),
    "cancel_job": (JobRef, "Cancel a queued or running job."),
    "search_assets": (SearchAssets, "Find project assets by name or description."),
    "export_project": (ExportProject, "Bundle a project's files into a zip export."),
}


def catalog():
    return [{"name": name, "description": text, "input_schema": model.model_json_schema()} for name, (model, text) in TOOLS.items()]


def register(app, queue):
    from fastapi.concurrency import run_in_threadpool

    @app.get("/api/tools")
    def tools_catalog():
        return catalog()

    @app.get("/api/generation-engines")
    def generation_engines():
        import siglip
        return [comfy.status(), siglip.status()]

    @app.post("/api/tools/{name}")
    async def tools_run(name: str, body: dict):
        if name not in TOOLS:
            raise ValueError("Unknown tool")
        return await run_in_threadpool(run, name, body, queue())


def call(name, arguments, base="http://127.0.0.1:8765"):
    """Run one tool through the running local Studio (loopback only), so the CLI, MCP and the browser share one queue."""
    import http.cookiejar
    import urllib.error
    import urllib.request
    if not re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?$", base):
        raise ValueError("Creative tools only call a loopback Studio")
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    opener.open(base + "/", timeout=10).read()  # session cookie
    request = urllib.request.Request(f"{base}/api/tools/{name}", data=json.dumps(arguments).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "X-Studio-Request": "1"})
    try:
        return json.loads(opener.open(request, timeout=900).read())
    except urllib.error.HTTPError as error:
        raise ValueError(json.loads(error.read() or b"{}").get("detail", f"Studio returned {error.code}")) from None


if __name__ == "__main__":  # python creative_tools.py list | call NAME '{json}' (calls the running local Studio)
    if sys.argv[1:2] == ["list"]:
        print(json.dumps([t["name"] for t in catalog()], indent=2))
    elif sys.argv[1:2] == ["call"] and len(sys.argv) == 4:
        print(json.dumps(call(sys.argv[2], json.loads(sys.argv[3])), indent=2))
    else:
        print("usage: creative_tools.py list | call NAME JSON")
