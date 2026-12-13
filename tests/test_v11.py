"""V11 conversational creation: routing, typed tools, provider credentials and permissions, reel planning and ComfyUI graphs."""
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
import zlib
from unittest.mock import patch

from fastapi.testclient import TestClient

import brand_kits
import comfy
import creative_chat
import creative_tools
import execution
import logo_vector
import providers
import reel
import studio
import studio_api


class FakeVault:
    def __init__(self):
        self.items = {}

    def put(self, provider, secret):
        self.items[providers.TARGET + provider] = secret

    def get(self, provider):
        return self.items.get(providers.TARGET + provider)

    def delete(self, provider):
        self.items.pop(providers.TARGET + provider, None)


class RoutingTests(unittest.TestCase):
    def test_classify(self):
        cases = {
            "Create a 30-second Instagram reel about saving water": "reel",
            "Design a logo for a bakery called Crumb": "logo",
            "Generate a short video of waves at sunset": "video",
            "Create an image of a cozy reading nook": "image",
            "Narrate this paragraph with a calm voice": "audio",
            "Edit this video into a tight cut": "editing",
            "Write a script about bees": "writing",
            "What should I call my channel?": "writing",
        }
        for text, kind in cases.items():
            self.assertEqual(creative_chat.classify(text, "auto", [], None), kind, text)
        self.assertEqual(creative_chat.classify("Make a video from this", "auto", ["cat.png"], None), "animation")
        self.assertEqual(creative_chat.classify("make the sky darker", "auto", [], {"output": "a.png"}), "revise")
        self.assertEqual(creative_chat.classify("make a new image of a fox", "auto", [], {"output": "a.png"}), "image")
        self.assertEqual(creative_chat.classify("anything", "logo", [], None), "logo")

    def test_unsupported_requests_are_named_not_faked(self):
        self.assertTrue(creative_chat.unsupported("upscale this to 4k"))
        self.assertTrue(creative_chat.unsupported("clone my voice for the narration"))
        self.assertTrue(creative_chat.unsupported("post it to instagram"))
        self.assertEqual(creative_chat.unsupported("a calm lake at dawn"), [])


class ToolTests(unittest.TestCase):
    def test_catalog_is_typed_and_has_no_shell(self):
        names = {tool["name"] for tool in creative_tools.catalog()}
        self.assertTrue({"create_project", "generate_image", "edit_image", "generate_logo", "generate_video", "create_reel",
                         "generate_voice", "get_job_status", "cancel_job", "search_assets", "export_project"} <= names)
        self.assertFalse(any(word in " ".join(names) for word in ("shell", "exec", "command", "run_")))
        for tool in creative_tools.catalog():
            self.assertEqual(tool["input_schema"].get("additionalProperties"), False, tool["name"])

    def test_arguments_are_validated(self):
        with self.assertRaises(Exception):
            creative_tools.run("generate_image", {"project": "../etc", "prompt": "a fox"}, None)
        with self.assertRaises(Exception):
            creative_tools.run("generate_image", {"project": "ok", "prompt": "a fox", "command": "rm -rf /"}, None)
        with self.assertRaises(KeyError):
            creative_tools.run("shell", {}, None)

    def test_logo_prompt_has_no_brand_name_and_forbids_lettering(self):
        class Queue:
            def submit_many(self, project, jobs):
                self.jobs = jobs
                return [{"id": str(n), "output": j["output"], "status": "queued"} for n, j in enumerate(jobs)]
        queue = Queue()
        with patch.object(creative_tools, "need"), patch.object(creative_tools.studio, "existing"):
            creative_tools.run("generate_logo", {"project": "ok", "brand": "Fernhill", "idea": "a Fernhill wheat sprig", "colors": "terracotta"}, queue)
        self.assertEqual(len(queue.jobs), 4)
        params = queue.jobs[0]["params"]
        self.assertNotIn("fernhill", params["prompt"].lower())
        self.assertIn("lettering", params["negative"])

    def test_region_mask_png(self):
        data = creative_tools.png_mask(8, 4, (2, 1, 6, 3))
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (8, 4))
        start = data.index(b"IDAT") + 4
        length = struct.unpack(">I", data[start - 8:start - 4])[0]
        rows = zlib.decompress(data[start:start + length])
        pixels = [rows[y * 9 + 1:(y + 1) * 9] for y in range(4)]
        self.assertEqual(pixels[0], b"\0" * 8)
        self.assertEqual(pixels[1], b"\0\0" + b"\xff" * 4 + b"\0\0")
        self.assertEqual(pixels[3], b"\0" * 8)


