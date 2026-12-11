"""Local acceptance run for the Auto Video Editor (Windows, real Faster Whisper, real queue worker).

Starts a separate Studio on port 8766 with its own database, imports a synthetic talking-head clip
generated from known text, analyzes it, applies the plan, renders a preview and an approved final
1080x1920 MP4, then measures the result against the known script and word timings.
Evidence is written to .local-runtime/evidence/ and never committed.

    .venv\\Scripts\\python.exe tests\\acceptance_auto_editor.py
"""
import difflib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import auto_editor  # noqa: E402
import execution  # noqa: E402
import studio  # noqa: E402

PORT = 8766
BASE = f"http://127.0.0.1:{PORT}"
SLUG = "auto-editor-acceptance"
SCRIPT = [
    ("Most people edit their videos the slow way.", 900),
    ("Today I will show you how to cut", 700),
    ("Today I will show you how to cut a talking head video in minutes.", 1300),
    ("First, remove the long pauses between your sentences.", 450),
    ("Second, keep the best take when you repeat yourself.", 1600),
    ("Third, add captions so people can follow without sound.", 700),
    ("That is the whole workflow.", 600),
]
ABANDONED = 1  # index of the restarted sentence the editor should remove


def norm(text):
    return re.sub(r"[^a-z0-9' ]", "", text.lower()).split()


def wer(reference, hypothesis):
    matcher = difflib.SequenceMatcher(a=reference, b=hypothesis, autojunk=False)
    errors = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal")
    return errors / len(reference)


def aligned_starts(truth, words):
    """Pairs of (true start, measured start) for words matched by text."""
    a = [(norm(w["word"]) or [""])[0] for w in truth]
    b = [(norm(w["word"]) or [""])[0] for w in words]
    matcher = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    return [(truth[m.a + k]["start"], words[m.b + k]["start"]) for m in matcher.get_matching_blocks() for k in range(m.size)]


class Vram:
    def __init__(self):
        self.peak, self.base, self.stop = 0, None, threading.Event()

    def run(self):
        while not self.stop.is_set():
            try:
                used = int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                          capture_output=True, text=True, timeout=5).stdout.split()[0])
                self.base = used if self.base is None else self.base
                self.peak = max(self.peak, used)
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                pass
            time.sleep(.25)


def make_fixture(folder):
    spec = folder / "script.json"
    spec.write_text(json.dumps([{"text": t, "pause_ms": p} for t, p in SCRIPT]), encoding="utf-8")
    wav, words = folder / "speech.wav", folder / "truth.json"
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    str(ROOT / "tests" / "fixtures" / "speech_fixture.ps1"), "-Spec", str(spec), "-Wav", str(wav),
                    "-Words", str(words)], check=True, capture_output=True, timeout=120)
    truth = sorted(json.loads(words.read_text(encoding="utf-8-sig")), key=lambda w: w["start"])
    video = folder / "talking-head-landscape.mp4"
    # Synthetic landscape "presenter": a moving test card with the speech track (no real person).
    execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30",
                   "-i", str(wav), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                   "-shortest", str(video)])
    return video, truth


def wait(client, job, timeout=900):
    deadline = time.time() + timeout
    while time.time() < deadline:
        row = next(j for j in client.get("/api/jobs").json() if j["id"] == job["id"])
        if row["status"] in {"done", "failed", "cancelled"}:
            if row["status"] != "done":
                raise SystemExit(f"Job {row['spec']['operation']} {row['status']}: {row['error']}")
            return row
        time.sleep(.5)
    raise SystemExit("Job timed out")


