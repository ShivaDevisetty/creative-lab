"""V10 plan boundaries, compatibility and production state."""
import tempfile
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

import studio
import studio_api
import studio_orchestrator
import studio_production_media
from fastapi.testclient import TestClient


class ProductionTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (folder / "projects").mkdir()
        shutil.copytree(studio.ROOT / "templates", folder / "templates")
        self.enterContext(patch.object(studio, "ROOT", folder))
        app = studio_api.create_app(folder / "test.sqlite")
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1:8765"))
        self.client.get("/")
        self.client.headers.update({"X-Studio-Request": "1"})
        for name in ("first", "second"):
            self.assertEqual(self.client.post("/api/projects", json={"slug": name, "title": name}).status_code, 201)
        self.route = "/api/projects/first/production-v10"

    def test_revision_and_actual_svg_result(self):
        source = "  Create an SVG logo for a library.\n"
        draft = self.client.put(self.route + "/requirement", json={"text": source})
        self.assertEqual(draft.status_code, 200, draft.text)
        result = self.client.post(self.route + "/analyze", json={"revision": 1})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["purpose"], "logo")
        self.assertIsNone(result.json()["duration"])
        self.assertEqual(result.json()["count"], 1)
        self.assertEqual(result.json()["stages"][0]["selected"], "studio-svg")
        denied = self.client.post(self.route + "/analyze", json={"revision": 1, "engines": {"design": "shell"}})
        self.assertEqual(denied.status_code, 400)
        self.assertEqual(self.client.get(self.route).json()["draft"]["text"], source)
        self.assertEqual(self.client.get("/api/projects/second/production-v10").json()["results"], [])

        self.client.put(self.route + "/requirement", json={"text": "Rewrite the original text."})
        latest = self.client.get(self.route).json()
        self.assertIsNone(latest["plan"])
        self.assertEqual(latest["history"][0]["draft"]["text"], source)
        stale = self.client.post(self.route + "/previews", json={"revision": 1})
        self.assertEqual(stale.status_code, 400)
        self.assertEqual(self.client.put(self.route + "/requirement", json={"text": "test", "footage": ["../private"]}).status_code, 422)

        requirement = studio_orchestrator.Requirement(text=source, title="City Library")
        plan = studio_orchestrator.plan(requirement, 1)
        snapshot = studio_production_media.make_variation("first", requirement, plan, 1, {}, {})
        out = studio.existing("first") / "exports" / "result.svg"
        studio_production_media.render_variation("first", snapshot, out, lambda *_: None)
        self.assertIn("City Library", out.read_text())
        studio.validate_svg(out)

    def test_ready_tools_and_distinct_intents(self):
        Requirement = studio_orchestrator.Requirement
        with patch("studio_orchestrator.shutil.which", return_value=None):
            video = studio_orchestrator.plan(Requirement(text="Make four reels with a 2 second cut"), 1)
            self.assertEqual(video["purpose"], "video")
            self.assertEqual(video["duration"], 2)
            self.assertEqual(video["count"], 4)
            self.assertTrue(video["blockers"])
            self.assertIsNone(video["stages"][-1]["selected"])
            cartoon = studio_orchestrator.plan(Requirement(text="Make a cartoon"), 1)
            ad = studio_orchestrator.plan(Requirement(text="Make a product advertisement"), 1)
            self.assertEqual(cartoon["stages"][0]["id"], "intro")
            self.assertEqual(cartoon["stages"][0]["options"][0]["id"], "studio-cartoon")
            self.assertEqual(ad["stages"][0]["options"][0]["id"], "studio-motion")
            self.assertEqual(studio_orchestrator.plan(Requirement(text="Design something ambiguous"), 1)["purpose"], "custom")
        with self.assertRaises(ValueError):
            Requirement(text="Test", reference_urls=["file:///private"])

    def test_locking_and_published_snapshot(self):
        store = self.client.app.state.queue
        store.close()
        expected = {"text": "Create a wordmark.", "title": "Map Room"}
        self.client.put(self.route + "/requirement", json=expected)
        self.client.post(self.route + "/analyze", json={"revision": 1})
        response = self.client.post(self.route + "/previews", json={"revision": 1})
        self.assertEqual(response.status_code, 201, response.text)
        result = response.json()[0]
        job_id = result["id"]
        spec = store.get(job_id)["spec"]
        self.assertEqual(spec["params"]["snapshot"]["graphic"]["layers"][1]["text"], "Map Room")
        self.assertEqual(self.client.post(self.route + "/final", json={"variant": job_id}).status_code, 400)
        self.assertEqual(self.client.get("/api/projects/second/production-v10/variant/" + job_id).status_code, 404)
        self.client.put(self.route + "/requirement", json={"text": "Make a poster instead."})
        self.assertTrue(self.client.get(self.route).json()["results"][0]["stale"])
        self.assertEqual(store.get(job_id)["spec"], spec)

    def test_precise_caption_replacement(self):
        snapshot = {"timeline": {"clips": [{"duration": 10}], "captions": [{"start": 0, "end": 8, "text": "Previous"}]}}
        studio_production_media.replace_caption(snapshot, 2, 4, "Revised")
        self.assertEqual(snapshot["timeline"]["captions"], [{"start": 0, "end": 2, "text": "Previous"},
                                                            {"start": 2, "end": 4, "text": "Revised"},
                                                            {"start": 4, "end": 8, "text": "Previous"}])
        with self.assertRaisesRegex(ValueError, "inside the composition"):
            studio_production_media.replace_caption(snapshot, 2, 15, "Bad")