class ReelTests(unittest.TestCase):
    def test_plan_parsing_and_wrapping(self):
        self.assertEqual(reel.parse_json('```json\n{"title": "x"}\n```'), {"title": "x"})
        with self.assertRaises(ValueError):
            reel.parse_json("no json here")
        lines = reel.wrap("three easy ways to save water at home every day", 14)
        self.assertTrue(all(len(line) <= 14 for line in lines))
        self.assertEqual(" ".join(lines), "three easy ways to save water at home every day")
        with self.assertRaises(Exception):
            reel.Request(brief="a reel", seconds=500)


class ReelLengthTests(unittest.TestCase):
    def test_layout_is_exact_or_names_the_gap(self):
        timing, excess = reel.layout(30, 24.0, 8)
        self.assertEqual(excess, 0)
        self.assertAlmostEqual(timing["title"] + 24.0 + 8 * timing["pause"] + timing["tail"], 30, places=2)
        self.assertLess(reel.layout(30, 31.0, 8)[1], 0)  # too long: negative excess
        self.assertGreater(reel.layout(30, 12.0, 2)[1], 0)  # too short: positive excess

    def plan(self, words_per_scene, scenes=9):
        return reel.Plan(title="T", scenes=[{"narration": " ".join(["word"] * words_per_scene), "visual": "a view"} for _ in range(scenes)])

    @staticmethod
    def speak(plan, speed):  # a narrator at 2.5 words per second
        return [len(s.narration.split()) / 2.5 / speed for s in plan.scenes]

    def test_long_script_speeds_up_slightly_then_fits_without_cutting_words(self):
        request = reel.Request(brief="a brief", seconds=30)
        plan, speed, timing, log = reel.fit(request, None, self.plan(8), lambda *a: None, self.speak)  # 72 words = 28.8 s of speech
        self.assertIsNotNone(timing)
        self.assertEqual(reel.word_count(plan.scenes), 72)
        self.assertTrue(1.0 < speed <= reel.SPEED_RANGE[1])
        speech = sum(self.speak(plan, speed))
        self.assertAlmostEqual(timing["title"] + speech + 8 * timing["pause"] + timing["tail"], 30, places=2)

    def test_far_too_long_script_is_reworded_only_where_allowed(self):
        request = reel.Request(brief="a brief", seconds=30, plan=self.plan(12), editable=[2, 3])
        shorter = lambda request, project, plan, words, editable: reel.Plan.model_validate({**plan.model_dump(), "scenes": [
            {**s.model_dump(), "narration": "short line" if n in editable else s.narration} for n, s in enumerate(plan.scenes, 1)]})
        with patch.object(reel, "resize_narration", side_effect=shorter) as resize:
            plan, speed, timing, log = reel.fit(request, None, request.plan, lambda *a: None, self.speak)
        self.assertEqual(resize.call_args.args[4], [2, 3])
        self.assertEqual(plan.scenes[0].narration, request.plan.scenes[0].narration)  # locked scenes keep every word
        self.assertIsNone(timing)  # still too long: reported, not cut
        self.assertGreaterEqual(len(log), 2)

    def test_given_plan_without_editable_scenes_is_never_reworded(self):
        request = reel.Request(brief="a brief", seconds=30, plan=self.plan(12))
        with patch.object(reel, "resize_narration") as resize:
            _, _, timing, _ = reel.fit(request, None, request.plan, lambda *a: None, self.speak)
        resize.assert_not_called()
        self.assertIsNone(timing)