def main():
    evidence = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "fixture": "synthetic Windows System.Speech voice and test card"}
    runtime = ROOT / ".local-runtime" / "acceptance"
    runtime.mkdir(parents=True, exist_ok=True)
    server = subprocess.Popen([sys.executable, "-c", "import sys,uvicorn,studio_api;"
                               f"uvicorn.run(studio_api.create_app(sys.argv[1]),host='127.0.0.1',port={PORT},log_level='warning')",
                               str(runtime / "studio.sqlite3")], cwd=ROOT)
    vram = Vram()
    threading.Thread(target=vram.run, daemon=True).start()
    try:
        client = httpx.Client(base_url=BASE, timeout=120)
        for _ in range(60):
            try:
                if client.get("/").status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(.5)
        client.headers["X-Studio-Request"] = "1"
        if client.post("/api/projects", json={"slug": SLUG, "title": "Auto Editor acceptance"}).status_code not in (201, 400):
            raise SystemExit("Could not create the acceptance project")
        with tempfile.TemporaryDirectory() as folder:
            video, truth = make_fixture(Path(folder))
            name = f"talk-{int(time.time())}.mp4"
            with video.open("rb") as handle:
                uploaded = client.post(f"/api/projects/{SLUG}/assets", files={"file": (name, handle, "video/mp4")})
            assert uploaded.status_code == 201, uploaded.text
        url = f"/api/projects/{SLUG}/auto-editor"
        started = time.perf_counter()
        job = client.post(url + "/analyze", json={"source": name})
        assert job.status_code == 201, job.text
        done = wait(client, job.json())
        evidence["analysis_seconds"] = round(time.perf_counter() - started, 2)
        report = client.get(f"/api/projects/{SLUG}/files/exports/{done['output']}").json()
        reference = norm(" ".join(text for text, _ in SCRIPT))
        hypothesis = norm(" ".join(w["word"] for w in report["words"]))
        starts = aligned_starts(truth, report["words"])
        evidence["transcription"] = {
            "engine": report["engine"], "wer": round(wer(reference, hypothesis), 4), "reference_words": len(reference),
            "boundaries_checked": len(starts),
            "within_150ms": round(sum(abs(b - a) <= .15 for a, b in starts) / len(starts), 4),
            "max_error_ms": round(1000 * max(abs(b - a) for a, b in starts)), "orientation": report["orientation"]}
        retakes = [row for row in report["suggestions"] if row["kind"] == "retake"]
        evidence["retakes"] = [{"evidence": row["evidence"], "start": row["start"], "end": row["end"]} for row in retakes]

        state = client.get(url).json()
        edit = auto_editor.Edit(source=name, analysis=done["output"], requirement="Tight vertical cut with word captions")
        saved = client.put(url, json={"revision": state["revision"], "edit": edit.model_dump()}).json()
        planned = client.post(url + "/plan", json=saved).json()
        plan = planned["plan"]
        evidence["plan"] = {key: plan[key] for key in ("source_seconds", "output_seconds", "clipped_words")} | {
            "segments": len(plan["keeps"]), "removed_words": len(plan["removed_words"])}
        sent = client.post(url + "/timeline", json=saved)
        assert sent.status_code == 200, sent.text
        preview = client.post(url + "/render", json={"revision": saved["revision"], "output": f"preview-{name}",
                                                     "preview_seconds": 6})
        assert preview.status_code == 201, preview.text
        blocked = client.post(url + "/render", json={"revision": saved["revision"], "output": f"final-{name}"})
        evidence["final_blocked_before_approval"] = blocked.status_code == 400
        wait(client, preview.json())
        approved = client.put(url, json={"revision": saved["revision"],
                                         "edit": saved["edit"] | {"approved_revision": saved["revision"] + 1}}).json()
        started = time.perf_counter()
        final = client.post(url + "/render", json={"revision": approved["revision"], "output": f"final-{name}"})
        assert final.status_code == 201, final.text
        wait(client, final.json())
        evidence["render_seconds"] = round(time.perf_counter() - started, 2)

        exports = studio.ROOT / "projects" / SLUG / "exports"
        out = exports / f"final-{name}"
        info = execution.probe(out)
        streams = {s["codec_type"]: s for s in info["streams"]}
        decode = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(out), "-f", "null", "-"],
                                capture_output=True, text=True)
        evidence["output"] = {"width": streams["video"]["width"], "height": streams["video"]["height"],
                              "video_codec": streams["video"]["codec_name"], "audio_codec": streams["audio"]["codec_name"],
                              "duration": float(info["format"]["duration"]),
                              "video_duration": float(streams["video"]["duration"]),
                              "audio_duration": float(streams["audio"]["duration"]),
                              "decode_errors": decode.stderr.strip()[:500]}

        # Transcribe the final export again: every kept word must still be heard, captions must match speech.
        with tempfile.TemporaryDirectory() as folder:
            wav = Path(folder) / "final.wav"
            execution.ff(["-i", str(out), "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)])
            again = auto_editor.transcribe(wav)
        heard = auto_editor.refine(auto_editor.flatten(again), auto_editor.video_tools.detect_silence(out, -35, .1)["intervals"])
        kept_reference = norm(" ".join(text for i, (text, _) in enumerate(SCRIPT) if i != ABANDONED))
        caption_words = [w for c in client.get(f"/api/projects/{SLUG}/timeline").json()["captions"] for w in c.get("words", [])]
        pairs = aligned_starts([{"word": w["text"], "start": w["start"]} for w in caption_words], heard)
        evidence["final_check"] = {
            "wer_against_kept_script": round(wer(kept_reference, norm(" ".join(w["word"] for w in heard))), 4),
            "caption_words": len(caption_words), "caption_boundaries_checked": len(pairs),
            "caption_within_150ms": round(sum(abs(b - a) <= .15 for a, b in pairs) / max(1, len(pairs)), 4)}
        evidence["vram_mb"] = {"baseline": vram.base, "peak": vram.peak}
        evidence["targets"] = {
            "wer_le_10pct": evidence["transcription"]["wer"] <= .10,
            "caption_timing_95pct_within_150ms": evidence["transcription"]["within_150ms"] >= .95,
            "no_clipped_words": not plan["clipped_words"] and evidence["final_check"]["wer_against_kept_script"] <= .10,
            "retake_with_evidence": bool(retakes) and all(r["evidence"].get("removed_time") for r in retakes),
            "portrait_1080x1920_h264_aac": (evidence["output"]["width"], evidence["output"]["height"],
                                            evidence["output"]["video_codec"], evidence["output"]["audio_codec"])
            == (1080, 1920, "h264", "aac") and not evidence["output"]["decode_errors"],
            "approval_required": evidence["final_blocked_before_approval"]}
    finally:
        vram.stop.set()
        server.terminate()
        server.wait(timeout=20)
    target = ROOT / ".local-runtime" / "evidence" / "auto-editor-slice1.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps(evidence, indent=2))
    return 0 if all(evidence["targets"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
