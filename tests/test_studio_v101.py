"""V10.1 film approvals, analytics boundaries and Windows save recovery."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import execution
import production
import studio
import studio_api
import studio_film
import studio_finishing
import studio_jobs


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "projects").mkdir()
        shutil.copytree(studio.ROOT / "templates", root / "templates")
        self.enterContext(patch.object(studio, "ROOT", root))
        app = studio_api.create_app(root / "test.sqlite")
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1:8765"))
        self.client.get("/")
        self.client.headers.update({"X-Studio-Request": "1"})
        for slug in ("animation", "unrelated"):
            self.assertEqual(self.client.post("/api/projects", json={"slug": slug, "title": slug}).status_code, 201)
        self.path = "/api/projects/animation"

    def test_prompt_gates_revisions_and_continuity(self):
        url = self.path + "/film-v101"
        result = self.client.post(url + "/draft", json={"idea": "A lantern delivery", "seconds": 12.2, "count": 12})
        self.assertEqual(result.status_code, 200, result.text)
        film = result.json()["film"]
        self.assertEqual(sum(row["frames"] for row in film["shots"]), 293)
        film["shots"][0]["props_after"] = [{"item": "lantern", "owner": "courier", "position": "right hand"}]
        saved = self.client.put(url, json={"revision": 0, "film": film})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(self.client.put(url, json={"revision": 0, "film": film}).status_code, 400)
        review = self.client.get(url + "/prompts").json()
        self.assertTrue(any("different prop state" in problem for problem in review["problems"]))
        self.assertIsNone(review["master"])
        self.assertEqual(self.client.get("/api/jobs").json(), [])
        stored = self.client.get("/api/projects/unrelated/film-v101").json()
        self.assertEqual(stored["revision"], 0)
        self.assertEqual(self.client.get(url, headers={"Origin": "https://example.com"}).status_code, 403)
        film["shots"][0]["footage"] = "../outside.mp4"
        self.assertEqual(self.client.put(url, json={"revision": 1, "film": film}).status_code, 422)
        film["shots"][0]["footage"] = ""
        film["title"] = "Second draft"
        self.assertEqual(self.client.put(url, json={"revision": 1, "film": film}).status_code, 200)
        self.assertEqual(self.client.get(url + "/revisions/1").json(), saved.json())
        with patch("studio_finishing.tools"):
            result = self.client.post(url + "/render", json={"revision": 2, "approved": False})
        self.assertEqual(result.status_code, 400, result.text)
        self.assertIn("Approve", result.text)

    def test_audit_filters_timed_evidence_and_archives(self):
        url = self.path + "/story-audit-v101"
        rows = [{"id": f"clip-{i}", "platform": "Video", "channel": "Craft", "topic": "Ceramics",
                 "format": "Tutorial", "published": "2024-04-01", "days_observed": 14, "seconds": 40,
                 "views": i*100, "likes": i*i, "segments": [{"start": 1.2, "end": 3.1, "text": f"Opening {i}?"}]}
                for i in range(1, 7)]
        rows[-1]["channel"] = "Different"
        args = {"encoding": "json", "dataset": json.dumps(rows), "provenance": "synthetic", "source_label": "Fixture"}
        self.assertEqual(self.client.post(url, json=args).status_code, 400)
        args.update(channel=" craft ", metric="likes_per_view", cohort_size=2)
        saved = self.client.post(url, json=args)
        self.assertEqual(saved.status_code, 201, saved.text)
        report = saved.json()["report"]
        self.assertEqual((report["excluded_by_filter"], report["middle"]), (1, 1))
        self.assertEqual(report["higher"]["opening_evidence"][0], {"video": "clip-5", "text": "Opening 5?", "at": 1.2})
        self.assertAlmostEqual(report["higher"]["videos"][0]["value"], .05)
        edited = self.client.post(url + "/edits", json={"revision": 1, "video_id": "clip-1", "text": "A narrower opening."})
        self.assertEqual(edited.status_code, 201, edited.text)
        self.assertEqual(edited.json()["edits"][0]["original"], "Opening 1?")
        duplicate = args | {"dataset": json.dumps(rows + [rows[0]])}
        self.assertEqual(self.client.post(url, json=duplicate).status_code, 400)
        bad_segments = args | {"dataset": json.dumps([rows[0] | {"segments": [{"start": 3, "end": 2, "text": "Invalid"}]}, *rows[1:]])}
        self.assertEqual(self.client.post(url, json=bad_segments).status_code, 400)
        self.assertEqual(self.client.post(url, json=args).status_code, 201)
        self.assertEqual(self.client.get(url + "/revisions/1").json(), edited.json())
        self.assertEqual(self.client.post(url + "/edits", json={"revision": 1, "video_id": "clip-1", "text": "Stale"}).status_code, 400)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and ffprobe required")
    def test_twelve_plate_presets_and_sixty_second_assembly(self):
        project = studio.existing("animation")
        source = project / "source"
        exports = project / "exports"
        execution.ff(["-f", "lavfi", "-i", "testsrc2=size=160x90:rate=24",
                      "-t", "6", "-c:v", "libx264", "-threads", "2", source / "motion.mp4"])
        execution.ff(["-i", source / "motion.mp4", "-frames:v", "1", "-threads", "1", "-update", "1", source / "plate.png"])
        for camera in studio_film.CAMERAS:
            with self.subTest(camera=camera):
                out = exports / (camera + ".mp4")
                params = studio_finishing.CameraRequest(source="plate.png", camera=camera, seconds=1).model_dump()
                studio_finishing.camera_test("animation", params, out, lambda *_: None)
                visual = execution.probe(out)["streams"][0]
                self.assertEqual((visual["width"], visual["height"], int(visual["nb_frames"])), (960, 540, 24))
        prop = {"item": "lantern", "owner": "first courier", "position": "right hand"}
        shots = []
        for index, camera in enumerate(studio_film.CAMERAS):
            after = prop | {"owner": "second courier", "position": "left hand"} if index == 5 else prop
            shots.append({"camera": camera, "frames": 120, "footage": "motion.mp4", "offset": index / 24,
                          "action": "Carry the light" if after == prop else "Pass the lantern",
                          "consequence": "The next courier continues", "props_before": [prop], "props_after": [after]})
            prop = after
        url = self.path + "/film-v101"
        film = {"title": "Lantern relay timing fixture", "seconds": 60, "media_rights": True, "audio_mode": "silent", "shots": shots}
        saved = self.client.put(url, json={"revision": 0, "film": film})
        self.assertEqual(saved.status_code, 200, saved.text)
        check = self.client.get(url + "/prompts").json()
        self.assertEqual((check["frames"], check["problems"]), (1440, []))
        self.client.app.state.queue.close()
        response = self.client.post(url + "/render", json={"revision": 1, "approved": True})
        self.assertEqual(response.status_code, 201, response.text)
        item = response.json()
        studio_jobs.run_render("animation", item["spec"], item["output"])
        final = execution.probe(exports / item["output"])
        visual = final["streams"][0]
        self.assertEqual((visual["width"], visual["height"], int(visual["nb_frames"])), (1920, 1080, 1440))
        self.assertAlmostEqual(float(final["format"]["duration"]), 60, places=2)


class SaveTests(unittest.TestCase):
    def test_short_windows_contention_retries_atomic_replace(self):
        error = PermissionError("temporary sharing violation")
        error.winerror = 32
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "timeline.json"
            production.save(path, {"original": True})
            replace = production.os.replace
            def replace_after_first_attempt(source, dest):
                if mocked.call_count == 1:
                    raise error
                return replace(source, dest)
            with patch.object(production.os, "replace", side_effect=replace_after_first_attempt) as mocked:
                production.save(path, {"saved": True})
            self.assertEqual(production.read(path, None), {"saved": True})
            self.assertEqual(list(Path(folder).glob("*.tmp")), [])

    def test_camera_ids_and_continuous_duration(self):
        self.assertEqual(len(studio_film.CAMERAS), 12)
        film, evidence = studio_film.draft(studio_film.DraftArgs(idea="One action", take="continuous", seconds=9, count=8), "")
        self.assertIsNone(evidence)
        self.assertEqual([shot.frames for shot in film.shots], [216])
