"""FFmpeg finishing operations with decoded output validation."""
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from pydantic import Field
from typing import Literal

import execution
import production
import studio_film
from studio_documents import Document


class KeyRequest(Document):
    source: str = Field(min_length=1, max_length=150)
    color: Literal["green", "blue"] = "green"
    similarity: float = Field(default=.23, ge=.01, le=.65)
    softness: float = Field(default=.08, ge=0, le=.35)
    despill: bool = True
    rights: bool = False


class SoundRequest(Document):
    source: str = Field(min_length=1, max_length=150)
    threshold: int = Field(default=-36, ge=-70, le=-12)
    pause: float = Field(default=.12, ge=.06, le=4)


class CompositeRequest(KeyRequest):
    background: str = Field(min_length=1, max_length=150)
    aspect: Literal["16:9", "9:16", "1:1"] = "9:16"


class CameraRequest(Document):
    source: str = Field(min_length=1, max_length=150)
    camera: str = "pan"
    seconds: int = Field(default=3, ge=1, le=12)
    direction: Literal["left", "right"] = "right"
    strength: float = Field(default=.6, ge=.1, le=1)


# 2D plate motion uses the supplied drawing. A fixed preset demonstrates framing only.
CAMERA_MOVES = {
    "pan": "lateral", "push": "in", "shoulder": "lateral", "whip": "whip",
    "side": "lateral", "curve": "curve", "low": "fixed", "pov": "approach",
    "arc": "fixed", "reverse": "out", "two": "in", "crane": "crane",
}
OPERATIONS = {"film-v101", "key-v101", "composite-v101", "levels-v101", "camera-v101"}


def tools():
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        raise ValueError("Install FFmpeg and ffprobe before starting this job.")


def verify_sources(project, digests):
    for name, expected in digests.items():
        if production.digest(execution.src(project, name)) != expected:
            raise ValueError(f"The source changed after approval: {name}")


def media_dimensions(path):
    probe = execution.probe(path)
    stream = next((row for row in probe["streams"] if row.get("codec_type") == "video"), None)
    if not stream:
        raise ValueError("The source has no visual stream.")
    width, height = int(stream["width"]), int(stream["height"])
    if not (32 <= width <= 3840 and 32 <= height <= 3840 and width * height <= 8294400):
        raise ValueError("Use a source between 32 and 3,840 pixels per side.")
    raw = probe["format"].get("duration")
    seconds = float(raw) if raw not in (None, "N/A") else None
    return width, height, seconds


def key_type(path):
    if path.suffix.lower() in studio_film.IMAGES:
        return ".png"
    if path.suffix.lower() in studio_film.VIDEO:
        return ".webm"
    raise ValueError("Choose a supported still or video with a green or blue backdrop.")


def verify_alpha(path, at):
    codec = ["-c:v", "libvpx-vp9"] if path.suffix == ".webm" else []
    data = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-threads", "2", "-filter_threads", "2",
                           "-ss", str(at), *codec, *execution.media_input(path), "-an", "-frames:v", "1",
                           "-vf", "alphaextract,scale=48:48:flags=area", "-pix_fmt", "gray",
                           "-f", "rawvideo", "pipe:1"], capture_output=True, check=True, timeout=30)
    if len(data.stdout) != 48 * 48 or min(data.stdout) > 160 or max(data.stdout) < 210:
        raise ValueError("The sampled output lacks a usable foreground or cutout. Check key color and similarity.")


def key_media(project, params, out, progress):
    source = execution.src(project, params["source"])
    width, height, seconds = media_dimensions(source)
    kind = key_type(source)
    if out.suffix != kind:
        raise ValueError("The selected alpha output does not match the source.")
    green = params["color"] == "green"
    key = "0x00FF00" if green else "0x0000FF"
    visual = f"format=rgba,colorkey={key}:{params['similarity']}:{params['softness']}"
    if params["despill"]:
        visual += ",despill=type=" + ("green" if green else "blue")
    args = ["-threads", "2", "-filter_threads", "2", *execution.media_input(source), "-map", "0:v:0", "-vf", visual]
    progress(None, None, "Keying the source and checking decoded alpha")
    if kind == ".png":
        execution.ff(args + ["-frames:v", "1", "-c:v", "png", "-threads", "1", "-pix_fmt", "rgba", out])
        verify_alpha(out, 0)
    else:
        if seconds is None or not .2 <= seconds <= 45 or width % 2 or height % 2:
            raise ValueError("Use an even-sized 0.2–45 second video for transparent WebM.")
        execution.ff(args + ["-map", "0:a:0?", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0",
                             "-threads", "2", "-row-mt", "1", "-deadline", "good", "-cpu-used", "4",
                             "-crf", "26", "-b:v", "0", "-c:a", "libopus", out])
        for at in (0, seconds * .45, seconds * .85):
            verify_alpha(out, at)


