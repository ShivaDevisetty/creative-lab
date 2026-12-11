"""Measured visual evidence for the Auto Video Editor.

- Face and subject tracking: YuNet face boxes (or a moving-subject centre) from sampled frames become
  per-zoom anchors in output-frame coordinates. A manual anchor always overrides them.
- Caption position: burned-in text is located from pixels (hard light/dark edges that change between
  frames), not from a model's description.
- Keyframe snapshots: the edit is rendered once and still frames are taken at its cuts and effects.
"""
import json
import shutil
import statistics
import subprocess
from pathlib import Path

import execution
import local_engines
import production
import studio

ROOT = Path(__file__).resolve().parent
RUNNER = ROOT / "engines" / "face_runner.py"
MAX_SNAPSHOTS = 24


# ---------------------------------------------------------------- tracking

def track(project, params, out, progress):
    """Queue worker: sample frames at 2 fps and record face boxes and moving-subject centres."""
    status = local_engines.face_status()
    if not status["ready"]:
        raise ValueError(status["remediation"])
    execution.verify_model(local_engines.face_model())
    source = execution.src(project, params["source"])
    width, height = params["display"]
    scale = 640 / max(width, height)
    size = [max(16, int(width * scale) // 2 * 2), max(16, int(height * scale) // 2 * 2)]
    progress(.1, 1, "Finding the face in sampled frames")
    result = execution.run([local_engines.whisper_python(), "-I", RUNNER, local_engines.face_model(), shutil.which("ffmpeg"),
                            source, "--width", str(size[0]), "--height", str(size[1]), "--fps", "2"], timeout=1800)
    data = json.loads(result.stdout)
    found = [s for s in data["samples"] if s["faces"]]
    centres = [centre(biggest(s["faces"])) for s in found]
    report = {"version": 1, "kind": "auto-track", "source": params["source"], "source_sha256": production.digest(source),
              "display": [width, height], "samples": data["samples"], "fps": data["fps"],
              "summary": {"samples": len(data["samples"]), "with_face": len(found),
                          "face_ratio": round(len(found) / max(1, len(data["samples"])), 3),
                          "median": [round(statistics.median(c[i] for c in centres), 4) for i in (0, 1)] if centres else None},
              "engine": {"model": status["version"], "license": status["license"], "runtime": "onnxruntime " + str(status["runtime"])},
              "method": "YuNet face boxes at 2 fps; frame difference (>25 levels) for a moving subject when no face is found"}
    with out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle)


def biggest(faces):
    return max(faces, key=lambda f: f["w"] * f["h"])


def centre(face):
    return face["x"] + face["w"] / 2, face["y"] + face["h"] / 2


def to_output(point, display, settings):
    """Map a normalized source-display point through extra rotation and fill/fit framing."""
    x, y = point
    w, h = display
    if settings.rotate == 90:
        x, y, w, h = 1 - y, x, h, w
    elif settings.rotate == 180:
        x, y = 1 - x, 1 - y
    elif settings.rotate == 270:
        x, y, w, h = y, 1 - x, h, w
    W, H = settings.width, settings.height
    k = (max if settings.framing == "fill" else min)(W / w, H / h)
    ox, oy = (w * k - W) / 2, (h * k - H) / 2
    return (round(min(1, max(0, (x * w * k - ox) / W)), 4), round(min(1, max(0, (y * h * k - oy) / H)), 4))


def anchor(report, start, end, settings):
    """Median face centre (else moving-subject centre) in a source-time window, in output coordinates."""
    rows = [s for s in report["samples"] if start - .25 <= s["t"] <= end + .25] if report else []
    points = [centre(biggest(s["faces"])) for s in rows if s["faces"]]
    kind = "face"
    if not points:
        points, kind = [(s["motion"]["x"], s["motion"]["y"]) for s in rows if s.get("motion")], "moving subject"
    if not points:
        return None
    x, y = to_output((statistics.median(p[0] for p in points), statistics.median(p[1] for p in points)), report["display"], settings)
    return {"anchor_x": x, "anchor_y": y, "tracked": f"{kind} in {len(points)} of {len(rows)} samples"}


# ---------------------------------------------------------------- caption position from pixels

def gray_frames(path, duration, width=180, height=320, limit=40):
    rate = min(limit, max(1, int(duration))) / max(duration, .1)
    raw = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", *execution.media_input(path),
                          "-t", str(min(duration, 120)), "-map", "0:v:0", "-an", "-vf",
                          f"fps={rate:.6f},scale={width}:{height},format=gray", "-f", "rawvideo", "-"],
                         check=True, capture_output=True, timeout=600).stdout
    size = width * height
    return [raw[i:i + size] for i in range(0, len(raw) - size + 1, size)]


