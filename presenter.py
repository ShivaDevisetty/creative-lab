"""Presenter segmentation: a stabilised matte, a transparent foreground layer, graphics behind the presenter and
measured body crops (full, medium, close-up, custom) with saved coordinate mappings and smooth shot transitions.

PP-HumanSeg (Apache-2.0, 6.2 MB, OpenCV Zoo) runs on the CPU inside the Faster Whisper environment
(engines/segment_runner.py). Its 192x192 matte is scaled to the frame with a contrast curve for the edge, so fine hair
and fast hands stay soft; manual corrections force regions in or out over a time range.
"""
import json
import os
import shutil
import statistics
import tempfile
from pathlib import Path
from typing import Literal, Optional

from pydantic import Field, TypeAdapter, model_validator

import execution
import local_engines
import motion_components
import production
from studio_documents import Document

ROOT = Path(__file__).resolve().parent
RUNNER = ROOT / "engines" / "segment_runner.py"
PIN = {"url": "https://media.githubusercontent.com/media/opencv/opencv_zoo/f12e12798e8314f7c074a6656816c048dcc95b7a/"
              "models/human_segmentation_pphumanseg/human_segmentation_pphumanseg_2023mar.onnx",
       "sha256": "552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24", "bytes": 6163938,
       "version": "PP-HumanSeg 2023mar (opencv_zoo f12e127)", "license": "Apache-2.0"}
OPERATIONS = {"matte-v101", "behind-v101", "crops-v101", "auto-matte"}
CANVAS = {"9:16": (720, 1280), "1:1": (960, 960), "4:5": (864, 1080), "16:9": (1280, 720)}
MAX_SECONDS = 120
ANALYSIS_SECONDS = 600  # the Auto Video Editor matte keeps no WebM layer, so longer footage is fine


def model():
    return Path(os.getenv("STUDIO_SEGMENT_MODEL") or ROOT / ".local-runtime" / "models" / "pphumanseg" /
                "human_segmentation_pphumanseg_2023mar.onnx")


def status():
    path = model()
    sidecar = Path(str(path) + ".approval.json")
    approval = production.read(sidecar, {}) if sidecar.is_file() else {}
    runtime = local_engines.installed_version("faster-whisper", "onnxruntime")
    ready = bool(runtime) and path.is_file() and approval.get("approved") is True
    return {"id": "pphumanseg", "ready": ready, "runtime": runtime, "model_present": path.is_file(),
            "approved": approval.get("approved") is True, "license": approval.get("license"), "version": approval.get("version"),
            "remediation": None if ready else "Run python setup_manager.py install-faster-whisper, then "
                                              "python setup_manager.py segment-model --approve-as \"Your name\" (docs/v10.1/presenter.md)."}


class Correction(Document):
    mode: Literal["keep", "remove"]
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)
    start: float = Field(default=0, ge=0, le=86400)
    end: float = Field(default=86400, ge=0, le=86400)

    @model_validator(mode="after")
    def inside(self):
        if self.x + self.w > 1.001 or self.y + self.h > 1.001 or self.end < self.start:
            raise ValueError("Keep each correction inside the frame and end it after it starts")
        return self


class MatteRequest(Document):
    source: str = Field(min_length=1, max_length=150)
    strength: float = Field(default=.5, ge=0, le=.9)
    edge: float = Field(default=2.5, ge=1, le=6)
    corrections: list[Correction] = Field(default_factory=list, max_length=20)
    rights: bool = False


class BehindRequest(MatteRequest):
    component: motion_components.Component = Field(default_factory=lambda: motion_components.Kinetic(text="Behind me"))
    box: tuple[float, float, float, float] = (.04, .06, .92, .36)
    start: float = Field(default=.5, ge=0, le=MAX_SECONDS)
    seconds: float = Field(default=4, ge=.5, le=20)

    @model_validator(mode="after")
    def fits(self):
        x, y, w, h = self.box
        if min(self.box) < 0 or w < .05 or h < .05 or x + w > 1.001 or y + h > 1.001:
            raise ValueError("Keep the graphic box inside the frame")
        return self


