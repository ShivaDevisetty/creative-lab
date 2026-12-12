"""Measured visual evidence for the Auto Video Editor.

- Face and subject tracking: YuNet face boxes (or a moving-subject centre) from sampled frames become
  per-zoom anchors in output-frame coordinates. A manual anchor always overrides them.
- Caption position: burned-in text is located from pixels (stroke edges that change word by word, and
  outlined strokes), with a confidence, not from a model's description.
- Keyframe snapshots: the edit is rendered once and still frames are taken at its cuts and effects.
"""
import json
import math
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
              "method": "YuNet face boxes at 2 fps; faces linked into tracks; frame difference (>25 levels) for a moving "
                        "subject when no face is found"}
    report["summary"]["camera"] = camera(report)[1]
    with out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle)


def biggest(faces):
    return max(faces, key=lambda f: f["w"] * f["h"])


def centre(face):
    return face["x"] + face["w"] / 2, face["y"] + face["h"] / 2


def rotated(point, display, rotate):
    """A normalized point and frame size after the edit's extra rotation (matches the renderer's transpose)."""
    x, y = point
    w, h = display
    if rotate == 90:
        return (1 - y, x), (h, w)
    if rotate == 180:
        return (1 - x, 1 - y), (w, h)
    if rotate == 270:
        return (y, 1 - x), (h, w)
    return (x, y), (w, h)


def to_output(point, display, settings, camera=None):
    """Map a normalized source-display point through extra rotation and fill/fit framing. camera is the crop
    centre in source-display coordinates when the presenter-following crop is used (default: centred crop)."""
    (x, y), (w, h) = rotated(point, display, settings.rotate)
    W, H = settings.width, settings.height
    k = (max if settings.framing == "fill" else min)(W / w, H / h)
    ox, oy = (w * k - W) / 2, (h * k - H) / 2
    if camera and settings.framing == "fill":
        (cx, cy), _ = rotated(camera, display, settings.rotate)
        ox, oy = min(max(0, cx * w * k - W / 2), w * k - W), min(max(0, cy * h * k - H / 2), h * k - H)
    return (round(min(1, max(0, (x * w * k - ox) / W)), 4), round(min(1, max(0, (y * h * k - oy) / H)), 4))


def anchor(report, start, end, settings, camera=None, subject=None):
    """Median presenter centre (else moving-subject centre) in a source-time window, in output coordinates."""
    rows = [s for s in report["samples"] if start - .25 <= s["t"] <= end + .25] if report else []
    who = presenter(report, subject) if report else None
    points = [(p[1], p[2]) for p in who or [] if p[4] and start - .25 <= p[0] <= end + .25]
    kind = "presenter"
    if not points:
        points, kind = [(s["motion"]["x"], s["motion"]["y"]) for s in rows if s.get("motion")], "moving subject"
    if not points:
        return None
    middle = (start + end) / 2
    x, y = to_output((statistics.median(p[0] for p in points), statistics.median(p[1] for p in points)), report["display"], settings,
                     at(camera, middle) if camera else None)
    return {"anchor_x": x, "anchor_y": y, "tracked": f"{kind} in {len(points)} of {len(rows)} samples"}


# ---------------------------------------------------------------- presenter framing

GATE = 1.2     # a face within this many face sizes of a track's last sighting continues that track
DEAD = .04     # presenter movement smaller than this (share of the source frame) does not move the camera
SPEED = .25    # the camera moves at most this share of the source frame per second
SIMPLIFY = .003
BRIDGE = 3.0   # seconds a presenter may go undetected and still be followed


