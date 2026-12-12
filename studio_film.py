"""Versioned film planning, reference handoff, and imported-footage assembly."""
import math
from typing import Literal

from pydantic import Field, model_validator

import execution
import ollama_inference
import production
import studio
from studio_documents import Document

CAMERAS = {
    "pan": ("Pan", "Move the framing laterally and keep the established geometry."),
    "push": ("Push-in", "Close in on the subject without changing facial proportions."),
    "shoulder": ("Over the shoulder", "Keep a foreground shoulder and a separate subject plane."),
    "whip": ("Whip pan", "Use a brief motivated lateral move with a readable destination."),
    "side": ("Side tracking", "Follow the profile and keep contact with the ground visible."),
    "curve": ("S-curve tracking", "Follow a marked curved route with consistent drawn viewpoints."),
    "low": ("Low angle", "Use foreshortening drawn into the approved plate."),
    "pov": ("Point of view", "Anchor the foreground and show the destination in the same direction."),
    "arc": ("Arc shot", "Use sequential drawn viewpoints to carry the change in perspective."),
    "reverse": ("Reverse tracking", "Pull back as a stable frontal or three-quarter subject approaches."),
    "two": ("Two-shot", "Frame both characters and leave the interaction visible."),
    "crane": ("Crane-out", "Reveal the wider ending composition while maintaining the scene geography."),
}
CAMERA_IDS = tuple(CAMERAS)
VIDEO = {".mp4", ".mov", ".mkv", ".webm"}
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
AUDIO = {".wav", ".mp3", ".m4a", ".flac"}
Role = Literal["opening", "closing", "identity", "environment", "vehicle", "prop", "style", "audio"]


class Reference(Document):
    file: str = Field(min_length=1, max_length=150)
    role: Role
    label: str = Field(default="", max_length=100)
    observations: str = Field(default="", max_length=1500)
    provenance: str = Field(default="", max_length=500)
    source: str = Field(default="", max_length=150)
    shot: int | None = Field(default=None, ge=1, le=24)
    approved: bool = False

    @model_validator(mode="after")
    def right_media(self):
        path = production.filename(self.file)
        if self.source:
            production.filename(self.source)
            if self.file == self.source:
                raise ValueError("A derivative must point to a separate source")
        suffixes = AUDIO if self.role == "audio" else IMAGES
        if not any(path.lower().endswith(ext) for ext in suffixes):
            raise ValueError("Choose individual stills for visual references and an audio file for the audio role")
        if self.approved and (not self.observations.strip() or not self.provenance.strip()):
            raise ValueError("Approved references require observations and provenance or usage rights")
        return self


class Prop(Document):
    item: str = Field(min_length=1, max_length=80)
    owner: str = Field(min_length=1, max_length=80)
    position: str = Field(min_length=1, max_length=80)


class Shot(Document):
    frames: int = Field(default=120, ge=6, le=3600)
    place: str = Field(default="", max_length=150)
    action: str = Field(default="", max_length=400)
    consequence: str = Field(default="", max_length=240)
    start_pose: str = Field(default="", max_length=160)
    end_pose: str = Field(default="", max_length=160)
    screen: Literal["left", "right", "neutral"] = "neutral"
    light: str = Field(default="", max_length=80)
    camera: str = "pan"
    sound: str = Field(default="", max_length=160)
    props_before: list[Prop] = Field(default_factory=list, max_length=12)
    props_after: list[Prop] = Field(default_factory=list, max_length=12)
    footage: str = Field(default="", max_length=150)
    offset: float = Field(default=0, ge=0, le=86400)

    @model_validator(mode="after")
    def allowed_shot(self):
        if self.camera not in CAMERAS:
            raise ValueError("Choose a cinematic camera preset")
        if self.footage and not any(production.filename(self.footage).lower().endswith(ext) for ext in VIDEO):
            raise ValueError("Assembly needs an imported moving clip")
        for items in (self.props_before, self.props_after):
            names = [row.item.strip().casefold() for row in items]
            if any(not name for name in names) or len(set(names)) != len(names):
                raise ValueError("Each prop must have a unique name in each state")
        return self