class Shot(Document):
    at: float = Field(ge=0, le=MAX_SECONDS)
    shot: Literal["full", "medium", "close", "custom"]
    box: Optional[tuple[float, float, float, float]] = None  # custom: x, y, w, h (0-1 of the source)

    @model_validator(mode="after")
    def custom(self):
        if (self.shot == "custom") != (self.box is not None):
            raise ValueError("Give a box for a custom crop, and only for a custom crop")
        if self.box and (min(self.box) < 0 or self.box[2] < .05 or self.box[3] < .05 or self.box[0] + self.box[2] > 1.001
                         or self.box[1] + self.box[3] > 1.001):
            raise ValueError("Keep the custom crop inside the frame")
        return self


class CropRequest(MatteRequest):
    aspect: Literal["9:16", "1:1", "4:5", "16:9"] = "9:16"
    shots: list[Shot] = Field(default_factory=lambda: [Shot(at=0, shot="medium"), Shot(at=4, shot="close"), Shot(at=8, shot="full")],
                              min_length=1, max_length=20)
    transition: float = Field(default=.6, ge=0, le=2)

    @model_validator(mode="after")
    def ordered(self):
        times = [shot.at for shot in self.shots]
        if times != sorted(times) or times[0] != 0 or len(set(times)) != len(times):
            raise ValueError("Start the first shot at 0 seconds and keep shot times in order")
        return self


# ---------------------------------------------------------------- matte

def video_info(path, limit=MAX_SECONDS):
    probe = execution.probe(path)
    stream = next((row for row in probe["streams"] if row.get("codec_type") == "video"), None)
    if not stream:
        raise ValueError("Choose a video with a presenter.")
    num, _, den = stream.get("avg_frame_rate", "30/1").partition("/")
    fps = float(num) / float(den or 1) if float(num or 0) else 30.
    seconds = float(probe["format"].get("duration") or stream.get("duration") or 0)
    width, height = int(stream["width"]), int(stream["height"])
    if (stream.get("tags", {}).get("rotate") or "0") in {"90", "270", "-90"} or any(
            abs(row.get("rotation", 0)) == 90 for row in stream.get("side_data_list", [])):
        width, height = height, width
    if not (64 <= width <= 3840 and 64 <= height <= 3840) or width % 2 or height % 2:
        raise ValueError("Use an even-sized video between 64 and 3,840 pixels per side.")
    if not .5 <= seconds <= limit:
        raise ValueError(f"Use a clip between 0.5 and {limit} seconds for presenter segmentation.")
    return width, height, round(min(60, max(1, fps)), 3), seconds


def segment(project, params, folder, progress, limit=MAX_SECONDS):
    """Run the matte for the whole clip into folder/matte.mkv; returns (matte path, runner report, source info)."""
    state = status()
    if not state["ready"]:
        raise ValueError(state["remediation"])
    execution.verify_model(model())
    source = execution.src(project, params["source"])
    width, height, fps, seconds = video_info(source, limit)
    progress(None, None, "Segmenting the presenter in every frame")
    matte = Path(folder) / "matte.mkv"
    corrections = [{k: row[k] for k in ("mode", "x", "y", "w", "h", "start", "end")} for row in params.get("corrections", [])]
    result = execution.run([local_engines.whisper_python(), "-I", RUNNER, model(), shutil.which("ffmpeg"), source, matte,
                            "--fps", str(fps), "--aspect", f"{width / height:.4f}", "--strength", str(params["strength"]),
                            "--corrections", json.dumps(corrections)], timeout=3600)
    report = json.loads(result.stdout)
    report["engine"] = {"model": state["version"], "license": state["license"], "runtime": "onnxruntime " + str(state["runtime"])}
    return matte, report, {"source": source, "width": width, "height": height, "fps": fps, "seconds": seconds}


def alpha(index, width, height, edge):
    """The 192x192 matte scaled to the frame; the contrast curve around 50 % sharpens the edge without stair steps."""
    return (f"[{index}:v]setpts=PTS-STARTPTS,scale={width}:{height}:flags=bicubic,format=gray,"
            f"lut=c0='clip((val-128)*{edge}+128,0,255)'")


def summary(report):
    frames = report["frames"]
    covered = [f["coverage"] for f in frames]
    return {"frames": len(frames), "with_presenter": sum(1 for f in frames if f["box"]), "ms_per_frame": report["ms_per_frame"],
            "flicker_raw": report["flicker_raw"], "flicker": report["flicker"], "median_coverage": round(statistics.median(covered), 4),
            "strength": report["strength"], "corrections": report["corrections"], "engine": report["engine"]}