def composite(project, params, out, progress):
    source = execution.src(project, params["source"])
    backdrop = execution.src(project, params["background"])
    if backdrop.suffix.lower() not in studio_film.IMAGES or source == backdrop:
        raise ValueError("Choose a different imported still as the replacement background.")
    media_dimensions(backdrop)
    _, _, source_seconds = media_dimensions(source)
    width, height = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (960, 960)}[params["aspect"]]
    kind = key_type(source)
    with tempfile.TemporaryDirectory(prefix="chroma-", dir=out.parent) as stage:
        foreground = Path(stage) / ("foreground" + kind)
        key_media(project, params, foreground, progress)
        movie = kind == ".webm"
        vf = (f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
              f"crop={width}:{height},setsar=1[bg];"
              f"[1:v]scale={width}:{height}:force_original_aspect_ratio=decrease,setsar=1[fg];"
              "[bg][fg]overlay=(W-w)/2:(H-h)/2:shortest=1[out]")
        args = ["-threads", "2", "-filter_complex_threads", "2"]
        if movie:
            args += ["-loop", "1", "-framerate", "30"]
        args += execution.media_input(backdrop)
        if movie:
            args += ["-c:v", "libvpx-vp9"]
        args += execution.media_input(foreground) + ["-filter_complex", vf, "-map", "[out]"]
        progress(None, None, "Compositing the validated alpha over the selected background")
        if movie:
            args += ["-map", "1:a:0?", "-t", str(source_seconds), "-c:v", "libx264", "-threads", "2",
                     "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart"]
        else:
            args += ["-frames:v", "1", "-c:v", "png", "-threads", "1", "-pix_fmt", "rgb24"]
        execution.ff(args + [out])
    actual_width, actual_height, rendered_seconds = media_dimensions(out)
    if (actual_width, actual_height) != (width, height) or (movie and abs((rendered_seconds or 0) - source_seconds) > .12):
        raise ValueError("The composite did not match the requested canvas and source duration.")


def levels(project, params, out, progress):
    source = execution.src(project, params["source"])
    meta = execution.probe(source)
    if not any(stream["codec_type"] == "audio" for stream in meta["streams"]):
        raise ValueError("Choose media with a decodable audio track.")
    duration = float(meta["format"].get("duration", 0))
    if not math.isfinite(duration) or not .1 <= duration <= 600:
        raise ValueError("Analyze up to 10 minutes of audio per report.")
    progress(None, None, "Measuring integrated loudness, true peak, and pauses")
    filter_text = f"silencedetect=noise={params['threshold']}dB:d={params['pause']},loudnorm=print_format=json"
    raw = execution.run(["ffmpeg", "-hide_banner", "-nostdin", "-nostats", *execution.media_input(source),
                         "-map", "0:a:0", "-vn", "-af", filter_text, "-f", "null", "-"], timeout=180).stderr
    match = re.search(r'\{\s*"input_i"\s*:[\s\S]+?\}', raw)
    if not match:
        raise ValueError("FFmpeg did not return a loudness measurement.")
    measured = json.loads(match[0])
    def signal(key):
        value = float(measured[key])
        return value if math.isfinite(value) else None
    starts = [max(0, float(value)) for value in re.findall(r"silence_start:\s*(-?\d+(?:\.\d+)?)", raw)]
    ends = [float(value) for value in re.findall(r"silence_end:\s*(\d+(?:\.\d+)?)", raw)]
    intervals = [{"start": start, "end": min(duration, ends[i] if i < len(ends) else duration)}
                 for i, start in enumerate(starts)]
    result = {"duration": duration, "lufs": signal("input_i"), "true_peak_dbtp": signal("input_tp"),
              "range_lu": signal("input_lra"), "silence": intervals, "threshold_db": params["threshold"],
              "minimum_pause": params["pause"], "source": source.name}
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")


def camera_test(project, params, out, progress):
    source = execution.src(project, params["source"])
    if source.suffix.lower() not in studio_film.IMAGES:
        raise ValueError("Choose an illustrated still for a plate camera test.")
    media_dimensions(source)
    kind = CAMERA_MOVES[params["camera"]]
    count = params["seconds"] * 24
    t = f"min(on/{count-1},1)"
    force = params["strength"]
    side = t if params["direction"] == "right" else f"1-{t}"
    zoom = str(1 + force * .32) if kind != "fixed" else "1"
    x, y = ".5", ".5"
    if kind in {"lateral", "whip"}:
        x = f"0.1+0.8*({side})" if kind == "lateral" else f"0.1+0.8*(sin(PI*(({side})-0.5))/2+0.5)"
    elif kind == "curve":
        x, y = f".5+.33*sin(PI*2*({side}))", f"0.25+0.5*{t}"
    elif kind in {"in", "approach", "out", "crane"}:
        zoom = f"1+{force*.34}*{'(1-'+t+')' if kind in ('out','crane') else t}"
        if kind == "crane":
            y = f".8-.6*{t}"
        if kind == "approach":
            y = f".5+.05*sin(on/3)"
    vf = ("scale=960:540:force_original_aspect_ratio=decrease,pad=960:540:(ow-iw)/2:(oh-ih)/2,"
          f"zoompan=z='{zoom}':x='(iw-iw/zoom)*({x})':y='(ih-ih/zoom)*({y})':d={count}:s=960x540:fps=24,setsar=1")
    progress(None, None, "Rendering a deterministic plate test" if kind != "fixed" else "Rendering the supplied framing")
    execution.ff(["-threads", "2", "-filter_threads", "2", *execution.media_input(source), "-vf", vf, "-an",
                  "-frames:v", str(count), "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p",
                  "-movflags", "+faststart", out])
    width, height, duration = media_dimensions(out)
    if (width, height) != (960, 540) or duration is None or abs(duration - params["seconds"]) > .08:
        raise ValueError("The camera test did not produce the requested timing and canvas.")
