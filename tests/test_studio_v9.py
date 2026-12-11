"""V9 document, provider and media boundary regression tests."""
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
import zipfile

import execution
import studio
import v9_media

try:
    import local_providers
    import studio_documents
    import studio_doctor
    from fastapi.testclient import TestClient
    import studio_api
except ModuleNotFoundError as exc:
    if exc.name not in {"fastapi", "pydantic", "httpx"}:
        raise
    studio_api = None


def style_zip(members):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, text in members:
            archive.writestr(name, text)
    return data.getvalue()


@unittest.skipUnless(studio_api, "Install required V8/V9 Python dependencies")
class V9DocsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        shutil.copytree(studio.ROOT / "templates", self.root / "templates")
        self.enterContext(patch.object(studio, "ROOT", self.root))
        app = studio_api.create_app(self.root / "isolated.sqlite")
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1:8765"))
        self.client.get("/")
        self.client.headers["X-Studio-Request"] = "1"
        for slug in ("project-a", "project-b"):
            response = self.client.post("/api/projects", json={"slug": slug, "title": slug})
            self.assertEqual(response.status_code, 201)

    def test_project_documents_and_styles(self):
        a = "/api/projects/project-a"
        b = "/api/projects/project-b"
        graphic = {"layers": [{"kind": "text", "text": "<script>test</script>"}]}
        response = self.client.put(a + "/documents/graphic", json=graphic)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(b + "/documents/graphic").json()["layers"], [])
        svg = self.client.post(a + "/visual-preview/graphic", json=graphic)
        self.assertIn("&lt;script&gt;", svg.text)
        self.assertNotIn("<script>", svg.text)
        self.assertEqual(self.client.put(a + "/documents/chart", json={"color": "url(test)"}).status_code, 400)
        self.assertEqual(self.client.get(a + "/documents/unknown").status_code, 400)
        node = {"id": "step", "operation": "waveform", "depends_on": ["step"], "config": {"file": "tone.wav"}}
        self.assertEqual(self.client.put(a + "/documents/workflow", json={"nodes": [node]}).status_code, 400)
        meta = {"name": "practice", "title": "Practice", "version": "1", "license": "CC0", "provenance": "synthetic"}
        safe = style_zip([("manifest.json", json.dumps(meta)), ("STYLE.md", "Review drafts before using.")])
        unsafe = style_zip([("../manifest.json", json.dumps(meta))])
        self.assertEqual(self.client.post(a + "/editing-styles", files={"file": ("style.zip", unsafe)}).status_code, 400)
        response = self.client.post(a + "/editing-styles", files={"file": ("style.zip", safe)})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertFalse(response.json()["enabled"])
        self.assertEqual(self.client.put(b + "/editing-styles/practice", json={"enabled": True}).status_code, 404)
        self.assertTrue(self.client.put(a + "/editing-styles/practice", json={"enabled": True}).json()["enabled"])
        self.client.put(a + "/style", json={"text": "Original"})
        self.client.put(a + "/style", json={"text": "Revised"})
        self.assertEqual(self.client.get(a + "/style-revisions").json()[0]["text"], "Original")

    def test_svg_validation_rejects_dtd_and_checks_document(self):
        path = self.root / "image.svg"
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
        studio.validate_svg(path)
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg"><g></svg>', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid SVG"):
            studio.validate_svg(path)
        path.write_text('<!DOCTYPE svg [<!ENTITY x "test">]><svg xmlns="http://www.w3.org/2000/svg">&x;</svg>',
                        encoding="utf-16")
        with self.assertRaisesRegex(ValueError, "document types"):
            studio.validate_svg(path)

    def test_doctor_handles_missing_tools(self):
        with patch.object(studio_doctor.shutil, "which", return_value=None):
            result = studio_doctor.doctor()
        self.assertFalse(result["ready"])
        self.assertFalse(result["required"]["ffmpeg"])
        self.assertIsNone(result["gpu"])

    def test_range_and_caption_validation_preserves_document(self):
        path = "/api/projects/project-a"
        ghost = self.client.put(path + "/timeline", json={"clips": [{"file": "missing.mp4", "duration": 1}]})
        self.assertEqual(ghost.status_code, 400)
        self.assertEqual(self.client.get(path + "/timeline").json()["clips"], [])
        (studio.existing("project-a") / "exports" / "edited.vtt").write_text(
            "WEBVTT\n\n00:00:00.100 --> 00:00:00.500\nDraft\n", encoding="utf-8")
        response = self.client.get(path + "/captions/edited.vtt")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["captions"][0], {"start": .1, "end": .5, "text": "Draft"})