def save_report(final, kind, report, extra):
    path = final.with_name(final.name + ".json")
    path.write_text(json.dumps({"version": 1, "kind": kind, "summary": summary(report), **extra, "frames": report["frames"]}),
                    encoding="utf-8")


def matte_job(project, params, out, progress, final):
    """Transparent WebM of the presenter (foreground layer) plus the lossless matte and a report beside it."""
    with tempfile.TemporaryDirectory(prefix="matte-") as stage:
        matte, report, info = segment(project, params, stage, progress)
        if info["seconds"] > 45:
            raise ValueError("Use a clip up to 45 seconds for a transparent WebM layer.")
        w, h, fps = info["width"], info["height"], info["fps"]
        progress(None, None, "Encoding the transparent presenter layer")
        execution.ff(["-threads", "2", "-filter_complex_threads", "2", *execution.media_input(info["source"]), "-i", matte,
                      "-filter_complex", f"[0:v]fps={fps},setpts=PTS-STARTPTS,setsar=1[v];{alpha(1, w, h, params['edge'])}[a];"
                                         "[v][a]alphamerge,format=yuva420p[out]",
                      "-map", "[out]", "-map", "0:a:0?", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0",
                      "-row-mt", "1", "-deadline", "good", "-cpu-used", "4", "-crf", "26", "-b:v", "0", "-c:a", "libopus",
                      "-t", str(info["seconds"]), out])
        shutil.move(str(matte), str(final.with_name(final.name + ".matte.mkv")))
    save_report(final, "presenter-matte", report, {"source": params["source"], "size": [w, h], "fps": fps})


# ---------------------------------------------------------------- graphics behind the presenter

def graphic(component, width, height, seconds, folder):
    """Render one motion component with HyperFrames (Studio-authored HTML, CSS only, no network) to a VP9 alpha WebM."""
    work = Path(folder) / "graphic"
    work.mkdir()
    font = motion_components.FONTS[component.font]
    if font:
        shutil.copy(ROOT / "assets" / "fonts" / font, work / font)
    (work / "index.html").write_text(motion_components.composition(component, width, height, seconds, name="behind"), encoding="utf-8")
    out = Path(folder) / "graphic.webm"
    timing = local_engines.hyperframes_render(work, out, fmt="webm", fps=30)
    return out, timing


def behind_job(project, params, out, progress, final):
    """Background = source + graphic; the matted presenter is laid back on top, so the graphic passes behind them."""
    component = TypeAdapter(motion_components.Component).validate_python(params["component"])
    if motion_components.IMAGES(component):
        raise ValueError("Use a text component behind the presenter.")
    with tempfile.TemporaryDirectory(prefix="behind-") as stage:
        matte, report, info = segment(project, params, stage, progress)
        w, h, fps = info["width"], info["height"], info["fps"]
        bx, by, bw, bh = params["box"]
        gw, gh = max(16, round(w * bw / 2) * 2), max(16, round(h * bh / 2) * 2)
        start = min(params["start"], max(0, info["seconds"] - .5))
        seconds = min(params["seconds"], info["seconds"] - start)
        progress(None, None, "Rendering the graphic with HyperFrames")
        layer, timing = graphic(component, gw, gh, round(seconds, 3), stage)
        progress(None, None, "Compositing the graphic behind the presenter")
        graph = (f"[0:v]fps={fps},setpts=PTS-STARTPTS,setsar=1,split[base][front];"
                 f"[2:v]format=yuva420p,setpts=PTS-STARTPTS+{start:.3f}/TB[layer];"
                 f"[base][layer]overlay={round(w * bx)}:{round(h * by)}:enable='between(t,{start:.3f},{start + seconds:.3f})'[back];"
                 f"{alpha(1, w, h, params['edge'])}[a];[front][a]alphamerge[fg];[back][fg]overlay=shortest=1,format=yuv420p[out]")
        execution.ff(["-threads", "2", "-filter_complex_threads", "2", *execution.media_input(info["source"]), "-i", matte,
                      "-c:v", "libvpx-vp9", "-i", layer, "-filter_complex", graph, "-map", "[out]", "-map", "0:a:0?",
                      "-t", str(info["seconds"]), "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p", "-crf", "18",
                      "-c:a", "aac", "-movflags", "+faststart", out])
    save_report(final, "presenter-behind", report, {"source": params["source"], "size": [w, h], "fps": fps,
                                                   "graphic": {"box": [round(w * bx), round(h * by), gw, gh], "start": start,
                                                               "seconds": seconds, "render": timing}})


