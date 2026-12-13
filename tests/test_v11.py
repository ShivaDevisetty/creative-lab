"""V11 conversational creation: routing, typed tools, provider credentials and permissions, reel planning and ComfyUI graphs."""
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
import zlib
from unittest.mock import patch

from fastapi.testclient import TestClient

import comfy
import creative_chat
import creative_tools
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