class Film(Document):
    version: Literal[1] = 1
    title: str = Field(default="", max_length=100)
    idea: str = Field(default="", max_length=1800)
    story: str = Field(default="", max_length=900)
    goal: str = Field(default="", max_length=200)
    obstacle: str = Field(default="", max_length=200)
    response: str = Field(default="", max_length=200)
    payoff: str = Field(default="", max_length=200)
    style: str = Field(default="", max_length=1300)
    negative: str = Field(default="", max_length=500)
    seconds: float = Field(default=30, ge=1, le=120)
    fps: Literal[24, 30] = 24
    aspect: Literal["16:9", "9:16", "1:1"] = "16:9"
    take: Literal["edited", "continuous"] = "edited"
    references_mode: Literal["single", "multiple"] = "multiple"
    audio_mode: Literal["native", "silent", "native-music"] = "native"
    music: str = Field(default="", max_length=150)
    narration: str = Field(default="", max_length=150)
    media_rights: bool = False
    shots: list[Shot] = Field(default_factory=list, max_length=24)
    references: list[Reference] = Field(default_factory=list, max_length=16)

    @model_validator(mode="after")
    def valid_assets(self):
        if self.music and not any(production.filename(self.music).lower().endswith(ext) for ext in AUDIO):
            raise ValueError("Pick an audio asset for music")
        if self.narration and not any(production.filename(self.narration).lower().endswith(ext) for ext in AUDIO):
            raise ValueError("Pick an audio asset for narration")
        keys = [(ref.role, ref.shot) for ref in self.references if ref.role in {"opening", "closing"}]
        if len(keys) != len(set(keys)):
            raise ValueError("Use one opening and one closing still per shot")
        return self


class DraftArgs(Document):
    idea: str = Field(min_length=1, max_length=1800)
    seconds: float = Field(default=30, ge=1, le=120)
    fps: Literal[24, 30] = 24
    aspect: Literal["16:9", "9:16", "1:1"] = "16:9"
    take: Literal["edited", "continuous"] = "edited"
    count: int | None = Field(default=None, ge=1, le=24)
    local_ai: bool = False


class Beat(Document):
    place: str = Field(min_length=1, max_length=150)
    action: str = Field(min_length=1, max_length=400)
    consequence: str = Field(min_length=1, max_length=240)
    start_pose: str = Field(min_length=1, max_length=160)
    end_pose: str = Field(min_length=1, max_length=160)
    sound: str = Field(max_length=160)


class StoryProposal(Document):
    story: str = Field(min_length=1, max_length=900)
    goal: str = Field(min_length=1, max_length=200)
    obstacle: str = Field(min_length=1, max_length=200)
    response: str = Field(min_length=1, max_length=200)
    payoff: str = Field(min_length=1, max_length=200)
    beats: list[Beat] = Field(min_length=1, max_length=24)


def draft(request, project):
    frames = round(request.seconds * request.fps)
    count = 1 if request.take == "continuous" else request.count or (5 if request.seconds >= 24 else 3)
    if frames < count * 6 or frames > count * 3600:
        raise ValueError("Adjust shot count or duration to allow at least six frames and at most 3,600 frames per shot")
    values = request.model_dump(include={"idea", "seconds", "fps", "aspect", "take"})
    beats = [{} for _ in range(count)]
    evidence = None
    if request.local_ai:
        settings = ollama_inference.settings()
        result = ollama_inference.chat(
            settings.planning_model, "planning",
            f"Draft an original {count}-shot short film based on the following creative idea. Use exactly {count} beats. "
            "Return the story, goal, obstacle, response, payoff, and beats. Each beat needs place, action, consequence, "
            "start_pose, end_pose and sound. Keep the given idea and avoid invented outside references. "
            f"Editing: {request.take}. Estimated duration: {request.seconds} s.\nIdea: {request.idea}",
            config=settings, schema=StoryProposal, project=project,
        )
        proposed = result["structured"]
        beats = proposed.pop("beats")
        if len(beats) != count:
            raise ValueError("The local model returned the wrong shot count. Redraft or create a guided outline.")
        values.update(proposed)
        evidence = {"model": result["model"], "metrics": result["metrics"]}
    order = ("pan", "push", "side", "low", "crane") if request.seconds >= 24 else ("two", "push", "pan")
    values["shots"] = [Shot(frames=(frames * (index+1))//count-(frames * index)//count,
                            camera=order[index % len(order)], **description)
                       for index, description in enumerate(beats)]
    return Film.model_validate(values), evidence


def path(project):
    target = production.local_file(studio.existing(project), "film-v101.json")
    if target.resolve() != target:
        raise ValueError("Linked film project files are unavailable")
    return target


def state(project):
    return production.read(path(project), {"revision": 0, "film": Film().model_dump(), "digests": {}})


