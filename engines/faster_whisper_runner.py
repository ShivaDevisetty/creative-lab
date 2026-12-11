"""Faster Whisper word-timestamp runner. Runs only inside its isolated environment and prints JSON.

No network: the model is a local directory and Hugging Face downloads are disabled.
"""
import argparse
import json
import os
import sys
import time

os.environ["HF_HUB_OFFLINE"] = "1"


def cuda_dll_dirs():
    """Expose pip-installed NVIDIA cuBLAS/cuDNN DLLs to CTranslate2 on Windows."""
    if os.name != "nt":
        return
    import importlib.util
    for package in ("nvidia.cublas", "nvidia.cudnn"):
        try:
            spec = importlib.util.find_spec(package)
        except ModuleNotFoundError:
            continue
        for base in (spec.submodule_search_locations or []) if spec else []:
            path = os.path.join(base, "bin")
            if os.path.isdir(path):
                os.add_dll_directory(path)
                os.environ["PATH"] = path + os.pathsep + os.environ.get("PATH", "")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("audio")
    parser.add_argument("--language", default="auto")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--compute-type", default="int8")
    parser.add_argument("--beam-size", type=int, default=5)
    args = parser.parse_args()
    if args.device == "cuda":
        cuda_dll_dirs()
    from faster_whisper import WhisperModel

    # PyAV 19 rejects an argument faster-whisper 1.2.1 passes, so decode the caller's 16 kHz mono PCM WAV here.
    import wave
    import numpy
    with wave.open(args.audio, "rb") as handle:
        if (handle.getframerate(), handle.getnchannels(), handle.getsampwidth()) != (16000, 1, 2):
            raise SystemExit("Expected 16 kHz mono 16-bit PCM WAV")
        audio = numpy.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2").astype(numpy.float32) / 32768.0

    started = time.perf_counter()
    model = WhisperModel(args.model, device=args.device, compute_type=args.compute_type,
                         local_files_only=True, cpu_threads=min(8, os.cpu_count() or 4))
    loaded = time.perf_counter()
    segments, info = model.transcribe(audio, language=None if args.language == "auto" else args.language,
                                      word_timestamps=True, beam_size=args.beam_size,
                                      condition_on_previous_text=False, vad_filter=False)
    rows = []
    for segment in segments:
        rows.append({"start": round(segment.start, 3), "end": round(segment.end, 3), "text": segment.text.strip(),
                     "avg_logprob": round(segment.avg_logprob, 4), "no_speech_prob": round(segment.no_speech_prob, 4),
                     "words": [{"start": round(word.start, 3), "end": round(word.end, 3), "word": word.word.strip(),
                                "probability": round(word.probability, 4)} for word in segment.words or []]})
    finished = time.perf_counter()
    json.dump({"engine": "faster-whisper", "language": info.language,
               "language_probability": round(info.language_probability, 4), "duration": round(info.duration, 3),
               "device": args.device, "compute_type": args.compute_type, "segments": rows,
               "timing": {"load_seconds": round(loaded - started, 3), "transcribe_seconds": round(finished - loaded, 3)}},
              sys.stdout)


if __name__ == "__main__":
    main()
