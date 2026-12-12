"""Local narration with Kokoro-82M (Apache-2.0).

Script -> sentences -> one cached take per sentence -> Faster Whisper word alignment -> mastered WAV -> timeline.
Kokoro runs only in its isolated environment (python setup_manager.py install-kokoro) with weights approved by a
named reviewer (python setup_manager.py kokoro-model --approve-as NAME). English only: the GPL espeak-ng
phonemizer that Kokoro uses for other languages and unknown words is deliberately not installed.
"""
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from difflib import SequenceMatcher
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

import execution
import local_engines
import production
import studio

ROOT = Path(__file__).resolve().parent
RUNNER = ROOT / "engines" / "kokoro_runner.py"
PIN = {"repo": "hexgrad/Kokoro-82M", "revision": "f3ff3571791e39611d31c381e3a41a3af07b4987",
       "weights": "kokoro-v1_0.pth", "sha256": "496dba118d1a58f5f3db2efc88dbdc216e0483fc89fe6e47ee1f2c53f18ad1e4",
       "bytes": 327212226, "license": "Apache-2.0", "package": "0.9.4"}
ACCENTS = {"a": "American English", "b": "British English"}
INLINE = re.compile(r"\[([^\]\n]{1,60})\]\(/[^)\n]{1,160}/\)")
LIMITATION = ("English only. Words missing from the built-in dictionary are skipped and listed; give their pronunciation "
              "inline as [word](/phonemes/). Other languages need the GPL espeak-ng phonemizer, which is not installed.")


class Sentence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=600)
    take: int = Field(default=0, ge=0, le=999)