def tracks(samples):
    """Link face boxes across samples into tracks. A face continues the nearest track whose last sighting is within
    GATE face sizes, however long ago, so a presenter who is briefly not detected keeps the same track; a jump to
    another place (a shot change or another person) starts a new track."""
    out = []
    for s in samples:
        free = list(s["faces"])
        for track in sorted(out, key=lambda row: -len(row["points"])):
            if not free or track["points"][-1][0] == s["t"]:
                continue
            last = track["points"][-1]
            gap = lambda f: math.hypot((centre(f)[0] - last[1]) / f["w"], (centre(f)[1] - last[2]) / f["h"])
            face = min(free, key=gap)
            if gap(face) <= GATE:
                track["points"].append((s["t"], *centre(face), face["w"] * face["h"]))
                free.remove(face)
        out += [{"points": [(s["t"], *centre(f), f["w"] * f["h"])]} for f in free]
    return out


def ranked(report, subject=None):
    """Tracks, most important first: the face seen largest and longest, or the track nearest a manual subject point."""
    found = tracks(report["samples"]) if report else []
    middle = lambda row: (statistics.median(p[1] for p in row["points"]), statistics.median(p[2] for p in row["points"]))
    if subject:
        return sorted(found, key=lambda row: math.dist(subject, middle(row)))
    return sorted(found, key=lambda row: -sum(p[3] for p in row["points"]))


def presenter(report, subject=None):
    """Per sample, who the camera should follow: the most important track that is present. A track stays present
    across detection gaps up to BRIDGE seconds (its position is interpolated), so a briefly undetected presenter is
    not replaced by another face. Returns [(t, x, y, track rank, detected), ...] or None."""
    order = ranked(report, subject)
    if not order:
        return None
    rows, previous = [], None
    for s in report["samples"]:
        t, pick = s["t"], None
        for rank, track in enumerate(order):
            points = track["points"]
            before = [p for p in points if p[0] <= t]
            after = [p for p in points if p[0] >= t]
            if before and after and after[0][0] - before[-1][0] <= BRIDGE:
                x, y = at([before[-1][:3], after[0][:3]], t)
                pick = (t, x, y, rank, before[-1][0] == t)
                break
        if pick is None and previous:
            pick = (t, previous[1], previous[2], previous[3], False)
        rows.append(pick)
        previous = pick or previous
    first = next(row for row in rows if row)
    return [row or (row_t, first[1], first[2], first[3], False) for row, row_t in zip(rows, (s["t"] for s in report["samples"]))]


def at(path, t):
    """Linear interpolation in a [(t, x, y), ...] path; holds the first and last values."""
    if t <= path[0][0]:
        return path[0][1:]
    for (t0, x0, y0), (t1, x1, y1) in zip(path, path[1:]):
        if t <= t1:
            k = (t - t0) / max(1e-9, t1 - t0)
            return x0 + (x1 - x0) * k, y0 + (y1 - y0) * k
    return path[-1][1:]


