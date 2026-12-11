"""Local acceptance for Auto Video Editor slice 4 on synthetic and public-domain fixtures.

Not run in CI: it needs the local Qwen3 model, Chrome with the HyperFrames runtime, the YuNet model file and
the earlier synthetic acceptance projects. It creates one project (slice4-acceptance-<time>), archives it at
the end and writes .local-runtime/evidence/auto-assist-slice4.json. Real talking-head footage is not used.
"""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import auto_broll  # noqa: E402
import auto_editor as ae  # noqa: E402
import auto_vision as av  # noqa: E402
import execution  # noqa: E402
import local_engines  # noqa: E402
import studio_api  # noqa: E402

SOURCE = ROOT / "projects" / "auto-editor-acceptance"
REFS = ROOT / "projects" / "style-acceptance-refs-150551" / "source"
FACE = ROOT / ".local-runtime" / "fixtures" / "faces" / "portrait.jpg"
MODEL = Path(sys.argv[1]) if len(sys.argv) > 1 else local_engines.face_model()


def timed(fn):
    started = time.perf_counter()
    value = fn()
    return value, round(time.perf_counter() - started, 2)


def main():
    evidence = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "fixtures": "synthetic System.Speech talking head (slice 1), "
                "synthetic style references with drawn captions (slice 2), NASA public-domain portrait (face tracking)",
                "real_footage": "not tested"}
    slug = f"slice4-acceptance-{int(time.time())}"
    with tempfile.TemporaryDirectory() as folder, TestClient(studio_api.create_app(Path(folder) / "studio.sqlite3"),
                                                             base_url="http://127.0.0.1:8765") as client:
        client.get("/")
        client.headers.update({"X-Studio-Request": "1"})
        assert client.post("/api/projects", json={"slug": slug, "title": "Slice 4 acceptance"}).status_code == 201
        project = ROOT / "projects" / slug
        talk = next(SOURCE.glob("source/talk-*.mp4"))
        analysis = next(SOURCE.glob("exports/auto-analysis-*.json"))
        shutil.copy(talk, project / "source" / talk.name)
        shutil.copy(analysis, project / "exports" / analysis.name)
        for name, colour in (("captions-phone.png", "0xf2c14e"), ("timeline-cuts.png", "0x2a6f97"), ("beach.png", "0x8fd3e8")):
            execution.ff(["-f", "lavfi", "-i", f"color=c={colour}:size=1280x720", "-frames:v", "1", project / "source" / name])
        url = f"/api/projects/{slug}/auto-editor"
        edit = ae.Edit(source=talk.name, analysis=analysis.name, settings=ae.Settings(width=1080, height=1920))
        stored = client.put(url, json={"revision": 0, "edit": edit.model_dump()}).json()

        # 1. Requirement -> Qwen3 decisions, validated.
        direct = []
        for requirement in ("Fast social-media pace with uppercase captions in the middle of the frame.",
                            "Relaxed, natural pacing. Remove the sentence about captions. Emphasize the three steps.",
                            "Keep the pause after the first sentence, captions at the top, opening heading from the hook."):
            stored = client.put(url, json={"revision": stored["revision"], "edit": stored["edit"] | {"requirement": requirement}}).json()
            response, seconds = timed(lambda: client.post(url + "/direct", json={"revision": stored["revision"]}))
            assert response.status_code == 200, response.text
            out = response.json()
            settings = out["edit"]["settings"]
            direct.append({"requirement": requirement, "seconds": seconds, "model": out["model"], "changes": out["changes"],
                           "rejected": out["rejected"], "summary": out["summary"], "output_seconds": out["output_seconds"],
                           "result": {"pause_threshold": settings["pause_threshold"], "uppercase": settings["captions"]["uppercase"],
                                      "position": settings["captions"]["position"], "heading": out["edit"]["motion"]["heading"],
                                      "emphasis": len(out["edit"]["motion"]["emphasis"]), "cuts": len(out["edit"]["manual_cuts"])}})
        evidence["requirement_decisions"] = direct

        # 2. Timestamp-specific revisions on the saved edit.
        plan = client.post(url + "/plan", json=stored).json()
        timeline = ae.remap([w for w in json.loads(analysis.read_text())["words"] if w["i"] not in set(plan["plan"]["removed_words"])],
                            plan["plan"]["keeps"])
        third = next(w for w in timeline if w["word"].strip().lower().startswith("third"))
        revisions = []
        for at, instruction in ((third["start"] + .3, "Cut this sentence about captions"),
                                (third["start"] + .3, "Emphasize the word captions here"),
                                (1.0, "Move the captions to the top")):
            response, seconds = timed(lambda: client.post(url + "/revise", json={"revision": stored["revision"], "at": at, "instruction": instruction}))
            assert response.status_code == 200, response.text
            out = response.json()
            revisions.append({"at": round(at, 2), "instruction": instruction, "seconds": seconds, "changes": out["changes"],
                              "rejected": out["rejected"], "source_time": out["source_time"], "output_seconds": out["output_seconds"]})
        evidence["timestamp_revisions"] = revisions

        # 3. Semantic B-roll with Qwen3 over described synthetic stills (one first described by the vision model).
        seen, seconds = timed(lambda: auto_broll.describe(slug, "beach.png"))
        evidence["vision_description"] = seen | {"seconds": seconds, "note": "flat synthetic colour card"}
        for name, text in (("captions-phone.png", "A phone screen showing large captions on a video"),
                           ("timeline-cuts.png", "An editing timeline with pauses being cut out"),
                           ("beach.png", "Waves on a sunny beach")):
            client.post(url + "/broll/describe", json={"file": name, "description": text})
        response, seconds = timed(lambda: client.post(url + "/broll/match", json={"revision": stored["revision"], "model": True}))
        assert response.status_code == 200, response.text
        out = response.json()
        evidence["broll"] = {"seconds": seconds, "source": out["source"], "placements": out["placements"], "rejected": out["rejected"],
                             "beach_placed": any(row["file"] == "beach.png" for row in out["placements"])}
        words = client.post(url + "/broll/match", json={"revision": stored["revision"], "model": False}).json()
        evidence["broll_shared_words"] = words["placements"]

        # 4. Authorized screenshots with provenance (public pages; own repository).
        shots = []
        for page, kind in (("https://example.com/", "website"), ("https://github.com/ShivaDevisetty/creative-lab", "github")):
            name = f"screenshot-{kind}-acceptance.png"
            report = project / "exports" / f"{name}.json"
            _, seconds = timed(lambda: auto_broll.capture(slug, {"url": page, "kind": kind, "rights": "own" if kind == "github" else "permission",
                                                                  "platform_terms": True, "note": "Slice 4 acceptance", "name": name,
                                                                  "width": 1280, "height": 800}, report, lambda *a: None))
            record = json.loads(report.read_text())["provenance"]
            shots.append({"seconds": seconds, "file": name, **{k: record[k] for k in ("final_url", "title", "http_status", "sha256",
                                                                                       "requests", "blocked_requests", "rights")}})
        evidence["screenshots"] = shots
        try:
            auto_broll.capture(slug, {"url": "https://127.0.0.1/", "kind": "website", "rights": "own", "platform_terms": True, "note": "",
                                      "name": "blocked.png", "width": 1280, "height": 800}, project / "exports" / "blocked.json", lambda *a: None)
            evidence["private_address"] = "captured (failure)"
        except ValueError as error:
            evidence["private_address"] = "refused: " + str(error)

        # 5. Snapshots before the final render, with B-roll placed.
        library_edit = ae.Edit.model_validate(stored["edit"]) .model_copy(update={"broll": [ae.Broll(**b) for b in out["edit"]["broll"]]})
        stored = client.put(url, json={"revision": stored["revision"], "edit": library_edit.model_dump()}).json()
        missing = client.post(url + "/plan", json=stored).json()["plan"]["motion"]["missing"]
        if missing:
            import auto_motion
            auto_motion.render(slug, {"files": missing}, project / "exports" / "motion.json", lambda *a: None)
        queued = client.post(url + "/snapshots", json={"revision": stored["revision"], "output": "snapshots.json"})
        assert queued.status_code == 201, queued.text
        queued = queued.json()
        _, seconds = timed(lambda: av.snapshots(slug, queued["spec"]["params"], project / "exports" / "snapshots.json", lambda *a: None))
        snaps = json.loads((project / "exports" / "snapshots.json").read_text())
        evidence["snapshots"] = {"seconds": seconds, "frames": len(snaps["frames"]), "reasons": [row["reason"] for row in snaps["frames"]]}

        # 6. Face tracking: YuNet through the runner on a moving public-domain portrait.
        clip = Path(folder) / "pan.mp4"
        execution.ff(["-f", "lavfi", "-i", "color=c=0x303840:s=1080x1920:d=6:r=30", "-i", FACE, "-filter_complex",
                      "[1:v]scale=640:-2[p];[0:v][p]overlay=x='60+t*60':y=500", "-c:v", "libx264", "-pix_fmt", "yuv420p", clip])
        raw, seconds = timed(lambda: execution.run([local_engines.whisper_python(), "-I", av.RUNNER, MODEL, shutil.which("ffmpeg"), clip,
                                                    "--width", "360", "--height", "640"]).stdout)
        samples = json.loads(raw)["samples"]
        first = next(av.centre(av.biggest(s["faces"])) for s in samples if s["faces"])
        errors = [abs(av.centre(av.biggest(s["faces"]))[0] - (first[0] + 60 * s["t"] / 1080)) for s in samples if s["faces"]]
        evidence["face_tracking"] = {"seconds": seconds, "samples": len(samples), "with_face": sum(bool(s["faces"]) for s in samples),
                                     "max_x_error": round(max(errors), 4), "model_approved": local_engines.face_status()["approved"],
                                     "note": "Runner verified directly; the app route needs the model approval sidecar."}

        # 7. Caption position from pixels on the slice-2 references (drawtext at y=260 of 1920).
        evidence["caption_measurement"] = {name: av.caption_position(REFS / name, float(execution.probe(REFS / name)["format"]["duration"]))
                                           for name in ("ref-a.mp4", "ref-b.mp4")}
        evidence["caption_truth"] = {"position": "upper", "top": round(260 / 1920, 3)}
        client.put(f"/api/projects/{slug}", json={"archived": True})
    evidence["project"] = slug
    out = ROOT / ".local-runtime" / "evidence" / "auto-assist-slice4.json"
    out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
