"""Kokoro-82M narration runner. Runs inside the isolated Kokoro venv only.

Uses misaki's English G2P and KModel directly: kokoro.KPipeline imports the
GPL espeak/phonemizer path, which is deliberately not installed. English only
(lang "a" = US, "b" = UK); words without a dictionary pronunciation are
reported as unspoken instead of being guessed.

Usage: python -I kokoro_runner.py MODEL_DIR REQUEST.json OUT_DIR
Request: {"sentences": [...], "voice": "af_heart", "lang": "a", "speed": 1.0}
"""
import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import argparse
import json
import re
import sys
import time
import wave
from pathlib import Path

RATE = 24000
LIMIT = 500  # model context is 512 tokens including the two pad tokens


def peak_memory_mb():
    if sys.platform != "win32":
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
    counters = Counters()
    counters.cb = ctypes.sizeof(Counters)
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    psapi = ctypes.WinDLL("psapi")
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    return round(counters.PeakWorkingSetSize / 1048576, 1)


def chunks(phonemes):
    """Split a phoneme string under the context limit, preferring punctuation then spaces."""
    while len(phonemes) > LIMIT:
        cut = max((phonemes.rfind(mark, 0, LIMIT) for mark in ".!?;:,—"), default=-1)
        if cut < LIMIT // 3:
            cut = phonemes.rfind(" ", 0, LIMIT)
        if cut <= 0:
            cut = LIMIT
        yield phonemes[:cut + 1].strip()
        phonemes = phonemes[cut + 1:]
    if phonemes.strip():
        yield phonemes.strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_dir")
    parser.add_argument("request")
    parser.add_argument("out_dir")
    args = parser.parse_args()
    model_dir = Path(args.model_dir)
    request = json.loads(Path(args.request).read_text(encoding="utf-8"))
    voice = str(request.get("voice") or "af_heart")
    lang = str(request.get("lang") or voice[0])
    speed = float(request.get("speed") or 1.0)
    sentences = [str(s) for s in request.get("sentences") or []]
    if not re.fullmatch(r"[a-z]{2}_[a-z]+", voice) or not (model_dir / "voices" / f"{voice}.pt").is_file():
        raise SystemExit(f"unknown voice {voice}")
    if lang not in {"a", "b"} or voice[0] != lang:
        raise SystemExit("only English voices are installed (lang a or b, matching the voice prefix)")
    if not 0.5 <= speed <= 2.0:
        raise SystemExit("speed must be between 0.5 and 2.0")
    if not sentences or any(len(s) > 2000 for s in sentences):
        raise SystemExit("give 1 or more sentences of at most 2000 characters")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    started = time.perf_counter()
    import importlib.util
    import types

    import torch
    # Register the kokoro package without running its __init__, which imports
    # KPipeline and through it the GPL espeak/phonemizer modules.
    package = types.ModuleType("kokoro")
    package.__path__ = list(importlib.util.find_spec("kokoro").submodule_search_locations)
    sys.modules["kokoro"] = package
    from kokoro.model import KModel
    from loguru import logger
    from misaki import en

    logger.disable("kokoro")

    threads = max(1, min(8, (os.cpu_count() or 4) - 2))
    torch.set_num_threads(threads)
    model = KModel(repo_id="hexgrad/Kokoro-82M", config=str(model_dir / "config.json"),
                   model=str(model_dir / "kokoro-v1_0.pth")).eval()
    g2p = en.G2P(trf=False, british=lang == "b", fallback=None, unk="")
    pack = torch.load(model_dir / "voices" / f"{voice}.pt", weights_only=True)
    load_seconds = time.perf_counter() - started

    results, total_audio, total_synth = [], 0.0, 0.0
    for index, text in enumerate(sentences):
        print(f"sentence {index + 1}/{len(sentences)}", file=sys.stderr, flush=True)
        began = time.perf_counter()
        phonemes, tokens = g2p(text)
        unspoken = [t.text for t in tokens or [] if re.search(r"\w", t.text) and not t.phonemes]
        parts = []
        with torch.no_grad():
            for piece in chunks(phonemes):
                parts.append(model(piece, pack[len(piece) - 1], speed).numpy())
        import numpy as np
        audio = np.concatenate(parts) if parts else np.zeros(int(RATE * 0.2), dtype=np.float32)
        pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
        name = f"sentence-{index:03d}.wav"
        with wave.open(str(out_dir / name), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(RATE)
            handle.writeframes(pcm.tobytes())
        synth = time.perf_counter() - began
        seconds = len(pcm) / RATE
        total_audio += seconds
        total_synth += synth
        results.append({"index": index, "file": name, "seconds": round(seconds, 3),
                        "synthesis_seconds": round(synth, 3), "phonemes": phonemes, "unspoken": unspoken})
    print(json.dumps({
        "sentences": results, "voice": voice, "lang": lang, "speed": speed,
        "load_seconds": round(load_seconds, 3), "synthesis_seconds": round(total_synth, 3),
        "audio_seconds": round(total_audio, 3),
        "real_time_factor": round(total_synth / total_audio, 3) if total_audio else None,
        "peak_memory_mb": peak_memory_mb(), "device": "cpu", "torch_threads": threads,
    }))


if __name__ == "__main__":
    main()
