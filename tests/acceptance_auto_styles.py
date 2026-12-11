"""Local acceptance run for personal editing styles (Windows, Faster Whisper, Gemma via loopback Ollama).

Measures two synthetic reference videos in one project, with model observations, and creates a style.
It then applies the style in a second project to a synthetic talking-head clip and renders approved
exports with and without the style. It measures how the style changed them, saves approved feedback
to the style, reuses it in a third project and rolls it back. Evidence goes to .local-runtime/evidence/.

    .venv\\Scripts\\python.exe tests\\acceptance_auto_styles.py
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import acceptance_auto_editor as base  # noqa: E402
import auto_editor  # noqa: E402
import auto_styles  # noqa: E402
import execution  # noqa: E402
import studio  # noqa: E402

STAMP = time.strftime("%H%M%S")
REFS, REUSE, THIRD = (f"style-acceptance-{name}-{STAMP}" for name in ("refs", "reuse", "third"))
REF_SCRIPT = [("This is how I like my videos to feel.", 250), ("Quick cuts, bright colour, and captions on top.", 250),
              ("No dead air between ideas.", 250), ("Every sentence lands, then we move on.", 250)]


def speech(folder, script, name):
    spec = folder / (name + ".json")
    spec.write_text(json.dumps([{"text": t, "pause_ms": p} for t, p in script]), encoding="utf-8")
    wav = folder / (name + ".wav")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "tests" / "fixtures" / "speech_fixture.ps1"),
                    "-Spec", str(spec), "-Wav", str(wav), "-Words", str(folder / (name + "-words.json"))],
                   check=True, capture_output=True, timeout=120)
    return wav


def reference(folder, name, brightness):
    """Vertical, bright, saturated, a hard cut every 1.5 s, a burned-in caption near the top, pauses capped at 0.15 s."""
    wav = speech(folder, REF_SCRIPT, name)
    out = folder / (name + ".mp4")
    execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                   f"testsrc2=size=1080x1920:rate=30,eq=brightness={brightness}:saturation=1.5,"
                   "drawbox=x=0:y=ih/2:w=iw:h=ih/2:color=black:t=fill:enable='mod(floor(t/1.5),2)',"
                   "drawtext=text='QUICK CUTS ON TOP':fontsize=84:fontcolor=white:borderw=6:x=(w-tw)/2:y=260",
                   "-i", str(wav), "-af", "silenceremove=stop_periods=-1:stop_duration=0.15:stop_threshold=-40dB:stop_silence=0.15",
                   "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)])
    return out


def upload(client, slug, path, name=None):
    with path.open("rb") as handle:
        result = client.post(f"/api/projects/{slug}/assets", files={"file": (name or path.name, handle, "video/mp4")})
    assert result.status_code == 201, result.text


def render(client, slug, revision, edit, output):
    url = f"/api/projects/{slug}/auto-editor"
    approved = client.put(url, json={"revision": revision, "edit": edit | {"approved_revision": revision + 1}}).json()
    started = time.perf_counter()
    job = client.post(url + "/render", json={"revision": approved["revision"], "output": output})
    assert job.status_code == 201, job.text
    base.wait(client, job.json())
    path = studio.ROOT / "projects" / slug / "exports" / output
    info = execution.probe(path)
    streams = {s["codec_type"]: s for s in info["streams"]}
    duration = float(info["format"]["duration"])
    return approved, {"seconds": round(time.perf_counter() - started, 2), "duration": round(duration, 3),
                      "size": [streams["video"]["width"], streams["video"]["height"]], "codecs": [streams["video"]["codec_name"],
                      streams["audio"]["codec_name"]], "color": auto_styles.color_stats(path, duration)}


def main():
    evidence = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "fixture": "synthetic System.Speech voices, test cards and drawn caption"}
    runtime = ROOT / ".local-runtime" / "acceptance"
    runtime.mkdir(parents=True, exist_ok=True)
    server = subprocess.Popen([sys.executable, "-c", "import sys,uvicorn,studio_api;"
                               f"uvicorn.run(studio_api.create_app(sys.argv[1]),host='127.0.0.1',port={base.PORT},log_level='warning')",
                               str(runtime / "studio.sqlite3")], cwd=ROOT, env=os.environ | {"STUDIO_LOCAL_INFERENCE": "1"})
    try:
        client = httpx.Client(base_url=base.BASE, timeout=300)
        for _ in range(60):
            try:
                if client.get("/").status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(.5)
        client.headers["X-Studio-Request"] = "1"
        for slug in (REFS, REUSE, THIRD):
            assert client.post("/api/projects", json={"slug": slug, "title": slug}).status_code == 201
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            for name, brightness in (("ref-a", .18), ("ref-b", .22)):
                upload(client, REFS, reference(folder, name, brightness))
            clip, _ = base.make_fixture(folder)
            dull = folder / "talk.mp4"
            execution.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(clip), "-vf", "eq=brightness=-.15:saturation=.55",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "copy", str(dull)])
            upload(client, REUSE, dull)
            upload(client, THIRD, dull)

        # 1. Measure references with local model observations, then create the style.
        started = time.perf_counter()
        job = client.post(f"/api/projects/{REFS}/auto-styles/measure", json={"references": ["ref-a.mp4", "ref-b.mp4"],
                                                                         "rights": "own", "vision": True})
        assert job.status_code == 201, job.text
        done = base.wait(client, job.json())
        measured = client.get(f"/api/projects/{REFS}/files/exports/{done['output']}").json()
        evidence["measurement"] = {"seconds": round(time.perf_counter() - started, 2), "references": measured["references"],
                                   "observations": measured["observations"], "warnings": measured["warnings"]}
        created = client.post("/api/auto-styles", json={"name": f"Acceptance bright fast {STAMP}", "project": REFS,
                                                       "measurement": done["output"], "notes": "Synthetic acceptance style"})
        assert created.status_code == 201, created.text
        style = created.json()
        evidence["style"] = {"slug": style["slug"], "revision": style["revision"], "params": style["params"], "guide": style["guide"]}

        # 2. Second project: analyze, render without and with the style.
        url = f"/api/projects/{REUSE}/auto-editor"
        job = client.post(url + "/analyze", json={"source": "talk.mp4"})
        assert job.status_code == 201, job.text
        analysis = base.wait(client, job.json())["output"]
        plain = auto_editor.Edit(source="talk.mp4", analysis=analysis).model_dump()
        saved = client.put(url, json={"revision": 0, "edit": plain}).json()
        default_plan = client.post(url + "/plan", json=saved).json()["plan"]
        approved, default = render(client, REUSE, saved["revision"], saved["edit"], "default.mp4")
        styled = client.post(url + "/style", json={"revision": approved["revision"], "style": style["slug"]}).json()
        styled_plan = client.post(url + "/plan", json=styled).json()["plan"]
        approved, styled_out = render(client, REUSE, styled["revision"], styled["edit"], "styled.mp4")
        target = style["params"]["target"]
        source = auto_styles.color_stats(studio.ROOT / "projects" / REUSE / "source" / "talk.mp4", 10)
        closer = {key: round(1 - abs(styled_out["color"][key] - target[key]) / max(abs(default["color"][key] - target[key]), 1e-6), 3)
                  for key in ("luma", "saturation")}
        evidence["reuse"] = {"source_color": source, "grade": styled["edit"]["grade"], "default": default, "styled": styled_out,
                             "default_plan_seconds": default_plan["output_seconds"], "styled_plan_seconds": styled_plan["output_seconds"],
                             "default_settings": {k: plain["settings"][k] for k in ("pause_threshold", "keep_pause")},
                             "styled_settings": {k: styled["edit"]["settings"][k] for k in ("pause_threshold", "keep_pause")},
                             "caption_position": styled["edit"]["settings"]["captions"]["position"],
                             "distance_reduction": closer, "clipped_words": styled_plan["clipped_words"]}

        # 3. Approved feedback: adjust, approve, save into the style; a third project reuses revision 2.
        adjusted = approved["edit"] | {"settings": approved["edit"]["settings"] | {
            "keep_pause": round(approved["edit"]["settings"]["keep_pause"] + .1, 3),
            "captions": approved["edit"]["settings"]["captions"] | {"size": 90}}}
        tweaked = client.put(url, json={"revision": approved["revision"], "edit": adjusted}).json()
        tweaked = client.put(url, json={"revision": tweaked["revision"], "edit": tweaked["edit"] | {"approved_revision": tweaked["revision"] + 1}}).json()
        learned = client.post(url + "/feedback", json={"revision": tweaked["revision"], "style": style["slug"],
                                                       "style_revision": style["revision"], "note": "Slightly more breathing room, larger captions"})
        assert learned.status_code == 200, learned.text
        learned = learned.json()
        third = f"/api/projects/{THIRD}/auto-editor"
        client.put(third, json={"revision": 0, "edit": auto_editor.Edit(source="talk.mp4").model_dump()})
        reused = client.post(third + "/style", json={"revision": 1, "style": style["slug"]}).json()
        rolled = client.post(f"/api/auto-styles/{style['slug']}/rollback", json={"revision": learned["revision"], "to": 1}).json()
        evidence["feedback"] = {"entry": learned["feedback"][-1], "revision": learned["revision"],
                                "third_project_settings": {k: reused["edit"]["settings"][k] for k in ("keep_pause",)} | {
                                    "caption_size": reused["edit"]["settings"]["captions"]["size"]},
                                "rollback_revision": rolled["revision"], "rollback_params_match_rev1": rolled["params"] == style["params"]}
        obs = measured["observations"]
        evidence["targets"] = {
            "references_measured": all(row["shots"] > 1 and row["pauses"] and row["pauses"]["count"] > 0
                                       for row in measured["references"].values()),
            "model_observations_labelled_inferred": bool(obs) and all(row["label"] == "inferred" for row in obs),
            "style_reused_in_second_project": styled["edit"]["style"] == {"slug": style["slug"], "revision": 1},
            # Colour is the measured render change; pause and caption changes are reported, not thresholded.
            "style_measurably_changes_render": min(closer.values()) >= .5,
            "valid_portrait_exports": all(row["size"] == [1080, 1920] and row["codecs"] == ["h264", "aac"] for row in (default, styled_out)),
            "no_clipped_words": not styled_plan["clipped_words"],
            "approved_feedback_saved_and_reused": learned["revision"] == 2 and reused["edit"]["settings"]["captions"]["size"] == 90
            and reused["edit"]["style"]["revision"] == 2,
            "rollback_restores_revision_1": evidence["feedback"]["rollback_params_match_rev1"]}
    finally:
        server.terminate()
        server.wait(timeout=20)
    target = ROOT / ".local-runtime" / "evidence" / "auto-styles-slice2.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps({k: evidence[k] for k in ("targets",)} | {"reuse": evidence.get("reuse"), "observations": evidence["measurement"]["observations"],
                      "warnings": evidence["measurement"]["warnings"]}, indent=2))
    return 0 if all(evidence["targets"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