class ClaimTests(unittest.TestCase):
    def test_factual_script_cannot_hide_a_claim_as_fiction_and_the_brief_is_a_source(self):
        import json
        import fact_check
        sent = []
        def chat(provider, messages, **kwargs):
            sent.append(messages[0]["content"])
            return {"provider": "ollama", "model": "fake", "text": json.dumps({"genre": "factual", "claims": [
                {"text": "Our flour comes from a local farm.", "kind": "fiction", "verdict": "unverifiable", "reason": "no source"},
                {"text": "Bread rises because of yeast.", "kind": "fact", "verdict": "sound", "reason": ""}]})}
        with patch.object(providers, "chat", chat):
            review = fact_check.review("ollama", "", "Scene 1: Our flour comes from a local farm.",
                                       sources=reel.claim_sources(reel.Request(brief="Fernhill Bakery uses flour from Brook Farm.")))
        self.assertEqual([c["text"] for c in review["flagged"]], ["Our flour comes from a local farm."])
        self.assertIn("Brook Farm", sent[0])


class ReelRevisionTests(unittest.TestCase):
    def plan(self):
        return reel.Plan(title="Water", scenes=[reel.Scene(narration=f"Tip number {n} here", visual=f"picture {n}", text=f"Tip {n}") for n in (1, 2, 3)])

    def revise(self, answers, text):
        replies = iter(answers)
        with patch.object(providers, "chat", lambda *a, **k: {"text": next(replies), "provider": "ollama", "model": "m"}):
            return reel.write_plan(reel.Request(brief="water"), None, previous=self.plan(), revision=text)[0]

    def test_only_named_scenes_change(self):
        new = '{"narration": "Call a plumber for leaks", "visual": "a plumber at a sink", "kind": "photo", "text": "Call a plumber"}'
        plan = self.revise(['{"change": [2], "remove": []}', new], "Change the second tip to calling a plumber")
        self.assertEqual(plan.scenes[1].text, "Call a plumber")
        self.assertEqual([plan.scenes[0], plan.scenes[2]], [self.plan().scenes[0], self.plan().scenes[2]])

    def test_repeated_scene_is_retried_and_removal_needs_asking(self):
        same = '{"narration": "Tip number 2 here", "visual": "picture 2", "kind": "photo", "text": "Tip 2"}'
        new = '{"narration": "Something new", "visual": "a new picture", "kind": "photo", "text": "New"}'
        plan = self.revise(['{"change": [2], "remove": [1, 3]}', same, new], "Make the second tip punchier")
        self.assertEqual(len(plan.scenes), 3)  # remove ignored: the request did not ask to delete anything
        self.assertEqual(plan.scenes[1].text, "New")
        self.assertEqual(len(self.revise(['{"change": [3], "remove": []}'], "Remove the last scene").scenes), 2)
        with self.assertRaises(ValueError):
            self.revise(['{"change": [], "remove": []}'], "make it better")


class ComfyGraphTests(unittest.TestCase):
    def test_image_graphs(self):
        text, _ = comfy.image_workflow("a red fox", aspect="16:9", seed=1)
        kinds = {node["class_type"] for node in text.values()}
        self.assertIn("EmptyLatentImage", kinds)
        latent = next(node for node in text.values() if node["class_type"] == "EmptyLatentImage")
        self.assertEqual((latent["inputs"]["width"], latent["inputs"]["height"]), (1344, 768))
        region, _ = comfy.image_workflow("snow", source="a.png", mask="m.png", denoise=.75, seed=1)
        kinds = {node["class_type"] for node in region.values()}
        self.assertTrue({"LoadImage", "VAEEncode", "LoadImageMask", "SetLatentNoiseMask"} <= kinds)
        sampler = next(node for node in region.values() if node["class_type"] == "KSampler")
        self.assertEqual(sampler["inputs"]["denoise"], .75)

    def test_video_graph_length(self):
        graph, _, _ = comfy.video_workflow("waves", seconds=3, seed=1)
        node = next(node for node in graph.values() if node["class_type"] == "WanVaceToVideo")
        self.assertEqual(node["inputs"]["length"], 49)
        self.assertEqual((node["inputs"]["width"], node["inputs"]["height"]), (832, 480))
        long, _, _ = comfy.video_workflow("waves", seconds=60, seed=1)
        self.assertEqual(next(n for n in long.values() if n["class_type"] == "WanVaceToVideo")["inputs"]["length"], 81)
        photo, _, _ = comfy.video_workflow("snow", seconds=3, seed=1, reference="nook.png")
        vace = photo["7"]["inputs"]
        self.assertNotIn("reference_image", vace)
        frames, masks = photo[vace["control_video"][0]], photo[photo[vace["control_masks"][0]]["inputs"]["image"][0]]
        self.assertEqual(photo[frames["inputs"]["image1"][0]]["class_type"], "ImageScale")  # the photo is frame 0
        self.assertEqual(photo[masks["inputs"]["image1"][0]]["inputs"]["color"], 0)  # and is kept
        self.assertEqual(photo[masks["inputs"]["image2"][0]]["inputs"]["batch_size"], 48)  # the other 48 are generated


class ProviderApiTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "projects").mkdir()
        shutil.copytree(studio.ROOT / "templates", root / "templates")
        self.enterContext(patch.object(studio, "ROOT", root))
        self.vault = FakeVault()
        self.enterContext(patch.object(providers, "vault", self.vault))
        for name in ("SETTINGS", "USAGE", "TARGET"):
            self.enterContext(patch.object(providers, name, getattr(providers, name)))
        app = studio_api.create_app(root / "test.sqlite")
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1:8765"))
        self.client.get("/")
        self.client.headers.update({"X-Studio-Request": "1"})

    def test_test_database_never_shares_real_settings_or_keys(self):
        self.assertTrue(providers.TARGET.startswith("CreativeLab/test-"))
        self.assertNotEqual(providers.SETTINGS, studio_api.ROOT / ".local-runtime" / "providers.json")

    def test_keys_are_masked_and_never_returned(self):
        secret = "fake-test-0123456789abcdefWXYZ"
        saved = self.client.put("/api/providers/openai/credential", json={"secret": secret})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertNotIn(secret, saved.text)
        listed = self.client.get("/api/providers")
        self.assertNotIn(secret, listed.text)
        row = next(item for item in listed.json()["providers"] if item["id"] == "openai")
        self.assertTrue(row["credential"].endswith("WXYZ"))
        self.assertNotIn(secret, providers.SETTINGS.read_text(encoding="utf-8"))
        self.assertEqual(self.client.delete("/api/providers/openai/credential").status_code, 200)
        row = next(item for item in self.client.get("/api/providers").json()["providers"] if item["id"] == "openai")
        self.assertIsNone(row["credential"])

    def test_cloud_needs_permission_and_local_only_blocks_it(self):
        self.vault.put("openai", "fake-test-0123456789abcdef")
        with self.assertRaisesRegex(ValueError, "Allow cloud processing"):
            providers.allowed("openai")
        data = providers.load()
        data["providers"]["openai"]["settings"]["cloud_allowed"] = True
        providers.allowed("openai", data=data)
        with self.assertRaisesRegex(ValueError, "attachments"):
            providers.allowed("openai", media=True, data=data)
        data["global"]["local_only"] = True
        with self.assertRaisesRegex(ValueError, "Local-only"):
            providers.allowed("openai", data=data)
        providers.allowed("ollama", data=data)

    def test_routing_discovery_and_fallback_against_local_fake_apis(self):
        import json, threading, ollama_inference
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        seen = []

        class Fake(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, body, code=200):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                seen.append(("GET", self.path, dict(self.headers)))
                vendor = self.path.split("/")[1]
                self.reply({"gemini": {"models": [{"name": "models/gemini-test", "supportedGenerationMethods": ["generateContent"]},
                                                  {"name": "models/embed-test", "supportedGenerationMethods": ["embedContent"]}]},
                            "anthropic": {"data": [{"id": "claude-test"}]}, "openai": {"data": [{"id": "gpt-test"}]}}[vendor])

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append(("POST", self.path, dict(self.headers), body))
                if body.get("model") == "broken":
                    return self.reply({"error": {"message": "overloaded"}}, 500)
                if self.path.startswith("/anthropic/messages"):
                    return self.reply({"content": [{"type": "text", "text": "from claude"}], "usage": {"input_tokens": 3, "output_tokens": 2}})
                if self.path == "/gemini/models/gemini-test:generateContent":
                    return self.reply({"candidates": [{"content": {"parts": [{"text": "from gemini"}]}}], "usageMetadata": {"promptTokenCount": 3}})
                if self.path == "/openai/chat/completions":
                    return self.reply({"choices": [{"message": {"content": "from openai"}}], "usage": {"prompt_tokens": 3, "completion_tokens": 2}})
                self.reply({}, 404)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}"
        keys = {"openai": "fake-test-openai-0123456789", "anthropic": "fake-test-claude-0123456789", "gemini": "fake-test-gemini-0123456789"}
        data = providers.load()
        for name, key in keys.items():
            self.enterContext(patch.dict(providers.CATALOG[name], {"base": f"{url}/{name}"}))
            self.vault.put(name, key)
            data["providers"][name]["settings"]["cloud_allowed"] = True
        providers.save(data)
        found = {name: providers.test(name)["models"] for name in keys}
        self.assertEqual(found, {"openai": ["gpt-test"], "anthropic": ["claude-test"], "gemini": ["gemini-test"]})
        for name in keys:
            answer = providers.chat(name, [{"role": "user", "content": "hello"}])
            self.assertEqual(answer["text"], f"from {'claude' if name == 'anthropic' else name}")
            self.assertNotIn(keys[name], json.dumps(answer))
        posts = {call[1].split("/")[1]: call[2] for call in seen if call[0] == "POST"}
        self.assertEqual(posts["anthropic"]["x-api-key"], keys["anthropic"])
        self.assertEqual(posts["gemini"]["x-goog-api-key"], keys["gemini"])
        self.assertEqual(posts["openai"]["Authorization"], "Bearer " + keys["openai"])
        with self.assertRaisesRegex(ValueError, "Allow sending attachments"):
            providers.chat("openai", [{"role": "user", "content": "describe"}], images=["a.png"])
        data = providers.load()
        data["providers"]["openai"]["settings"]["media_allowed"] = True
        providers.save(data)
        with self.assertRaisesRegex(ValueError, "local models only"):
            providers.chat("openai", [{"role": "user", "content": "describe"}], images=["a.png"])
        # Ollama fails and no fallback is configured: nothing goes to a paid provider.
        before = len(seen)
        self.enterContext(patch.object(ollama_inference, "chat", side_effect=ValueError("Ollama is not running")))
        with self.assertRaisesRegex(ValueError, "not running"):
            providers.chat_with_fallback("ollama", [{"role": "user", "content": "hi"}])
        self.assertEqual(len(seen), before)
        # A failing cloud model moves on only to the fallback you listed, and says so.
        data = providers.load()
        data["global"]["fallback"] = ["anthropic"]
        providers.save(data)
        answer = providers.chat_with_fallback("openai", [{"role": "user", "content": "hi"}], model="broken")
        self.assertEqual((answer["provider"], answer["fallback_from"]), ("anthropic", "openai"))
        self.assertIn("500", answer["fallback_reason"])

    def test_chat_with_unpermitted_cloud_provider_queues_nothing(self):
        cid = self.client.post("/api/chat/conversations", json={"title": "guard"}).json()["id"]
        reply = self.client.post(f"/api/chat/conversations/{cid}/messages", json={"text": "Write a tagline", "mode": "writing", "provider": "openai"})
        self.assertEqual(reply.status_code, 200, reply.text)
        data = reply.json()["message"]["data"]
        self.assertIn("Allow cloud processing", data.get("error", ""))
        self.assertFalse(data.get("jobs"))

    def test_conversation_lifecycle(self):
        cid = self.client.post("/api/chat/conversations", json={"title": "First"}).json()["id"]
        self.assertEqual(self.client.put(f"/api/chat/conversations/{cid}", json={"pinned": True, "title": "Renamed"}).status_code, 200)
        self.assertEqual(self.client.get("/api/chat/conversations", params={"q": "Renamed"}).json()[0]["pinned"], True)
        self.client.put(f"/api/chat/conversations/{cid}", json={"archived": True})
        self.assertEqual(self.client.get("/api/chat/conversations").json(), [])
        self.assertEqual(len(self.client.get("/api/chat/conversations", params={"archived": True}).json()), 1)
        self.assertEqual(self.client.delete(f"/api/chat/conversations/{cid}").status_code, 200)
        self.assertEqual(self.client.get(f"/api/chat/conversations/{cid}").status_code, 404)