def assets(film):
    return set(filter(None, [film.music, film.narration, *(shot.footage for shot in film.shots),
                             *(item for ref in film.references for item in (ref.file, ref.source))]))


def prop_state(rows):
    return {row.item.strip().casefold(): (row.owner.strip(), row.position.strip()) for row in rows}


def review(film):
    timing = []
    problems = []
    warnings = []
    at = 0
    if not film.shots:
        problems.append("Add at least one shot.")
    if film.take == "continuous" and len(film.shots) != 1:
        problems.append("A continuous take must be a single imported clip and shot.")
    for index, shot in enumerate(film.shots):
        timing.append({"shot": index+1, "in_frame": at, "out_frame": at + shot.frames,
                       "start": at / film.fps, "end": (at + shot.frames) / film.fps})
        at += shot.frames
        before, after = prop_state(shot.props_before), prop_state(shot.props_after)
        if before.keys() != after.keys() and not shot.consequence.strip():
            problems.append(f"Shot {index+1} changes the tracked prop count without a stated consequence.")
        if index:
            prior = film.shots[index-1]
            if prop_state(prior.props_after) != before:
                problems.append(f"Shot {index+1} starts with a different prop state from the preceding shot.")
            if prior.screen != "neutral" and shot.screen not in ("neutral", prior.screen):
                warnings.append(f"Review screen direction at the cut into shot {index+1}.")
            if prior.light and shot.light and prior.light.casefold() != shot.light.casefold():
                warnings.append(f"Review the change in light at shot {index+1}.")
            if prior.place and shot.place and prior.place.casefold() != shot.place.casefold():
                warnings.append(f"Check the geographic transition into shot {index+1}.")
    if at != round(film.seconds * film.fps):
        problems.append(f"The shots total {at} frames. The selected duration needs {round(film.seconds * film.fps)}.")
    if any(ref.shot and ref.shot > len(film.shots) for ref in film.references):
        problems.append("A reference points to a shot outside this plan.")
    return {"timing": timing, "problems": problems, "warnings": warnings, "frames": at}


def prompts(film, digests):
    package = review(film)
    settings = {"aspect": film.aspect, "fps": film.fps, "duration": round(film.seconds * film.fps) / film.fps,
                "mode": film.references_mode, "engine": "Authorized media handoff",
                "constraints": "Verify the chosen engine's reference support and requested duration before submitting."}
    visual = film.style.strip() or "Preserve the line, palette and light of the approved plates."
    plates = [
        {"role": "identity", "prompt": f"Show the characters for {film.idea} in distinct silhouettes. Provide individual portrait, "
         f"front, profile and back references with consistent proportions and wardrobe. {visual}"},
        {"role": "environment", "prompt": f"Design an unoccupied wide location for {film.idea}. Establish the route, obstacle, "
         f"landmark and light direction. {visual}"},
        {"role": "prop", "prompt": f"Isolate the props or vehicles needed for {film.idea}. Show construction, scale and attachments. {visual}"},
    ]
    refs = [{"index": i, **entry.model_dump(), "sha256": digests.get(entry.file)}
            for i, entry in enumerate(film.references, 1)]
    acceptable = [ref for ref in refs if ref["approved"] and ref["sha256"]]
    issues = []
    if not all([film.idea.strip(), film.story.strip(), film.goal.strip(), film.obstacle.strip(),
                film.response.strip(), film.payoff.strip()]):
        issues.append("Write the story, goal, obstacle, response and payoff before finalizing the prompt.")
    if any(not shot.action.strip() or not shot.place.strip() or not shot.consequence.strip() for shot in film.shots):
        issues.append("Describe the place, action and consequence in each shot.")
    openings = [ref for ref in acceptable if ref["role"] == "opening" and ref["shot"] in (None, 1)]
    if film.references_mode == "single":
        if len(acceptable) != 1 or len(openings) != 1 or not film.take == "continuous" and len(film.shots) > 1:
            issues.append("Single-frame handoff needs one approved composed opening image and one shot.")
    elif (not any(ref["role"] == "identity" for ref in acceptable)
          or not any(ref["role"] == "environment" for ref in acceptable)
          or not openings):
        issues.append("Separate-reference handoff needs an approved opening image, identity and environment.")
    if len(acceptable) != len(refs):
        issues.append("Inspect each listed reference and record rights before finalizing the handoff.")
    shots = []
    for index, (shot, clock) in enumerate(zip(film.shots, package["timing"]), 1):
        references = [f'Reference {ref["index"]}' for ref in acceptable if ref["shot"] in (index, None)]
        before = "; ".join(f"{p.item} with {p.owner} ({p.position})" for p in shot.props_before)
        after = "; ".join(f"{p.item} with {p.owner} ({p.position})" for p in shot.props_after)
        shots.append(
            f'Shot {index} | {clock["start"]:.3f}–{clock["end"]:.3f}s | {CAMERAS[shot.camera][0]}\n'
            f"Place: {shot.place}. Opening pose: {shot.start_pose}. Action: {shot.action}. "
            f"Consequence: {shot.consequence}. Ending pose: {shot.end_pose}. Screen direction: {shot.screen}. "
            f"Light: {shot.light}. {CAMERAS[shot.camera][1]} Sound: {shot.sound}.\n"
            f"Prop state: {before or 'none tracked'} → {after or 'none tracked'}. "
            f"References: {', '.join(references) or 'pending'}. Repair: retain approved assets and redo this shot only."
        )
    master = None
    if not issues and not package["problems"]:
        rows = [f"Reference {ref['index']} · {ref['role']} · {ref['file']}: {ref['observations']}" for ref in acceptable]
        opening = next((ref for ref in openings if ref["shot"] == 1), openings[0])
        master = "\n\n".join([visual, "\n".join(rows), f"Start from the approved composition {opening['file']}.",
                              film.story, f"{film.take.title()} footage. Timing is an editorial target.",
                              *shots, f"Audio: {film.audio_mode}. Avoid: {film.negative or 'unrequested changes to identity or place'}.",
                              f"Finish with the agreed payoff. Keep the reference treatment throughout. {visual}"])
    return package | {"settings": settings, "plate_prompts": plates, "references": refs, "shots": shots,
                      "handoff_issues": issues, "master": master,
                      "qa": "Continuity checks compare written shot states. Review picture, sound and identity during playback."}


