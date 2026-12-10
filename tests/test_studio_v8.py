"""V8 HTTP boundary and project interoperability checks."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from fastapi.testclient import TestClient
    import studio_api
except ModuleNotFoundError as error:
    if error.name not in {"fastapi", "httpx"}:
        raise
    TestClient = None

import studio


@unittest.skipUnless(TestClient, "install requirements-v8.txt for API tests")
class StudioAPITests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(temp).resolve()
        shutil.copytree(studio.ROOT / "templates", root / "templates")
        self.enterContext(patch.object(studio, "ROOT", root))
        self.client = self.enterContext(TestClient(studio_api.create_app(root / "db.sqlite"), base_url="http://127.0.0.1:8765"))

    def authorize(self):
        self.client.get("/")
        self.client.headers["X-Studio-Request"] = "1"

    def create(self):
        self.authorize()
        response = self.client.post("/api/projects", json={"slug": "demo", "title": "Demo"})
        self.assertEqual(response.status_code, 201, response.text)

    def test_origin_and_csrf_gate(self):
        self.assertEqual(self.client.get("/api/projects").status_code, 403)
        self.assertEqual(self.client.get("/", headers={"Host": "untrusted.example"}).status_code, 403)
        self.client.get("/")
        payload = {"slug": "demo", "title": "Demo"}
        self.assertEqual(self.client.post("/api/projects", json=payload).status_code, 403)
        self.authorize()
        response = self.client.post("/api/projects", json=payload, headers={"Origin": "https://untrusted.example"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get("/api/catalog").status_code, 200)
        self.assertEqual(self.client.get("/api/catalog", headers={"Sec-Fetch-Site": "same-site"}).status_code, 403)
        self.assertIn("frame-ancestors 'none'", self.client.get("/").headers["Content-Security-Policy"])
        response = self.client.get("/api/operations")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["logo"]["available"])

    def test_projects_preferences_and_legacy_records(self):
        self.create()
        studio.new("legacy")
        self.assertEqual({item["slug"] for item in self.client.get("/api/projects").json()}, {"demo", "legacy"})
        name = "/api/projects/demo/brief"
        self.assertEqual(self.client.put(name, json={"text": "New brief"}).status_code, 200)
        self.assertEqual((studio.existing("demo") / "brief.md").read_text(), "New brief")
        self.assertEqual(self.client.get(name).json(), {"text": "New brief"})
        settings = {"theme": "dark", "collapsed": True, "project": "demo"}
        self.assertEqual(self.client.put("/api/preferences", json=settings).status_code, 200)
        self.assertEqual(self.client.get("/api/preferences").json(), settings)
        redesign = {"palette": "ocean", "density": "compact", "custom_accent": "#3390EC",
                    "favorite_tools": ["video-editor"], "render_notifications": False}
        self.assertEqual(self.client.put("/api/preferences", json=redesign).status_code, 200)
        self.assertEqual(self.client.get("/api/preferences").json(), {**settings, **redesign})
        for invalid in ({"custom_accent": "url(file:///test)"}, {"palette": "unlisted"}, {"inspector_width": 500}):
            self.assertEqual(self.client.put("/api/preferences", json=invalid).status_code, 422)
        self.assertEqual(self.client.put("/api/preferences", json={"theme": "system"}).status_code, 200)
        self.assertEqual(self.client.get("/api/preferences").json(), {**settings, **redesign, "theme": "system"})
        folder = studio.existing("demo") / "production"
        folder.mkdir()
        (folder / "model-tts.json").write_text(json.dumps({"id": "tts"}))
        self.assertEqual(self.client.get("/api/projects/demo/records").json()[0]["record"], {"id": "tts"})

    def test_interrupted_publication_recovery(self):
        self.create()
        queue = self.client.app.state.queue
        queue.close()
        output_dir = studio.existing("demo") / "exports"
        for job_id, output in (("linked", "preserved.svg"), ("staged", "interrupted.svg")):
            with queue.db() as db:
                db.execute("INSERT INTO jobs(id,project,spec,output,status,created) VALUES(?,?,?,?,?,?)",
                           (job_id, "demo", "{}", output, "running", 0))
            stage = queue.stage(queue.get(job_id))
            stage.write_text("synthetic test output", encoding="utf-8")
            if job_id == "linked":
                os.link(stage, output_dir / output)
        recovered = studio_api.render.Queue(queue.database)
        recovered.start()
        try:
            self.assertEqual(recovered.get("linked")["status"], "done")
            self.assertEqual(recovered.get("staged")["status"], "failed")
            self.assertEqual((output_dir / "preserved.svg").read_text(), "synthetic test output")
            self.assertEqual(sorted(path.name for path in output_dir.iterdir()), ["preserved.svg"])
        finally:
            recovered.close()

    def test_file_and_timeline_validation(self):
        self.create()
        base = "/api/projects/demo"
        for name in ("../../outside.png", "playlist.png", "script.svg", "NUL.png", "name."):
            response = self.client.post(base + "/assets", files={"file": (name, b"file /etc/passwd")})
            self.assertEqual(response.status_code, 400, response.text)
        path = studio.existing("demo") / "source/clip.png"
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"test signature")
        self.assertEqual(self.client.put(base + "/timeline", json={"width": 161}).status_code, 422)
        response = self.client.put(base + "/timeline", json={"clips": [{"file": "../clip.png", "duration": 1}]})
        self.assertEqual(response.status_code, 400)
        response = self.client.put(base + "/timeline", json={"clips": [{"file": "clip.png", "duration": 1}]})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.client.delete(base + "/assets/clip.png").status_code, 400)
        response = self.client.get(base + "/files/source/clip.png", headers={"Range": "bytes=0-3"})
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response.content, b"\x89PNG")