# ---------------------------------------------------------------- measured crops

def rolling(values, window):
    """Centred rolling median that skips missing values (None) and holds the last known value."""
    out, last = [], None
    for i in range(len(values)):
        near = [v for v in values[max(0, i - window):i + window + 1] if v is not None]
        last = statistics.median(near) if near else last
        out.append(last)
    return out


def average(values, window):
    return [sum(values[max(0, i - window):i + window + 1]) / len(values[max(0, i - window):i + window + 1]) for i in range(len(values))]


def measure(frames, fps):
    """Per-frame subject measurements smoothed over about one second: head centre x, head top, head height, subject bottom."""
    window = max(1, round(fps / 2))
    heads = [f["head"] for f in frames]
    series = {"x": rolling([hd["x"] if hd else None for hd in heads], window),
              "top": rolling([hd["top"] if hd else None for hd in heads], window),
              "height": rolling([hd["height"] if hd else None for hd in heads], window),
              "bottom": rolling([f["box"][1] + f["box"][3] if f["box"] else None for f in frames], window)}
    if any(value is None for value in series["x"]):
        found = [i for i, value in enumerate(series["x"]) if value is not None]
        if not found:
            raise ValueError("No presenter head was found in this clip.")
        for key in series:  # frames before the first detection take the first measured value
            series[key] = [series[key][found[0]]] * found[0] + series[key][found[0]:]
    # the median removes outliers (a hand crossing the head); the mean then removes the median's small steps
    return {key: average(values, window) for key, values in series.items()}


def rect(shot, x, top, head, bottom, aspect, box=None):
    """Crop (x, y, w, h as 0-1 of the source) for one shot. aspect = output width/height divided by source width/height.
    Shots keep headroom above the head; when the frame cannot hold the whole shot the crop stays anchored on the head."""
    if shot == "custom":
        cx, cy, ch = box[0] + box[2] / 2, box[1] + box[3] / 2, max(box[3], box[2] / aspect)
        y = lambda h: cy - h / 2
    else:
        room = head * (.2 if shot == "full" else .3)
        ch = (bottom - top) * 1.12 + room if shot == "full" else head * (2.5 if shot == "close" else 4.4)
        cx, y = x, lambda h: top - room
    limited = ch > 1 or ch * aspect > 1
    ch = min(ch, 1, 1 / aspect)
    cw = ch * aspect
    return [round(min(max(cx - cw / 2, 0), 1 - cw), 4), round(min(max(y(ch), 0), 1 - ch), 4), round(cw, 4), round(ch, 4)], limited


def ease(a, b, k):
    k = k * k * (3 - 2 * k)  # smoothstep
    return [round(p + (q - p) * k, 4) for p, q in zip(a, b)]


def crop_plan(frames, fps, size, aspect_name, shots, transition, step=.2):
    """Per-shot keyframes, the edited sequence with eased transitions and the measured bounds."""
    w, h = size
    ow, oh = CANVAS[aspect_name]
    aspect = (ow / oh) / (w / h)
    series = measure(frames, fps)
    duration = len(frames) / fps
    times = [round(i * step, 3) for i in range(int(duration / step) + 1)]
    index = lambda t: min(len(frames) - 1, int(round(t * fps)))
    variants, limited = {}, {}
    for shot in ("full", "medium", "close", *(["custom"] if any(s["shot"] == "custom" for s in shots) else [])):
        box = next((s["box"] for s in shots if s["shot"] == "custom"), None)
        rows = [(t, *rect(shot, series["x"][index(t)], series["top"][index(t)], series["height"][index(t)], series["bottom"][index(t)],
                          aspect, box)) for t in times]
        variants[shot] = [[t, *r] for t, r, _ in rows]
        limited[shot] = round(sum(1 for *_, l in rows if l) / len(rows), 3)
    sequence = []
    for k, t in enumerate(times):
        current = max((s for s in shots if s["at"] <= t), key=lambda s: s["at"])
        previous = [s for s in shots if s["at"] < current["at"]]
        target = variants[current["shot"]][k][1:]
        if previous and transition and t < current["at"] + transition:
            before = variants[previous[-1]["shot"]][k][1:]
            target = ease(before, target, (t - current["at"]) / transition)
        sequence.append([t, *target])
    middle = lambda key: round(statistics.median(series[key]), 4)
    bounds = {shot: {"median": [round(statistics.median(r[i] for r in rows), 4) for i in range(1, 5)],
                     "upscale": round(oh / (statistics.median(r[4] for r in rows) * h), 2), "limited_by_frame": limited[shot]}
              for shot, rows in variants.items()}
    return {"canvas": [ow, oh], "source": [w, h], "measured": {"head_x": middle("x"), "head_top": middle("top"),
                                                               "head_height": middle("height"), "subject_bottom": middle("bottom")},
            "bounds": bounds, "variants": variants, "sequence": sequence, "step": step,
            "mapping": "output_xy = (source_xy - [x, y]) / [w, h] * canvas, with x, y, w, h from the keyframe at that time (0-1 of the source)"}