def camera(report, subject=None):
    """A smooth camera path (source-display coordinates) that keeps the presenter in frame.

    Gaps where the same presenter is not detected are bridged by interpolating between sightings; a 3-sample median
    removes single-frame detection errors; a dead zone ignores small movement; a speed limit eases larger moves.
    When the presenter changes to another track (a shot change or another person), the camera cuts instead of
    panning. Returns (path, evidence) or (None, evidence)."""
    who = presenter(report, subject) if report else None
    if not who:
        return None, {"presenter": None}
    times = [row[0] for row in who]
    raw = [(t, x, y, track) for t, x, y, track, _ in who]
    path, cam, cuts = [], None, 0
    for i, (t, _, _, track) in enumerate(raw):
        same = [row for row in raw[max(0, i - 1):i + 2] if row[3] == track]
        x, y = statistics.median(r[1] for r in same), statistics.median(r[2] for r in same)
        if cam is None or track != raw[i - 1][3]:
            if cam is not None:
                middle = round((raw[i - 1][0] + t) / 2, 3)
                path += [(middle, round(cam[0], 4), round(cam[1], 4)), (middle, round(x, 4), round(y, 4))]
                cuts += 1
            cam = [x, y]
        else:
            step = SPEED * (t - raw[i - 1][0])
            for axis, target in ((0, x), (1, y)):
                gap = target - cam[axis]
                if abs(gap) > DEAD:
                    cam[axis] += math.copysign(min(abs(gap) - DEAD, step), gap)
        path.append((t, round(cam[0], 4), round(cam[1], 4)))
    keep = [path[0]]  # drop points that the line between their neighbours already describes; keep cuts
    for i in range(1, len(path) - 1):
        cut = path[i][0] in (path[i - 1][0], path[i + 1][0])
        if cut or max(abs(a - b) for a, b in zip(at([keep[-1], path[i + 1]], path[i][0]), path[i][1:])) > SIMPLIFY:
            keep.append(path[i])
    keep += path[-1:] if len(path) > 1 else []
    jitter = lambda rows: round(statistics.fmean(abs(b[1] - a[1]) for a, b in zip(rows, rows[1:]) if b[0] > a[0]) if len(rows) > 1 else 0, 4)
    steady = [(t, x, y) for t, x, y, _ in raw]
    seen = [row for row in who if row[4]]
    return keep, {"presenter": {"sightings": len(seen), "samples": len(times), "share": round(len(seen) / len(times), 3),
                                "median": [round(statistics.median(row[i] for row in seen), 4) for i in (1, 2)] if seen else None},
                  "tracks": len(ranked(report, subject)), "camera_cuts": cuts,
                  "bridged": sum(1 for row in who if not row[4] and seen and seen[0][0] < row[0] < seen[-1][0]),
                  "multiple_faces": sum(1 for s in report["samples"] if len(s["faces"]) > 1), "keyframes": len(keep),
                  "detection_jitter": jitter(steady), "camera_jitter": jitter(path),
                  "chosen_by": "manual subject point" if subject else "largest face seen longest"}


def crop_path(path, display, settings, start, seconds, speed=1):
    """Camera keyframes for one clip: clip-relative time and the crop centre in the rotated frame (0-1)."""
    rows = [p for p in path if start - 1 <= p[0] <= start + seconds * speed + 1] or [(start, *at(path, start))]
    if rows[0][0] > start:
        rows.insert(0, (start, *at(path, start)))
    out = []
    for t, x, y in rows:
        (x, y), _ = rotated((x, y), display, settings.rotate)
        out.append([round(max(0, (t - start) / speed), 3), round(x, 4), round(y, 4)])
    return out


# ---------------------------------------------------------------- caption position from pixels

def frames_of(path, duration, graph, width, height, limit=48):
    """Gray frames sampled at 2-10 fps over the first 120 s, after an FFmpeg filter graph."""
    seconds = min(duration, 120)
    rate = min(10, max(2, limit / max(seconds, .1)))
    raw = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", *execution.media_input(path), "-t", str(seconds),
                          "-an", "-filter_complex", f"[0:v:0]fps={rate:.4f},scale={width}:{height},format=gray{graph}",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], check=True, capture_output=True, timeout=600).stdout
    size = width * height
    return [raw[i:i + size] for i in range(0, len(raw) - size + 1, size)]


