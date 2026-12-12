"""Presenter matte for every frame of a clip, for text-behind-presenter and body crops.

Runs inside the isolated Faster Whisper environment (numpy + onnxruntime) with python -I and reads no
network. FFmpeg decodes frames at the model's 192x192 input; PP-HumanSeg (Apache-2.0, OpenCV Zoo)
gives a person probability per pixel. Temporal stabilisation blends each frame with the previous
matte except where the probability jumps (real motion), which removes flicker without trailing.
Manual corrections force regions in or out over a time range. Writes a lossless 192x192 grey matte
video (scaled to the frame when composited) and prints one JSON report with per-frame bounds.
"""
import argparse
import json
import subprocess
import sys
import time

import numpy as np
import onnxruntime

SIZE = 192


def infer(session, frame):
    """Person probability 0..1 for a 192x192 RGB frame (PP-HumanSeg: (x/255-0.5)/0.5; its output is already a softmax)."""
    blob = (frame.astype(np.float32) / 255 - .5) / .5
    return session.run(None, {"x": blob.transpose(2, 0, 1)[None]})[0][0][1]


def stabilise(raw, previous, strength, jump=.5):
    if previous is None or strength <= 0:
        return raw
    blended = (1 - strength) * raw + strength * previous
    return np.where(np.abs(raw - previous) > jump, raw, blended)


def correct(matte, t, corrections):
    for box in corrections:
        if box["start"] <= t <= box["end"]:
            x0, y0 = int(box["x"] * SIZE), int(box["y"] * SIZE)
            x1, y1 = int(np.ceil((box["x"] + box["w"]) * SIZE)), int(np.ceil((box["y"] + box["h"]) * SIZE))
            matte[y0:y1, x0:x1] = 1. if box["mode"] == "keep" else 0.
    return matte


def bounds(mask):
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return None
    return [round(xs.min() / SIZE, 4), round(ys.min() / SIZE, 4),
            round((xs.max() + 1 - xs.min()) / SIZE, 4), round((ys.max() + 1 - ys.min()) / SIZE, 4)]


def head(mask, box, aspect):
    """The head: from the top of the matte to the neck, the narrowest row after the head's widest point and before
    the outline grows wider than the head (the shoulders). Widths are in row units (columns x aspect) because the
    192x192 frame is squeezed. Without a visible neck (long hair, a hood) the height is 1.35 x the head's width, a
    typical adult proportion. Returns centre x, top and height as 0-1 of the frame, or None without a head shape."""
    if box is None:
        return None
    rows, widest, neck, narrowing = [], 0., None, False
    for y in range(int(round(box[1] * SIZE)), SIZE):
        xs = np.nonzero(mask[y])[0]
        if not len(xs):
            if rows:
                break
            continue
        # keep the run of columns around the previous centre, so a raised hand beside the head is not counted
        centre = rows[-1][1] if rows else xs.mean()
        runs = np.split(xs, np.nonzero(np.diff(xs) > 1)[0] + 1)
        run = min(runs, key=lambda r: abs(r.mean() - centre))
        width = (run[-1] - run[0] + 1) * aspect
        if width > (1.05 if narrowing else 1.3) * widest and len(rows) >= max(4, (.5 if narrowing else .9) * widest):
            break
        if not narrowing:
            widest = max(widest, width)
            narrowing = len(rows) >= .5 * widest and width < .92 * widest
        if narrowing and (neck is None or width <= neck[1]):
            neck = (len(rows), width)
        rows.append((y, float(run.mean())))
        if len(rows) > 2.5 * max(widest, 8):
            break
    if len(rows) < 3 or widest < 3:
        return None
    height = neck[0] if neck else min(len(rows), 1.35 * widest)
    centre = np.mean([c for _, c in rows[:max(1, int(height))]])
    return {"x": round(float(centre) / SIZE, 4), "top": round(rows[0][0] / SIZE, 4), "height": round(float(height) / SIZE, 4),
            "neck": neck is not None}


def grid(mask, cells=12):
    """Presenter share of each cell on a cells x cells grid (rows top to bottom), as one digit 0-9 per cell."""
    share = mask.reshape(cells, SIZE // cells, cells, SIZE // cells).mean(axis=(1, 3))
    return "".join(str(min(9, int(v * 10))) for v in share.ravel())


def overlap(a, b):
    union = np.logical_or(a, b).sum()
    return 1. if not union else float(np.logical_and(a, b).sum() / union)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("ffmpeg")
    parser.add_argument("video")
    parser.add_argument("matte")
    parser.add_argument("--fps", type=float, required=True)
    parser.add_argument("--seconds", type=float, default=600)
    parser.add_argument("--aspect", type=float, default=16 / 9)  # display width / height
    parser.add_argument("--strength", type=float, default=.5)
    parser.add_argument("--corrections", default="[]")
    a = parser.parse_args()
    if not (1 <= a.fps <= 60 and 0 <= a.strength <= .9 and .2 <= a.aspect <= 5):
        raise SystemExit("Use 1-60 fps, stabilisation 0-0.9 and an aspect of 0.2-5")
    corrections = json.loads(a.corrections)
    session = onnxruntime.InferenceSession(a.model, providers=["CPUExecutionProvider"])
    decode = subprocess.Popen([a.ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", a.video, "-t", str(a.seconds),
                               "-map", "0:v:0", "-vf", f"fps={a.fps},scale={SIZE}:{SIZE}:flags=area", "-pix_fmt", "rgb24",
                               "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    encode = subprocess.Popen([a.ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray",
                               "-s", f"{SIZE}x{SIZE}", "-r", str(a.fps), "-i", "-", "-c:v", "ffv1", a.matte], stdin=subprocess.PIPE)
    frames, previous, raw_previous, flicker_raw, flicker, spent = [], None, None, [], [], 0.
    size = SIZE * SIZE * 3
    while True:
        data = decode.stdout.read(size)
        if len(data) < size:
            break
        t = len(frames) / a.fps
        began = time.perf_counter()
        raw = infer(session, np.frombuffer(data, np.uint8).reshape(SIZE, SIZE, 3))
        spent += time.perf_counter() - began
        steady = stabilise(raw, previous, a.strength)
        matte = correct(steady.copy(), t, corrections)
        encode.stdin.write((np.clip(matte, 0, 1) * 255).round().astype(np.uint8).tobytes())
        mask = matte > .5
        if raw_previous is not None:
            flicker_raw.append(1 - overlap(raw > .5, raw_previous > .5))
            flicker.append(1 - overlap(steady > .5, previous > .5))
        box = bounds(mask)
        frames.append({"t": round(t, 3), "coverage": round(float(mask.mean()), 4), "box": box, "head": head(mask, box, a.aspect), "grid": grid(mask)})
        previous, raw_previous = steady, raw
        if len(frames) % 30 == 0:
            print(f"frame {len(frames)}", file=sys.stderr, flush=True)
    encode.stdin.close()
    if decode.wait() or encode.wait() or not frames:
        raise SystemExit("FFmpeg could not decode the footage or write the matte")
    json.dump({"version": 1, "fps": a.fps, "size": SIZE, "frames": frames, "strength": a.strength,
               "corrections": len(corrections), "ms_per_frame": round(spent / len(frames) * 1000, 2),
               "flicker_raw": round(float(np.mean(flicker_raw)) if flicker_raw else 0, 4),
               "flicker": round(float(np.mean(flicker)) if flicker else 0, 4)}, sys.stdout)


if __name__ == "__main__":
    main()