def media_facts(project, filename):
    meta = execution.probe(execution.src(project, filename))
    try:
        duration = float(meta["format"]["duration"])
    except (TypeError, ValueError, KeyError):
        duration = None
    if duration is not None and (not math.isfinite(duration) or duration <= 0):
        duration = None
    return meta["streams"], duration


def assemble(project, film, selected_shot=None):
    analysis = review(film)
    if analysis["problems"]:
        raise ValueError(" ".join(analysis["problems"]))
    if not film.media_rights:
        raise ValueError("Confirm rights and provenance for the supplied film media.")
    if selected_shot is not None and not 1 <= selected_shot <= len(film.shots):
        raise ValueError("Choose a shot from the saved film.")
    selected = film.shots if selected_shot is None else [film.shots[selected_shot-1]]
    width, height = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}[film.aspect]
    if selected_shot is not None:
        width, height = width // 2, height // 2
    if film.audio_mode == "native-music" and not film.music:
        raise ValueError("Choose an authorized music track for this mix.")
    audio = [{"file": film.music, "offset": 0, "gain": .25, "bus": "music"}] if film.audio_mode == "native-music" else []
    if film.narration and selected_shot is None:
        audio.append({"file": film.narration, "offset": 0, "gain": 1, "bus": "voice"})
    clips = []
    meta = {}
    for number, shot in enumerate(selected, selected_shot or 1):
        if not shot.footage:
            raise ValueError(f"Shot {number} needs actual imported moving footage.")
        if shot.footage not in meta:
            meta[shot.footage] = media_facts(project, shot.footage)
        streams, length = meta[shot.footage]
        duration = shot.frames / film.fps
        if not any(stream.get("codec_type") == "video" for stream in streams) or not length or shot.offset + duration > length + .005:
            raise ValueError(f"Shot {number} runs past the available imported video. Adjust its start or length.")
        clips.append({"file": shot.footage, "start": shot.offset, "duration": duration, "keep_audio": film.audio_mode != "silent"})
    if audio and not any(stream.get("codec_type") == "audio" for stream in media_facts(project, film.music)[0]):
        raise ValueError("The selected music track has no audio stream.")
    return {"version": 1, "width": width, "height": height, "fps": film.fps, "clips": clips, "audio": audio,
            "framing": "fit", "look": "neutral", "captions": [], "overlays": [],
            **({"mix": {"duck": "medium"}} if film.narration and audio[0]["bus"] == "music" and selected_shot is None else {})}