def best_band(frames, width, height, active, floor, threshold):
    """Rows that are active (per frame, above that frame's median row) in most frames; the band with the strongest
    activity, its ratio to the frame average, and the share of frames whose peak row falls in it."""
    lo, hi = width // 6, width - width // 6  # captions are centred; the outer sixths hold most background clutter
    total, peaks = [0.0] * height, []
    for f in frames:
        rows = [active(f[r * width + lo:r * width + hi]) / (hi - lo) for r in range(height)]
        base = statistics.median(rows)
        rows = [max(0, v - base) for v in rows]
        peaks.append(max(range(height), key=rows.__getitem__) if max(rows) > floor else None)
        total = [a + b for a, b in zip(total, rows)]
    best, found = 0, None
    for h in range(4, height // 6):  # bands 1-17% of the frame tall
        run = sum(total[:h])
        for top in range(height - h):
            if top:
                run += total[top + h - 1] - total[top - 1]
            if run / h ** .5 > best:
                best, found = run / h ** .5, (top, top + h)
    if not found or not frames:
        return None
    ratio = sum(total[found[0]:found[1]]) / (found[1] - found[0]) / max(sum(total) / height, 1e-6)
    hits = sum(1 for p in peaks if p is not None and found[0] - 2 <= p < found[1] + 2) / len(frames)
    return {"top": found[0], "bottom": found[1], "ratio": ratio, "hits": hits, "ok": ratio >= threshold and hits >= .3,
            "confidence": min(1, hits) * min(1, ratio / (2.5 * threshold))}


def caption_position(path, duration, width=360, height=640):
    """Where changing burned-in text sits, measured from pixels with two channels:
    - changing: stroke edges (Sobel) that differ from the temporal median of nearby frames (text that changes word by
      word), which finds plain, coloured, boxed and low-contrast text on flat, gradient, noisy or moving backgrounds;
    - bright strokes: near-white pixels at least 60 levels brighter than their neighbour (white or yellow caption text,
      outlined or not), which holds up over a moving speaker.
    The more confident channel is reported with a 0-1 confidence; "none" means neither channel found a text band."""
    small = (width // 2, height // 2)  # changing edges hold up best at half size (noise averages out); thin strokes need full size
    changing = frames_of(path, duration, ",split=3[a][b][c];[b]tmedian=radius=4[m];[a][m]blend=all_mode=difference[d];"
                         "[c]sobel=scale=2[e];[d][e]blend=all_mode=multiply", *small)
    if not changing:
        return None
    plain = frames_of(path, duration, "", width, height)
    bands = [("changing edges", best_band(changing, *small, lambda line: sum(1 for v in line if v > 24), .03, 4), small[1]),
             ("bright strokes", best_band(plain, width, height, lambda line: sum(
                 1 for a, b in zip(line, line[2:]) if (a > 200 and b < a - 60) or (b > 200 and a < b - 60)), .02, 6), height)]
    good = [row for row in bands if row[1] and row[1]["ok"]]
    if not good:
        best = max((row[1]["confidence"] for row in bands if row[1]), default=0)
        return {"position": "none", "confidence": round(1 - best, 2), "frames_with_text": 0, "frames": len(changing)}
    channel, b, height = max(good, key=lambda row: row[1]["confidence"])
    y = (b["top"] + b["bottom"]) / 2 / height
    return {"position": "upper" if y < 1 / 3 else "middle" if y < 2 / 3 else "lower", "y": round(y, 3),
            "top": round(b["top"] / height, 3), "bottom": round(b["bottom"] / height, 3), "frames_with_text": round(b["hits"], 3),
            "confidence": round(b["confidence"], 2), "channel": channel, "frames": len(changing)}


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
        window = params.get("window")
        execution.timeline(project, params["timeline"], draft, progress=progress, frame_range=tuple(window) if window else None)
        start = window[0] / params["timeline"]["fps"] if window else 0
        frames = []
        for index, row in enumerate(params["keyframes"]):
            progress(index, len(params["keyframes"]), "Taking snapshot " + str(index + 1))
            name = f"{stem}-{index + 1:02d}.jpg"
            target = production.local_file(folder, name)
            for attempt in (1, 2):
                # ponytail: one retry for an intermittent Windows FFmpeg exit (-2) seen only under load; investigate if it repeats.
                try:
                    execution.ff(["-ss", f"{max(0, row['t'] - start):.3f}", "-i", folder / draft, "-frames:v", "1", "-update", "1",
                                  "-vf", "scale=-2:640", "-q:v", "4", target])
                    break
                except subprocess.CalledProcessError as error:
                    target.unlink(missing_ok=True)
                    if attempt == 2:
                        raise ValueError(f"Snapshot at {row['t']:.2f}s failed: {(error.stderr or '').strip()[-400:] or error.returncode}") from None
            frames.append(row | {"file": name})
    finally:
        production.local_file(folder, draft).unlink(missing_ok=True)
    report = {"version": 1, "kind": "auto-snapshots", "revision": params["revision"], "frames": frames, "window": window,
              "method": "Full timeline rendered with the export pipeline; stills extracted with FFmpeg"}
    with out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