def piecewise(rows, column, scale):
    expr = f"{rows[-1][column] * scale:.2f}"
    for a, b in reversed(list(zip(rows, rows[1:]))):
        v0, v1 = a[column] * scale, b[column] * scale
        expr = f"if(lt(it,{b[0]:.3f}),{v0:.2f}+({v1 - v0:.2f})*(it-{a[0]:.3f})/{b[0] - a[0]:.3f},{expr})"
    return expr


def crops_job(project, params, out, progress, final):
    with tempfile.TemporaryDirectory(prefix="crops-") as stage:
        matte, report, info = segment(project, params, stage, progress)
        w, h, fps = info["width"], info["height"], info["fps"]
        plan = crop_plan(report["frames"], fps, (w, h), params["aspect"], params["shots"], params["transition"],
                         step=max(.2, round(info["seconds"] / 500, 2)))
        ow, oh = plan["canvas"]
        rows = plan["sequence"]
        # zoompan takes a region in the input's own aspect, so the crop is drawn on a canvas padded to the output aspect.
        pw, ph = max(w, round(h * ow / oh / 2) * 2), max(h, round(w * oh / ow / 2) * 2)
        ox, oy = (pw - w) // 2, (ph - h) // 2
        zoom = f"{ph}/({piecewise(rows, 4, h)})"
        x = f"{ox}+{piecewise(rows, 1, w)}"
        y = f"{oy}+{piecewise(rows, 2, h)}"
        progress(None, None, "Rendering the measured crop sequence")
        execution.ff(["-threads", "2", "-filter_complex_threads", "2", *execution.media_input(info["source"]),
                      "-filter_complex", f"[0:v]fps={fps},setpts=PTS-STARTPTS,setsar=1,pad={pw}:{ph}:{ox}:{oy},"
                                         f"zoompan=z='{zoom}':x='{x}':y='{y}':d=1:s={ow}x{oh}:fps={fps},format=yuv420p[out]",
                      "-map", "[out]", "-map", "0:a:0?", "-t", str(info["seconds"]), "-c:v", "libx264", "-threads", "2",
                      "-crf", "18", "-c:a", "aac", "-movflags", "+faststart", out])
    save_report(final, "presenter-crops", report, {"source": params["source"], "fps": fps, "crops": plan,
                                                  "shots": params["shots"], "transition": params["transition"]})


def analysis_job(project, params, out, progress, final):
    """Auto Video Editor analysis: the per-frame report (bounds, head, presenter grid) as the output, the matte beside it."""
    with tempfile.TemporaryDirectory(prefix="auto-matte-") as stage:
        matte, report, info = segment(project, params | {"corrections": []}, stage, progress, ANALYSIS_SECONDS)
        shutil.move(str(matte), str(final.with_name(final.name + ".matte.mkv")))
    with out.open("x", encoding="utf-8") as handle:
        json.dump({"version": 1, "kind": "auto-matte", "source": params["source"], "source_sha256": production.digest(info["source"]),
                   "display": [info["width"], info["height"]], "fps": info["fps"], "summary": summary(report),
                   "grid": 12, "frames": report["frames"]}, handle)


def run_job(project, operation, params, out, progress, output):
    """Queue worker. out is the staging file; reports and the matte are written beside the final output name."""
    job = {"matte-v101": matte_job, "behind-v101": behind_job, "crops-v101": crops_job, "auto-matte": analysis_job}[operation]
    job(project, params, out, progress, out.with_name(Path(output).name))
