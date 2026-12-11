"""Face and subject positions in sampled video frames, for the Auto Video Editor.

Runs inside the isolated Faster Whisper environment (numpy + onnxruntime) with python -I. FFmpeg
decodes frames (rotation metadata applied) into a pipe; YuNet (MIT) finds faces; frame differencing
gives a moving-subject centre when no face is found. Prints one JSON report; reads no network.
"""
import argparse
import json
import subprocess
import sys

import numpy as np
import onnxruntime

SIZE = 640
STRIDES = (8, 16, 32)


def detect(session, frame, threshold=.6):
    """YuNet 2023mar decoding (OpenCV FaceDetectorYN), then greedy NMS. Boxes are in frame pixels."""
    h, w = frame.shape[:2]
    blob = np.zeros((SIZE, SIZE, 3), np.float32)
    blob[:h, :w] = frame
    out = dict(zip([o.name for o in session.get_outputs()], session.run(None, {"input": blob.transpose(2, 0, 1)[None]})))
    boxes, scores = [], []
    for stride in STRIDES:
        cols = SIZE // stride
        score = np.sqrt(np.clip(out[f"cls_{stride}"][0, :, 0], 0, 1) * np.clip(out[f"obj_{stride}"][0, :, 0], 0, 1))
        keep = np.nonzero(score >= threshold)[0]
        for index in keep:
            r, c = divmod(int(index), cols)
            dx, dy, dw, dh = out[f"bbox_{stride}"][0, index]
            cx, cy = (c + dx) * stride, (r + dy) * stride
            bw, bh = np.exp(dw) * stride, np.exp(dh) * stride
            boxes.append([cx - bw / 2, cy - bh / 2, bw, bh])
            scores.append(float(score[index]))
    faces = []
    for i in np.argsort(scores)[::-1]:
        x, y, bw, bh = boxes[i]
        if all(iou(boxes[i], f["box"]) < .3 for f in faces):
            faces.append({"box": boxes[i], "score": scores[i]})
    return [{"x": round(float(f["box"][0] / w), 4), "y": round(float(f["box"][1] / h), 4), "w": round(float(f["box"][2] / w), 4),
             "h": round(float(f["box"][3] / h), 4), "score": round(f["score"], 3)} for f in faces[:5]]


def iou(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    return inter / max(1e-6, a[2] * a[3] + b[2] * b[3] - inter)


def motion(previous, gray):
    """Centre of pixels that changed by more than 25 levels, or None when too few moved."""
    diff = np.abs(gray.astype(np.int16) - previous.astype(np.int16)) > 25
    if diff.mean() < .002:
        return None
    ys, xs = np.nonzero(diff)
    return {"x": round(float(xs.mean() / gray.shape[1]), 4), "y": round(float(ys.mean() / gray.shape[0]), 4),
            "area": round(float(diff.mean()), 4)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("ffmpeg")
    parser.add_argument("video")
    parser.add_argument("--width", type=int, required=True)
    parser.add_argument("--height", type=int, required=True)
    parser.add_argument("--fps", type=float, default=2)
    parser.add_argument("--seconds", type=float, default=600)
    a = parser.parse_args()
    if not (16 <= a.width <= SIZE and 16 <= a.height <= SIZE):
        raise SystemExit("Frame size must fit 640x640")
    session = onnxruntime.InferenceSession(a.model, providers=["CPUExecutionProvider"])
    command = [a.ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", a.video, "-t", str(a.seconds), "-map", "0:v:0",
               "-vf", f"fps={a.fps},scale={a.width}:{a.height}", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
    process = subprocess.Popen(command, stdout=subprocess.PIPE)
    size = a.width * a.height * 3
    samples, previous, index = [], None, 0
    while True:
        raw = process.stdout.read(size)
        if len(raw) < size:
            break
        frame = np.frombuffer(raw, np.uint8).reshape(a.height, a.width, 3)
        gray = frame.mean(axis=2)
        samples.append({"t": round(index / a.fps, 3), "faces": detect(session, frame.astype(np.float32)),
                        "motion": motion(previous, gray) if previous is not None else None})
        previous, index = gray, index + 1
    if process.wait():
        raise SystemExit("FFmpeg could not decode the footage")
    json.dump({"version": 1, "fps": a.fps, "width": a.width, "height": a.height, "samples": samples}, sys.stdout)


if __name__ == "__main__":
    main()