class Narration(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    voice: str = Field(default="af_heart", pattern=r"^[ab][fm]_[a-z]{2,20}$")
    speed: float = Field(default=1.0, ge=.5, le=2)
    pause: float = Field(default=.35, ge=0, le=3)
    lufs: float = Field(default=-16, ge=-24, le=-12)
    true_peak: float = Field(default=-1.5, ge=-6, le=-.5)
    sentences: list[Sentence] = Field(default_factory=list, max_length=200)


def model_dir():
    return Path(os.getenv("STUDIO_KOKORO_MODEL") or ROOT / ".local-runtime" / "models" / "kokoro-82m")


def weights():
    return model_dir() / PIN["weights"]


def status():
    python = local_engines.venv_python("kokoro")
    sidecar = Path(str(weights()) + ".approval.json")
    approval = production.read(sidecar, {}) if sidecar.is_file() else {}
    ready = python.is_file() and weights().is_file() and approval.get("approved") is True
    return {"id": "kokoro", "ready": ready, "python": python.is_file(), "model_present": weights().is_file(),
            "approved": approval.get("approved") is True, "license": approval.get("license"),
            "version": approval.get("version"), "reviewer": approval.get("reviewer") or None,
            "package": local_engines.installed_version("kokoro", "kokoro"), "languages": ACCENTS, "limitation": LIMITATION,
            "remediation": None if ready else "Run python setup_manager.py install-kokoro, then python setup_manager.py "
                                              "kokoro-model --approve-as \"Your name\" (docs/v10.1/narration.md)."}


def voices():
    folder = model_dir() / "voices"
    rows = []
    for path in sorted(folder.glob("*.pt")) if folder.is_dir() else []:
        match = re.fullmatch(r"([ab])([fm])_([a-z]+)", path.stem)
        if match:
            rows.append({"id": path.stem, "lang": match[1], "accent": ACCENTS[match[1]],
                         "gender": "female" if match[2] == "f" else "male", "name": match[3].title()})
    return rows


def split(script):
    """Sentences from a script: line breaks and sentence-ending punctuation, never inside an inline pronunciation."""
    rows = []
    for line in script.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            rows += [part.strip() for part in re.split(r"(?<=[.!?])\s+(?![^\[]*\])", line) if part.strip()]
    if len(rows) > 200 or any(len(row) > 600 for row in rows):
        raise ValueError("Use at most 200 sentences of up to 600 characters each")
    return rows


def spoken(text):
    """The words a listener hears: inline pronunciations reduced to their written word."""
    return INLINE.sub(lambda m: m[1], text)


def key(doc, sentence):
    raw = json.dumps([sentence.text, sentence.take, doc.voice, round(doc.speed, 3), PIN["revision"]])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def folder(project):
    path = production.state(project) / "narration"
    if path.is_symlink():
        raise ValueError("Symlink narration folder rejected")
    path.mkdir(exist_ok=True)
    return path


def load(project):
    data = production.read(folder(project) / "narration.json", None)
    return Narration.model_validate(data) if data else Narration()


def save(project, doc):
    """Store the narration and delete takes it no longer uses."""
    base = folder(project)
    production.save(base / "narration.json", doc.model_dump())
    keep = {f"take-{key(doc, s)}.wav" for s in doc.sentences}
    index = production.read(base / "takes.json", {})
    for path in base.glob("take-*.wav"):
        if path.name not in keep:
            path.unlink(missing_ok=True)
            index.pop(path.name, None)
    production.save(base / "takes.json", index)
    return doc


def synthesize(project, doc, progress=None, timeout=1800):
    """Generate the takes this narration lacks; reuse cached ones. Returns one row per sentence."""
    state = status()
    if not state["ready"]:
        raise ValueError(state["remediation"])
    if not doc.sentences:
        raise ValueError("Add a narration script first")
    record = execution.verify_model(weights())
    base = folder(project)
    index = production.read(base / "takes.json", {})
    names = [f"take-{key(doc, s)}.wav" for s in doc.sentences]
    missing = [i for i, name in enumerate(names) if name not in index or not (base / name).is_file()]
    report = {"generated": len(missing), "reused": len(names) - len(missing)}
    if missing:
        with tempfile.TemporaryDirectory() as scratch:
            request = Path(scratch) / "request.json"
            request.write_text(json.dumps({"sentences": [doc.sentences[i].text for i in missing], "voice": doc.voice,
                                           "lang": doc.voice[0], "speed": doc.speed}), encoding="utf-8")
            out = Path(scratch) / "takes"
            result_file = Path(scratch) / "result.json"
            with result_file.open("w", encoding="utf-8") as sink:  # a file, not a pipe: no deadlock on large results
                process = subprocess.Popen([local_engines.venv_python("kokoro"), "-I", RUNNER, model_dir(), request, out],
                                           stdout=sink, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            tail = []
            started = time.monotonic()
            for line in process.stderr:
                tail = (tail + [line.rstrip()])[-20:]
                match = re.fullmatch(r"sentence (\d+)/(\d+)\s*", line)
                if match and progress:
                    progress(int(match[1]) - 1, int(match[2]), f"Speaking sentence {match[1]} of {match[2]}")
                if time.monotonic() - started > timeout:
                    process.kill()
            if process.wait():
                raise ValueError("Kokoro failed: " + " | ".join(tail[-3:]))
            data = json.loads(result_file.read_text(encoding="utf-8"))
            for row, i in zip(data["sentences"], missing):
                shutil.move(out / row["file"], base / names[i])
                index[names[i]] = {k: row[k] for k in ("seconds", "synthesis_seconds", "unspoken")}
            report.update({k: data[k] for k in ("load_seconds", "synthesis_seconds", "audio_seconds",
                                                 "real_time_factor", "peak_memory_mb", "device", "torch_threads")})
        production.save(base / "takes.json", index)
    report["model"] = record["version"]
    report["takes"] = [{"index": i, "text": s.text, "take": s.take, "file": names[i], **index[names[i]]}
                       for i, s in enumerate(doc.sentences)]
    return report


def loudness(path):
    result = execution.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "info", "-i", path,
                            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], timeout=600)
    matches = re.findall(r"\{[^{}]*\}", result.stderr, re.S)
    if not matches:
        raise ValueError("No loudness measurements")
    values = json.loads(matches[-1])
    return {k: float(values[k]) for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


NUMBERS = {w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                            "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
NUMBERS.update({w: str(n) for n, w in zip(range(30, 100, 10), "thirty forty fifty sixty seventy eighty ninety".split())})
SHORT = {"dr": "doctor", "mr": "mister", "mrs": "missus", "st": "saint", "vs": "versus", "ok": "okay"}


def tokens(text):
    """Comparable words: hyphens split, common abbreviations expanded and number words up to ninety as digits, so
    "Dr." and "Doctor" or "16" and "sixteen" count as the same spoken word."""
    import auto_editor
    words = (auto_editor.token(w) for w in re.split(r"[\s\-–—/]+|(?<=\d)\.(?=\d)|(?<=\d)\s*\.(?=\d)", spoken(text)))
    return [NUMBERS.get(t, SHORT.get(t, t)) for t in words if t]


def timed(words, heard, start, end):
    """Time each script word from the matching heard word; spread unmatched words over the gap between neighbours."""
    import auto_editor
    norm = [auto_editor.token(w) for w in words]
    times = [None] * len(words)
    for tag, i1, i2, j1, _ in SequenceMatcher(None, norm, [auto_editor.token(h["word"]) for h in heard],
                                               autojunk=False).get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                times[i1 + k] = (heard[j1 + k]["start"], heard[j1 + k]["end"])
    i = 0
    while i < len(times):
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < len(times) and times[j] is None:
            j += 1
        a = times[i - 1][1] if i else start
        b = times[j][0] if j < len(times) else end
        step = max(b - a, .05 * (j - i)) / (j - i)
        for k in range(i, j):
            times[k] = (a + step * (k - i), a + step * (k - i + 1))
        i = j
    return [(round(a, 3), round(max(b, a + .02), 3)) for a, b in times]


def captions(sentences, chunk=7):
    rows = []
    for row in sentences:
        words = spoken(row["text"]).split()
        times = timed(words, row["heard_words"], row["offset"], row["offset"] + row["seconds"])
        for n in range(0, len(words), chunk):
            part = list(zip(words[n:n + chunk], times[n:n + chunk]))
            rows.append({"start": part[0][1][0], "end": part[-1][1][1], "text": " ".join(w for w, _ in part)[:300],
                         "words": [{"start": a, "end": b, "text": w[:60]} for w, (a, b) in part]})
    return rows


def render(project, params, out, progress=None, report_name=None):
    """Synthesize missing takes, join them with pauses, master to the loudness target and align with Faster Whisper."""
    import auto_editor
    doc = Narration.model_validate(params["narration"])
    takes = synthesize(project, doc, progress)
    base = folder(project)
    gap = int(24000 * doc.pause)
    with tempfile.TemporaryDirectory() as scratch:
        joined, mastered = Path(scratch) / "joined.wav", Path(scratch) / "mastered.wav"
        offset, rows = 0.0, []
        with wave.open(str(joined), "wb") as target:
            target.setnchannels(1)
            target.setsampwidth(2)
            target.setframerate(24000)
            for n, take in enumerate(takes["takes"]):
                with wave.open(str(base / take["file"]), "rb") as source:
                    if (source.getnchannels(), source.getsampwidth(), source.getframerate()) != (1, 2, 24000):
                        raise ValueError("Unexpected take format")
                    frames = source.readframes(source.getnframes())
                target.writeframes(frames + (b"\0\0" * gap if n + 1 < len(takes["takes"]) else b""))
                seconds = len(frames) / 48000
                rows.append({**take, "offset": round(offset, 3)})
                offset += seconds + (doc.pause if n + 1 < len(takes["takes"]) else 0)
        if progress:
            progress(None, None, "Mastering the narration")
        measured = loudness(joined)
        if not all(math.isfinite(v) for v in measured.values()):
            raise ValueError("The narration is silent; check the script")
        peak = 10 ** (doc.true_peak / 20)
        execution.ff(["-i", joined, "-af",
                      f"loudnorm=I={doc.lufs}:TP={doc.true_peak}:LRA=11:linear=true:measured_I={measured['input_i']}:"
                      f"measured_TP={measured['input_tp']}:measured_LRA={measured['input_lra']}:"
                      f"measured_thresh={measured['input_thresh']}:offset={measured['target_offset']},"
                      f"aresample=48000,alimiter=limit={peak:.6f}:level=0:attack=5:release=50:latency=1",
                      "-ar", "48000", "-c:a", "pcm_s16le", mastered])
        final = loudness(mastered)
        if progress:
            progress(None, None, "Aligning words with Faster Whisper")
        began = time.perf_counter()
        speech = Path(scratch) / "speech16k.wav"
        execution.ff(["-i", mastered, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", speech])
        transcript = auto_editor.transcribe(speech, "en")
        align_seconds = time.perf_counter() - began
        heard = auto_editor.flatten(transcript)
        total_err = total_words = 0
        for n, row in enumerate(rows):
            lo = row["offset"] - (doc.pause / 2 if n else 1)
            hi = row["offset"] + row["seconds"] + (doc.pause / 2 if n + 1 < len(rows) else 1)
            # By end time: Whisper often starts a sentence's first word early, inside the preceding pause.
            row["heard_words"] = [w for w in heard if lo <= w["end"] - .05 < hi]
            expected = tokens(row["text"])
            got = tokens(" ".join(w["word"] for w in row["heard_words"]))
            errors = distance(expected, got)
            row["heard"] = " ".join(w["word"].strip() for w in row["heard_words"])
            row["wer"] = round(errors / max(1, len(expected)), 3)
            total_err, total_words = total_err + errors, total_words + len(expected)
        report = {
            "version": 1, "kind": "narration", "output": (report_name + out.suffix) if report_name else out.name, "voice": doc.voice, "accent": ACCENTS[doc.voice[0]],
            "speed": doc.speed, "pause": doc.pause, "seconds": round(offset, 3),
            "targets": {"lufs": doc.lufs, "true_peak": doc.true_peak},
            "measured": {"lufs": final["input_i"], "true_peak": final["input_tp"], "lra": final["input_lra"]},
            "wer": round(total_err / max(1, total_words), 3), "words": total_words,
            "unspoken": sorted({w for row in rows for w in row["unspoken"]}),
            "synthesis": {k: takes.get(k) for k in ("generated", "reused", "load_seconds", "synthesis_seconds",
                                                    "real_time_factor", "peak_memory_mb", "device", "model")},
            "alignment": {"engine": "faster-whisper", "seconds": round(align_seconds, 2), "fallback": transcript.get("fallback")},
            "sentences": [{k: row[k] for k in ("index", "text", "file", "offset", "seconds", "wer", "heard", "unspoken")}
                          for row in rows],
            "captions": captions(rows), "limitation": LIMITATION,
            "note": "Word error rate compares the script with what Faster Whisper heard; it measures intelligibility, "
                    "not naturalness. Listen before publishing.",
        }
        execution.probe(mastered)
        shutil.copyfile(mastered, out)
    production.save(base / ((report_name or out.stem) + ".report.json"), report)
    return report


def report(project, output):
    name = Path(production.filename(output)).stem + ".report.json"
    data = production.read(folder(project) / name, None)
    if not data:
        raise ValueError("Render this narration first")
    return data


def register(app, queue, local_project, apply_timeline):
    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    class Script(BaseModel):
        model_config = ConfigDict(extra="forbid")
        script: str = Field(min_length=1, max_length=40000)

    class Render(BaseModel):
        model_config = ConfigDict(extra="forbid")
        narration: Narration
        output: str = Field(min_length=5, max_length=120, pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._-]*\.wav$")

    class Takes(BaseModel):
        model_config = ConfigDict(extra="forbid")
        narration: Narration

    class Insert(BaseModel):
        model_config = ConfigDict(extra="forbid")
        output: str = Field(min_length=5, max_length=120)
        offset: float = Field(default=0, ge=0, le=600)
        gain: float = Field(default=1, ge=0, le=2)
        captions: bool = True

    @app.get("/api/narration/status")
    def narration_status():
        return {**status(), "voices": voices()}

    @app.post("/api/narration/split")
    def narration_split(body: Script):
        return {"sentences": split(body.script)}

    @app.get("/api/projects/{slug}/narration")
    def narration_get(slug: str):
        local_project(slug)
        doc = load(slug)
        index = production.read(folder(slug) / "takes.json", {})
        takes = [index.get(f"take-{key(doc, s)}.wav") and {"file": f"take-{key(doc, s)}.wav", **index[f"take-{key(doc, s)}.wav"]}
                 for s in doc.sentences]
        reports = sorted((p.name.removesuffix(".report.json") + ".wav" for p in folder(slug).glob("*.report.json")
                          if (studio.existing(slug) / "exports" / (p.name.removesuffix(".report.json") + ".wav")).is_file()))
        return {"narration": doc.model_dump(), "takes": takes, "renders": reports}

    @app.put("/api/projects/{slug}/narration")
    def narration_put(slug: str, body: Takes):
        local_project(slug)
        return {"narration": save(slug, body.narration).model_dump()}

    @app.post("/api/projects/{slug}/narration/takes", status_code=201)
    def narration_takes(slug: str, body: Takes):
        """Queue generation of the missing per-sentence takes, for preview before mastering."""
        local_project(slug)
        _ready(body.narration)
        save(slug, body.narration)
        return queue().submit(slug, {"operation": "narration-takes", "output": f"narration-takes-{os.urandom(4).hex()}.json",
                                     "params": {"narration": body.narration.model_dump()}})

    @app.post("/api/projects/{slug}/narration/render", status_code=201)
    def narration_render(slug: str, body: Render):
        local_project(slug)
        _ready(body.narration)
        save(slug, body.narration)
        return queue().submit(slug, {"operation": "narration", "output": body.output,
                                     "params": {"narration": body.narration.model_dump()}})

    @app.get("/api/projects/{slug}/narration/takes/{name}")
    def narration_take(slug: str, name: str):
        local_project(slug)
        if not re.fullmatch(r"take-[a-f0-9]{20}\.wav", name) or not (folder(slug) / name).is_file():
            raise HTTPException(404, "Take not found")
        return FileResponse(folder(slug) / name, media_type="audio/wav")

    @app.get("/api/projects/{slug}/narration/report/{output}")
    def narration_report(slug: str, output: str):
        local_project(slug)
        return report(slug, output)

    @app.post("/api/projects/{slug}/narration/insert")
    def narration_insert(slug: str, body: Insert):
        """Copy a rendered narration into the project media and add it to the timeline on the voice bus."""
        local_project(slug)
        data = report(slug, body.output)
        project = studio.existing(slug)
        exported = production.local_file(studio.directory(project, "exports"), body.output)
        if not exported.is_file():
            raise ValueError("Render this narration first")
        source = production.local_file(studio.directory(project, "source"), body.output)
        if source.exists() and production.digest(source) != production.digest(exported):
            raise ValueError("A different source file already has this name")
        if not source.exists():
            shutil.copyfile(exported, source)
        current = production.read(project / "timeline-v8.json", None) or {}
        timeline = {"version": 1, **current}
        timeline.setdefault("clips", [])
        timeline["audio"] = [t for t in timeline.get("audio", []) if t.get("file") != body.output] + [
            {"file": body.output, "offset": body.offset, "gain": body.gain, "bus": "voice"}]
        added = 0
        if body.captions and not timeline.get("captions"):
            timeline["captions"] = [{**c, "start": c["start"] + body.offset, "end": c["end"] + body.offset,
                                     "words": [{**w, "start": w["start"] + body.offset, "end": w["end"] + body.offset}
                                               for w in c["words"]]} for c in data["captions"]]
            added = len(timeline["captions"])
        if not timeline["clips"]:
            raise ValueError("Add footage to the timeline first; the narration WAV is in Exports for audio-only use")
        manifest = apply_timeline(slug, timeline)
        return {"timeline": manifest.model_dump(), "captions_added": added,
                "captions_kept": bool(body.captions and not added)}

    def _ready(doc):
        state = status()
        if not state["ready"]:
            raise ValueError(state["remediation"])
        if not doc.sentences:
            raise ValueError("Add a narration script first")
        if not (model_dir() / "voices" / f"{doc.voice}.pt").is_file():
            raise ValueError("Choose an installed voice")


def run_job(project, operation, params, out, progress, output):
    if operation == "narration":
        render(project, params, out, progress, report_name=Path(output).stem)
    else:
        result = synthesize(project, Narration.model_validate(params["narration"]), progress)
        out.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    print(json.dumps({**status(), "voices": len(voices())}, indent=2))
    sys.exit(0)