if __name__ == "__main__":
    unittest.main()


class BrandKitTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "projects").mkdir()
        shutil.copytree(studio.ROOT / "templates", root / "templates")
        self.enterContext(patch.object(studio, "ROOT", root))
        self.enterContext(patch.object(providers, "vault", FakeVault()))
        for name in ("SETTINGS", "USAGE", "TARGET"):
            self.enterContext(patch.object(providers, name, getattr(providers, name)))
        self.enterContext(patch.object(brand_kits, "KITS", brand_kits.KITS))
        self.root = root
        self.client = self.enterContext(TestClient(studio_api.create_app(root / "test.sqlite"), base_url="http://127.0.0.1:8765"))
        self.client.get("/")
        self.client.headers.update({"X-Studio-Request": "1"})

    def logo(self):
        path = self.root / "logo.png"
        path.write_bytes(creative_tools.png_mask(64, 32, (0, 0, 32, 32)))
        return path

    def test_kit_lifecycle_files_and_watermark(self):
        self.assertTrue(str(brand_kits.KITS).startswith(str(self.root)))  # kits live beside the database, not in the repo
        made = self.client.post("/api/brand-kits", json={"name": "Fernhill Bakery", "style": "warm film photography",
                                                         "colors": {"primary": "#C2410C", "secondary": "#FDE68A", "accent": "#7C2D12",
                                                                    "background": "#FFF7ED", "text": "#1C1917"}})
        self.assertEqual(made.status_code, 201, made.text)
        self.assertEqual(made.json()["slug"], "fernhill-bakery")
        self.assertEqual(self.client.post("/api/brand-kits", json={"name": "Fernhill bakery"}).status_code, 400)  # same slug
        with self.logo().open("rb") as handle:
            up = self.client.post("/api/brand-kits/fernhill-bakery/files", files={"file": ("mark.png", handle, "image/png")})
        self.assertEqual(up.status_code, 201, up.text)
        bad = self.client.post("/api/brand-kits/fernhill-bakery/files", files={"file": ("notes.txt", b"hello", "text/plain")})
        self.assertEqual(bad.status_code, 400)
        kit = {**made.json(), "logos": ["mark.png"], "watermark": {"enabled": True, "logo": "mark.png", "position": "bottom-left"}}
        kit.pop("slug")
        self.assertEqual(self.client.put("/api/brand-kits/fernhill-bakery", json={**kit, "logos": ["missing.png"]}).status_code, 400)
        saved = self.client.put("/api/brand-kits/fernhill-bakery", json=kit)
        self.assertEqual(saved.status_code, 200, saved.text)
        loaded = brand_kits.load("fernhill-bakery")
        overlay, (name, path) = brand_kits.watermark("fernhill-bakery", loaded, 1080, 1920, 30)
        self.assertEqual((overlay["width"], overlay["height"]), (130, 65))  # 12% of the width, the logo's own shape
        self.assertEqual((overlay["x"], overlay["y"]), (43, 1920 - 65 - 43))
        self.assertTrue(path.is_file() and name == "watermark.png")
        self.assertEqual(brand_kits.prompt(loaded, "a loaf"), "a loaf. warm film photography")
        self.assertEqual(brand_kits.palette(loaded, {"muted": "x"})["background"], "#FFF7ED")
        self.assertEqual(self.client.delete("/api/brand-kits/fernhill-bakery/files/mark.png").status_code, 400)  # still in use
        self.assertEqual(self.client.get("/api/brand-kits/fernhill-bakery/files/..%2Fkit.json").status_code, 404)
        self.assertEqual(self.client.delete("/api/brand-kits/fernhill-bakery").status_code, 200)
        self.assertEqual(self.client.get("/api/brand-kits").json(), [])

    def test_chat_reel_uses_kit_template_and_voice(self):
        body = creative_chat.Message(text="Make an instagram reel about bread", kit="")
        self.assertEqual(creative_chat.reel_format(body), (30, "9:16"))
        self.assertEqual(creative_chat.reel_format(creative_chat.Message(text="a youtube video about bread")), (60, "16:9"))
        self.assertEqual(creative_chat.reel_format(creative_chat.Message(text="a 45 second linkedin reel")), (45, "1:1"))


