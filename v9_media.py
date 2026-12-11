"""Deterministic local media analysis, captions and original sound cues."""
from array import array
import json
import math
import random
import re
from html import unescape
import subprocess
import sys
import wave
from pathlib import Path

import execution

RATE = 16000
ANALYSIS_LIMIT = 120
CUES = {"click", "pop", "whoosh", "impact", "riser", "ambience"}


def capture(path, arguments, *, start=0, duration=ANALYSIS_LIMIT):
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "2",
         "-ss", str(start), *execution.media_input(path), "-t", str(duration),
         "-filter_threads", "2", *arguments, "pipe:1"],
        capture_output=True, check=True, timeout=90,
    )
    return result.stdout


def waveform(path, start=0, duration=30, buckets=240):
    execution.number(start, 0, 86400)
    execution.number(duration, .1, ANALYSIS_LIMIT)
    raw = capture(path, ["-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(RATE), "-f", "s16le"],
                  start=start, duration=duration)
    samples = array("h", raw)
    if sys.byteorder != "little":
        samples.byteswap()
    if not samples:
        raise ValueError("No decoded audio in this range")
    count = min(buckets, len(samples))
    peaks = []
    for index in range(count):
        segment = samples[index * len(samples) // count:(index + 1) * len(samples) // count]
        peaks.append(round(max(abs(sample) for sample in segment) / 32768, 4))
    return {"start": start, "duration": len(samples) / RATE, "peaks": peaks,
            "sample_rate": RATE, "peak": max(peaks)}


def analyze(path):
    metadata = execution.probe(path)
    stream = next((item for item in metadata.get("streams", []) if item.get("codec_type") == "video"), None)
    if stream is None:
        raise ValueError("Reference analysis requires a video stream")
    frame_bytes = 64 * 36
    raw = capture(path, ["-map", "0:v:0", "-an", "-vf", "fps=2,scale=64:36", "-pix_fmt", "gray", "-f", "rawvideo"])
    frames = [raw[i:i + frame_bytes] for i in range(0, len(raw), frame_bytes)]
    if not frames or len(frames[-1]) != frame_bytes:
        raise ValueError("The reference provided no complete sampled frame")
    duration = min(float(metadata.get("format", {}).get("duration") or len(frames) / 2), ANALYSIS_LIMIT)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("The reference has no usable duration")
    shots = []
    start = 0.0
    differences = []
    for i, (previous, current) in enumerate(zip(frames, frames[1:]), 1):
        score = sum(abs(a - b) for a, b in zip(previous, current)) / (frame_bytes * 255)
        at = i / 2
        if score >= .22 and at < duration and at - start >= .5:
            shots.append(shot(start, at, differences, score))
            start, differences = at, []
        else:
            differences.append(score)
    shots.append(shot(start, duration, differences, None))
    return {"sample_interval": .5, "duration": duration, "limit_seconds": ANALYSIS_LIMIT,
            "width": stream.get("width"), "height": stream.get("height"),
            "audio_present": any(item.get("codec_type") == "audio" for item in metadata.get("streams", [])),
            "shots": shots, "unknowns": ["Subject identity, composition, overlays, camera vs. subject motion", "Speech, audio events and production origin"]}


def shot(start, end, differences, boundary):
    return {"start": start, "end": end, "duration": round(end - start, 3),
            "visual_change": round(sum(differences) / len(differences), 4) if differences else None,
            "cut_candidate_score": round(boundary, 4) if boundary is not None else None}


def caption_text(captions, format):
    lines = ["WEBVTT", ""] if format == "vtt" else []
    for index, caption in enumerate(captions, 1):
        a, b = (execution.timestamp(caption[key]) for key in ("start", "end"))
        if format == "vtt":
            a, b = a.replace(",", "."), b.replace(",", ".")
        text = caption["text"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        lines.extend((str(index), f"{a} --> {b}", text, ""))
    return "\n".join(lines) + "\n"


def parse_captions(text):
    timestamp = r"(?:[0-9]{1,2}:)?[0-9]{2}:[0-9]{2}[.,][0-9]{3}"
    pattern = re.compile(rf"^({timestamp})\s+-->\s+({timestamp})(?:\s+[^\n]*)?$")
    rows = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.splitlines()
        if not lines or lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        match = next(((i, groups) for i, line in enumerate(lines[:2]) if (groups := pattern.fullmatch(line.strip()))), None)
        if match is None:
            raise ValueError("Invalid subtitle timestamp")
        index, groups = match
        timing = []
        for value in groups.groups():
            total = 0.0
            for part in value.replace(",", ".").split(":"):
                total = total * 60 + float(part)
            timing.append(total)
        caption = unescape("\n".join(lines[index + 1:])).strip()
        if not caption or len(caption) > 300 or len(rows) >= 2000:
            raise ValueError("Subtitle text or cue count exceeds the timeline limit")
        if timing[1] <= timing[0] or (rows and timing[0] < rows[-1]["end"]):
            raise ValueError("Subtitle cues must be ordered and nonoverlapping")
        rows.append({"start": timing[0], "end": timing[1], "text": caption})
    if not rows:
        raise ValueError("Subtitle file contains no cues")
    return rows


def sound(cues, duration, seed, out):
    rate = 24000
    execution.number(duration, .2, 30)
    channels = [array("f", [0]) * int(rate * duration) for _ in range(2)]
    rng = random.Random(seed)
    for cue in cues:
        kind = cue["kind"]
        if kind not in CUES:
            raise ValueError("Unknown sound cue")
        start = int(rate * cue["at"])
        count = min(int(rate * cue["duration"]), len(channels[0]) - start)
        if count <= 0:
            continue
        pan = cue["pan"]
        gains = (cue["gain"] * math.sqrt((1 - pan) / 2), cue["gain"] * math.sqrt((1 + pan) / 2))
        frequency = {"click": 1200, "pop": 380, "whoosh": 180, "impact": 78, "riser": 180, "ambience": 128}[kind]
        for index in range(count):
            t = index / rate
            x = index / count
            edge = min(1, t / .006, (count - index - 1) / (rate * .015))
            if kind == "whoosh":
                signal = rng.uniform(-1, 1) * math.sin(math.pi * x)
            elif kind == "riser":
                signal = math.sin(2 * math.pi * frequency * t * (1 + 2 * x)) * x
            elif kind == "ambience":
                signal = (math.sin(2 * math.pi * frequency * t) + math.sin(2 * math.pi * frequency * 1.5 * t)) * .25
            else:
                signal = math.sin(2 * math.pi * frequency * t * (1 - .34 * x)) * math.exp(-6 * x)
            for channel, gain in zip(channels, gains):
                channel[start + index] += signal * gain * edge * .75
    pcm = array("h", (int(max(-1, min(1, value)) * 32767) for frame in zip(*channels) for value in frame))
    if sys.byteorder != "little":
        pcm.byteswap()
    with wave.open(str(out), "wb") as handle:
        handle.setparams((2, 2, rate, 0, "NONE", "not compressed"))
        handle.writeframes(pcm.tobytes())


def workflow(project, graph, output, *, config=None):
    inference_config = config
    import local_providers

    results = {}
    for node in graph:
        operation = node["operation"]
        config = node["config"]
        if operation == "analyze":
            result = analyze(execution.src(project, config["file"]))
        elif operation == "waveform":
            result = waveform(execution.src(project, config["file"]))
        elif operation == "text":
            # Prior results never become model instructions or parameters.
            if config["provider"] == "ollama":
                import ollama_inference
                result = ollama_inference.chat(config["model"], "refinement", config["prompt"],
                                               config=inference_config, reviewed=False, project=project)
            else:
                result = local_providers.generate(config["provider"], config["model"], config["prompt"])
        else:
            raise ValueError("Unsupported workflow operation")
        results[node["id"]] = result
    Path(output).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