@unittest.skipUnless(studio_api, "Install required V8/V9 Python dependencies")
class ProviderBoundaryTests(unittest.TestCase):
    def test_nonlocal_provider_and_cloud_metadata_are_rejected(self):
        for value in ("https://127.0.0.1:11434", "http://localhost:11434", "http://192.0.2.3:11434",
                      "http://user@127.0.0.1:11434", "http://127.0.0.1:11434/unexpected"):
            with self.assertRaises(ValueError):
                local_providers.endpoint("ollama", value)
        models = local_providers.installed_models("ollama", {"models": [
            {"name": "example:cloud", "size": 100},
            {"name": "remote", "size": 100, "remote_host": "external"},
            {"name": "local:test", "size": 200},
        ]})
        self.assertEqual([item["name"] for item in models], ["local:test"])

    def test_loopback_provider_contract(self):
        calls = []

        class Fixture(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def respond(self, value):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(value).encode())

            def do_GET(self):
                calls.append(self.path)
                if self.path == "/studio/api/local/models/dreamshaper-8":
                    self.respond({"ready": True, "installed": True, "license": "Fixture", "total_bytes": 256})
                elif self.path == "/api/status":
                    self.respond({"cloud": {"disabled": True}})
                elif self.path == "/api/ps":
                    self.respond({"models": []})
                elif self.path == "/files/fixture.png":
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(bytes.fromhex("89504e470d0a1a0a"))
                else:
                    self.respond({"models": [{"name": "fixture:local", "size": 200}]})

            def do_POST(self):
                calls.append(self.path)
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/api/show":
                    self.respond({"capabilities": ["completion"]})
                elif self.path == "/studio/api/generate/image":
                    calls.append(body["model"])
                    self.respond({"data": [{"url": "http://203.0.113.5/image.png" if body["prompt"] == "unsafe" else "/files/fixture.png"}]})
                else:
                    self.respond({"done": True, "done_reason": "stop", "message": {"content": "Fixture reply for " + body["model"]}})

        with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}"
                import ollama_inference
                with tempfile.TemporaryDirectory() as tmp, patch.object(studio, "ROOT", Path(tmp).resolve()), \
                        patch.dict(os.environ, {"STUDIO_OLLAMA_URL": url, "STUDIO_LOCAL_INFERENCE": "1"}), \
                        patch.object(ollama_inference, "gpu_memory", return_value=None):
                    result = local_providers.generate("ollama", "fixture:local", "Fixture prompt",
                                                      config=ollama_inference.Settings(cpu_fallback=True))
                    self.assertEqual(result["text"], "Fixture reply for fixture:local")
                    self.assertEqual(calls, ["/api/status", "/api/tags", "/api/show", "/api/ps", "/api/chat",
                                             "/api/ps", "/api/generate", "/api/ps"])
                    self.assertEqual(ollama_inference.history()[0]["metrics"]["done_reason"], "stop")
                with patch.dict(os.environ, {"STUDIO_OPEN_HIGGSFIELD_URL": url, "STUDIO_LOCAL_INFERENCE": "1",
                                             "STUDIO_OPEN_HIGGSFIELD_IMAGE_MODEL": "dreamshaper-8"}):
                    status = local_providers.status("open-higgsfield")
                    self.assertTrue(status["inference"])
                    self.assertTrue(status["models"][0]["ready"])
                    self.assertEqual(local_providers.generate_image("fixture", "1:1"), bytes.fromhex("89504e470d0a1a0a"))
                    self.assertEqual(calls[-2:], ["local/dreamshaper-8", "/files/fixture.png"])
                    with self.assertRaisesRegex(ValueError, "allowed local PNG path"):
                        local_providers.generate_image("unsafe", "1:1")
            finally:
                server.shutdown()
                thread.join()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg not on PATH")
class MediaTests(unittest.TestCase):
    def test_waveform_seeded_cues_and_range_render(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            shutil.copytree(studio.ROOT / "templates", root / "templates")
            with patch.object(studio, "ROOT", root):
                project = studio.new("fixture")
                clip = project / "source" / "clip.mp4"
                execution.ff(["-f", "lavfi", "-i", "color=c=purple:s=160x240:r=24", "-t", "1", "-c:v", "libx264", "-threads", "2", clip])
                tone = project / "source" / "cue.wav"
                cues = [{"kind": "pop", "at": .1, "duration": .5, "gain": .8, "pan": -.2}]
                v9_media.sound(cues, 1, 17, tone)
                duplicate = project / "source" / "duplicate.wav"
                v9_media.sound(cues, 1, 17, duplicate)
                self.assertEqual(tone.read_bytes(), duplicate.read_bytes())
                waveform = v9_media.waveform(tone)
                self.assertEqual(len(waveform["peaks"]), 240)
                self.assertGreater(waveform["peak"], .1)
                self.assertEqual(len(v9_media.analyze(clip)["shots"]), 1)
                timeline = {"width": 160, "height": 240, "fps": 24, "clips": [{"file": "clip.mp4", "duration": 1}],
                            "audio": [{"file": "cue.wav"}], "captions": [{"text": "Synthetic", "start": .1, "end": .75}]}
                execution.timeline("fixture", timeline, "full.mp4")
                execution.timeline("fixture", timeline, "range.mp4", frame_range=(6, 18))
                preview = project / "exports" / "range.mp4"
                data = execution.probe(preview)
                self.assertAlmostEqual(float(data["format"]["duration"]), .5, delta=.1)
                self.assertEqual({stream["codec_type"] for stream in data["streams"]}, {"video", "audio"})
                full = project / "exports" / "full.mp4"
                def thumbnail(path, seek):
                    return v9_media.capture(path, ["-frames:v", "1", "-vf", "scale=32:48", "-pix_fmt", "rgb24", "-f", "rawvideo"],
                                            start=seek, duration=.1)
                a, b = thumbnail(full, .5), thumbnail(preview, .25)
                self.assertEqual(len(a), 32 * 48 * 3)
                self.assertEqual(len(b), len(a))
                self.assertLess(sum(abs(x-y) for x, y in zip(a, b)) / len(a), 4)