@unittest.skipUnless(logo_vector.available() and shutil.which("ffmpeg") and shutil.which("node"), "VTracer, FFmpeg or Node is not installed")
class LogoVectorTests(unittest.TestCase):
    def test_mark_becomes_real_paths_with_knockout_and_editable_lockup(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "projects").mkdir()
        shutil.copytree(studio.ROOT / "templates", root / "templates")
        self.enterContext(patch.object(studio, "ROOT", root))
        studio.new("logo-test")
        folder = root / "projects" / "logo-test"
        mark = folder / "exports" / "mark.png"  # a cream background, a terracotta square and a cream bar inside it
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=c=0xF6EFE4:s=256x256", "-frames:v", "1", "-vf",
                       "drawbox=x=48:y=48:w=160:h=160:color=0xB4532A:t=fill,drawbox=x=112:y=72:w=32:h=112:color=0xF6EFE4:t=fill", str(mark)])
        report = creative_tools.run("vectorize_logo", {"project": "logo-test", "source": "mark.png", "name": "Fernhill"}, None)
        self.assertTrue((folder / "production" / "logo-vectors" / "mark.json").is_file())
        folder = folder / "exports"
        (folder / "out").mkdir()
        for name in report["files"].values():
            shutil.copy(folder / name, folder / "out" / name)
        self.assertTrue(report["all_vector"])
        self.assertEqual(report["background_removed"][:2], "#F")
        self.assertGreater(report["fidelity_ssim"], .9)
        dark = (folder / "out" / report["files"]["svg_dark"]).read_text(encoding="utf-8")
        self.assertEqual(set(logo_vector.FILL.findall(dark)), {"#111111"})  # the light bar is knocked out, not painted
        lockup = (folder / "out" / report["files"]["lockup_horizontal_svg"]).read_text(encoding="utf-8")
        self.assertIn(">Fernhill</text>", lockup)
        self.assertNotIn("<image", lockup)
        pixels, width, height = logo_vector.rgba(folder / "out" / report["files"]["lockup_horizontal_png"])
        self.assertFalse(any(pixels[(y * width + width - 1) * 4 + 3] for y in range(height)))  # the name is not clipped


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg is not installed")
class EnhanceTests(unittest.TestCase):
    def test_limits_graph_and_interpolation_with_comparison(self):
        import enhance
        graph = enhance.upscale_workflow("frame.png", 2)
        self.assertEqual(graph["2"]["inputs"]["model_name"], "RealESRGAN_x4plus.pth")
        self.assertEqual(graph["4"]["inputs"]["scale_by"], .5)  # 4x model, resized down to 2x
        self.assertNotIn("4", enhance.upscale_workflow("frame.png", 4))
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            clip, big = folder / "clip.mp4", folder / "big.png"
            execution.ff(["-f", "lavfi", "-i", "testsrc2=size=320x240:rate=12:duration=1", "-pix_fmt", "yuv420p", clip])
            execution.ff(["-f", "lavfi", "-i", "color=c=gray:size=1600x1200", "-frames:v", "1", big])
            with self.assertRaisesRegex(ValueError, "needs a video"):
                enhance.plan(big, 1, True)
            with self.assertRaisesRegex(ValueError, "1 megapixel"):
                enhance.plan(big, 2, False)
            with self.assertRaisesRegex(ValueError, "Choose"):
                enhance.plan(clip, 1, False)
            report = enhance.run(clip, folder / "stage.mp4", "enhanced-1.mp4", upscale=1, interpolate=True)
            self.assertEqual(report["output"], "enhanced-1.mp4")  # the delivered name, not the job's staging file
            self.assertEqual(report["after"]["fps"], 24)
            self.assertEqual((report["after"]["width"], report["after"]["height"]), (320, 240))
            side = next(s for s in execution.probe(folder / "enhanced-1-compare.mp4")["streams"] if s["codec_type"] == "video")
            self.assertEqual((side["width"], side["height"]), (640, 240))
            self.assertTrue((folder / "enhanced-1.mp4.json").is_file())