def text_rows(frame, width, height):
    """Per row: share of neighbouring pixels that jump between bright (>200) and dark (<60) — outlined text."""
    rows = []
    for r in range(height):
        line = frame[r * width:(r + 1) * width]
        rows.append(sum(1 for a, b in zip(line, line[1:]) if (a > 200 and b < 60) or (a < 60 and b > 200)) / (width - 1))
    return rows


def caption_position(path, duration, width=180, height=320):
    """Where changing burned-in text sits, measured from pixels. Returns None when no text is found."""
    frames = [text_rows(f, width, height) for f in gray_frames(path, duration, width, height)]
    if not frames:
        return None
    present, mass, previous, changing = 0, [0.0] * height, None, []
    for rows in frames:
        if max(rows) >= .04:
            present += 1
            for r, value in enumerate(rows):
                if value >= .02:
                    mass[r] += value
        if previous is not None:
            changing.append(sum(abs(a - b) for a, b in zip(rows, previous)) / max(1e-6, sum(rows) + sum(previous)))
        previous = rows
    total = sum(mass)
    if not total or present / len(frames) < .2:
        return {"position": "none", "frames_with_text": round(present / len(frames), 3), "frames": len(frames)}
    y = sum(r * v for r, v in enumerate(mass)) / total / height
    rows = [r for r, v in enumerate(mass) if v >= max(mass) * .2]
    return {"position": "upper" if y < 1 / 3 else "middle" if y < 2 / 3 else "lower", "y": round(y, 3),
            "top": round(rows[0] / height, 3), "bottom": round((rows[-1] + 1) / height, 3),
            "frames_with_text": round(present / len(frames), 3), "frames": len(frames),
            "change": round(statistics.fmean(changing), 3) if changing else 0}


# ---------------------------------------------------------------- keyframe snapshots

def keyframes(result, built):
    """Moments worth checking before the final render: after each cut, effect starts and the ending."""
    rows, offset = [], 0.0
    for index, (a, b) in enumerate(result["keeps"]):
        if index:
            rows.append((offset + .1, f"After cut {index} (source {a:.2f}s)"))
        offset += b - a
    motion = result.get("motion") or {}
    if motion.get("heading"):
        rows.append((min(1.0, motion["heading"]["seconds"] / 2), "Opening heading"))
    rows += [(row["start"] + .4, row["reason"]) for row in motion.get("cards", [])]
    rows += [((row["start"] + row["end"]) / 2, row["reason"]) for row in motion.get("zooms", [])]
    rows += [(row["start"] + min(.6, row["seconds"] / 2), row["reason"]) for row in motion.get("broll", [])]
    if built.get("captions"):
        rows.append((built["captions"][0]["start"] + .05, "First caption"))
    total = result["output_seconds"]
    rows.append((max(0, total - .1), "Final frame"))
    out = []
    for t, reason in sorted((min(max(0, t), max(0, total - .05)), reason) for t, reason in rows):
        if out and t - out[-1]["t"] < .25:
            out[-1]["reason"] += "; " + reason
        else:
            out.append({"t": round(t, 3), "reason": reason[:200]})
    return out[:MAX_SNAPSHOTS]


def snapshots(project, params, out, progress):
    """Queue worker: render the saved edit once, then keep stills at each keyframe."""
    stem = params["prefix"]  # the worker's temporary output name is not served, so stills use the requested name
    draft = stem + "-draft.mp4"
    folder = studio.directory(studio.existing(project), "exports")
    try:
        execution.timeline(project, params["timeline"], draft, progress=progress)
        frames = []
        for index, row in enumerate(params["keyframes"]):
            progress(index, len(params["keyframes"]), "Taking snapshot " + str(index + 1))
            name = f"{stem}-{index + 1:02d}.jpg"
            target = production.local_file(folder, name)
            for attempt in (1, 2):
                # ponytail: one retry for an intermittent Windows FFmpeg exit (-2) seen only under load; investigate if it repeats.
                try:
                    execution.ff(["-ss", f"{row['t']:.3f}", "-i", folder / draft, "-frames:v", "1", "-update", "1",
                                  "-vf", "scale=-2:640", "-q:v", "4", target])
                    break
                except subprocess.CalledProcessError as error:
                    target.unlink(missing_ok=True)
                    if attempt == 2:
                        raise ValueError(f"Snapshot at {row['t']:.2f}s failed: {(error.stderr or '').strip()[-400:] or error.returncode}") from None
            frames.append(row | {"file": name})
    finally:
        production.local_file(folder, draft).unlink(missing_ok=True)
    report = {"version": 1, "kind": "auto-snapshots", "revision": params["revision"], "frames": frames,
              "method": "Full timeline rendered with the export pipeline; stills extracted with FFmpeg"}
    with out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
