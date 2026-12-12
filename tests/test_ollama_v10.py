import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import ollama_inference as ai
import studio
import studio_api
import studio_orchestrator as plans


class OllamaInferenceTests(unittest.TestCase):
    def test_refinement_returns_the_validated_draft_without_the_json_envelope(self):
        response = {"done": True, "message": {"content": '{"draft":"  Start with rough scenes.  "}'}}
        _, draft = ai.response_text(response, ai.RefinedDraft, {"done_reason": "stop"})
        with patch("ollama_inference.chat", return_value={"structured": draft, "text": response["message"]["content"]}) as chat:
            result = ai.refine(ai.DEFAULT_PLANNER, "Polish the sentence.", config=ai.Settings(), project="sample")
        self.assertEqual(result["text"], "Start with rough scenes.")
        self.assertIs(chat.call_args.kwargs["schema"], ai.RefinedDraft)
        response["message"]["content"] = '{"draft":" "}'
        with self.assertRaises(ai.ResponseError):
            ai.response_text(response, ai.RefinedDraft, {"done_reason": "stop"})

    def test_completion_requires_stop_and_typed_content(self):
        result = {"done": True, "message": {"content": '{"answer":12}', "thinking": "private scratch work"}}
        from studio_ollama import TestAnswer
        text, parsed = ai.response_text(result, TestAnswer, {"done_reason": "stop"})
        self.assertEqual(parsed, {"answer": 12})
        self.assertNotIn("private", text)
        for reason in ["length", "unknown"]:
            with self.assertRaises(ai.ResponseError):
                ai.response_text(result, TestAnswer, {"done_reason": reason})
        with self.assertRaisesRegex(ai.ResponseError, "usable context"):
            ai.response_text(result, TestAnswer, {"done_reason": "stop", "prompt_tokens": 1023, "tokens": 1025, "context": 2048})
        result["message"]["content"] = '{"answer":12,"command":"unsupported"}'
        with self.assertRaisesRegex(ai.ResponseError, "invalid structured output"):
            ai.response_text(result, TestAnswer, {"done_reason": "stop"})

    def test_retry_is_bounded_and_switches_off_thinking(self):
        attempts = []
        def request(_provider, path, body=None, **_opts):
            if path == "/api/status":
                return {"cloud": {"disabled": True}}
            if path == "/api/tags":
                return {"models": [{"name": "local:test", "size": 200}]}
            if path == "/api/show":
                return {"capabilities": ["completion", "thinking"]}
            if path == "/api/ps":
                return {"models": []}
            if path == "/api/chat":
                attempts.append(body["think"])
                return {"done": True, "done_reason": "length" if body["think"] else "stop",
                        "message": {"content": "Final answer" if not body["think"] else "", "thinking": "private"}}
            return {}
        with tempfile.TemporaryDirectory() as directory, patch.object(studio, "ROOT", Path(directory).resolve()), \
                patch.dict(os.environ, {"STUDIO_LOCAL_INFERENCE": "1"}), \
                patch("local_providers.request", side_effect=request), patch.object(ai, "gpu_memory", return_value=None):
            result = ai.chat("local:test", "recommendations", "Test prompt", reviewed=False,
                             config=ai.Settings(thinking=True, cpu_fallback=True))
        self.assertEqual(attempts, [True, False])
        self.assertEqual(result["metrics"]["attempts"], 2)
        self.assertEqual(result["text"], "Final answer")

    def test_memory_admission_context_and_cpu_fallback(self):
        config = ai.Settings()
        model = {"bytes": 3 * 1048576 * 1024}
        gpu = {"free_mib": 4700, "total_mib": 6141}
        options, cpu = ai.select_options(config, "planning", model, {}, "Short brief", [], gpu, {})
        self.assertEqual(options["num_ctx"], 4096)
        self.assertFalse(cpu)
        with self.assertRaisesRegex(ValueError, "GPU memory"):
            ai.select_options(config, "planning", model, {}, "Short brief", [], None, {})
        with self.assertRaisesRegex(ValueError, "too long"):
            ai.select_options(config, "recommendations", model, {}, "x" * 12000, [], gpu, {})
        fallback = config.model_copy(update={"cpu_fallback": True})
        options, cpu = ai.select_options(fallback, "reference", model, {}, "A still", [b"sample"], None, {})
        self.assertTrue(cpu)
        self.assertEqual(options["num_gpu"], 0)

    def test_planning_model_cannot_override_explicit_constraints(self):
        draft = plans.Requirement(text="Make a 2-second video, 540x960, no crop.",
                                  purpose="video", footage=["input.mp4"], rights=True)
        assistance = {"model": ai.DEFAULT_PLANNER, "proposal": {"purpose": "logo", "framing": "fill", "audience": "Editors"}}
        with patch("studio_orchestrator.shutil.which", return_value="/fixture"):
            result = plans.plan(draft, 1, assistance=assistance)
        self.assertEqual((result["purpose"], result["width"], result["duration"]), ("video", 540, 2))
        self.assertEqual(next(row["selected"] for row in result["stages"] if row["id"] == "edit"), "ffmpeg-fit")
        self.assertEqual(result["assumptions"]["audience"], "Editors")

    def test_configuration_round_trip_and_role_validation(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(studio, "ROOT", Path(directory).resolve()), \
                patch.dict(os.environ, {"STUDIO_LOCAL_INFERENCE": "0"}), \
                patch("local_providers.status", return_value={"online": False, "inference": False, "models": []}):
            database = Path(directory) / "test.sqlite3"
            with TestClient(studio_api.create_app(database), base_url="http://127.0.0.1:8765") as client:
                client.get("/")
                route = "/api/providers/ollama/configuration"
                values = client.get(route).json()["settings"]
                values.update(mode="manual", profiles={"recommendations": {"context": 4096, "tokens": 960, "temperature": .3}})
                headers = {"X-Studio-Request": "1"}
                self.assertEqual(client.put(route, json=values).status_code, 403)
                self.assertEqual(client.put(route, json=values, headers=headers).status_code, 200)
                self.assertEqual(ai.settings().profiles["recommendations"].tokens, 960)
                invalid = dict(values, vision_model=ai.DEFAULT_PLANNER)
                self.assertEqual(client.put(route, json=invalid, headers=headers).status_code, 400)
                self.assertEqual(ai.settings().vision_model, ai.DEFAULT_VISION)
            with self.assertRaisesRegex(ValueError, "explicit opt-in"):
                ai.chat(ai.DEFAULT_PLANNER, "recommendations", "Local brief")

    def test_local_planner_recovers_when_provider_is_unreachable(self):
        with socket.socket() as reserved, patch.dict(os.environ, {"STUDIO_LOCAL_INFERENCE": "1"}):
            reserved.bind(("127.0.0.1", 0))
            port = reserved.getsockname()[1]
            with patch.dict(os.environ, {"STUDIO_OLLAMA_URL": f"http://127.0.0.1:{port}"}):
                draft = plans.Requirement(text="Create an editable SVG wordmark.")
                settings = ai.Settings()
                services = plans.model_services(draft, settings)
                assistance = plans.advise(draft, settings, services, "recommendations", "fixture")
                plan = plans.plan(draft, 1, services=services, assistance=assistance)
                self.assertEqual(plan["planner"], "Local capability rules")
                self.assertEqual(plan["purpose"], "logo")
                self.assertIn("Local model unavailable", plan["advisories"][0])

    def test_capability_check_rejects_cloud_before_posting_prompt(self):
        with patch.dict(os.environ, {"STUDIO_LOCAL_INFERENCE": "1"}), \
                patch("local_providers.request", return_value={"cloud": {"disabled": False}}) as request:
            with self.assertRaisesRegex(ValueError, "cloud disabled"):
                ai.chat(ai.DEFAULT_PLANNER, "recommendations", "Private local brief", config=ai.Settings())
            request.assert_called_once_with("ollama", "/api/status")


class WritingPatternTests(unittest.TestCase):
    def test_humanize_reports_patterns_and_rejects_added_claims(self):
        import writing_patterns as wp
        text = "In this article, we delve into editing. It plays a crucial role for 3 teams. I hope this helps!"
        self.assertEqual({"about-document", "ai-words", "inflated", "residue"}, {row["pattern"] for row in wp.check(text)})
        clean = {"structured": {"draft": "Editing matters to 3 teams."}, "model": "qwen3:4b", "text": "", "metrics": {}}
        result = wp.humanize(lambda *a, **k: clean, "qwen3:4b", text, config=None, project="p")
        self.assertEqual((result["after"], result["added"]), ([], []))
        inflated = clean | {"structured": {"draft": "Editing is guaranteed to help 40 teams at Acme."}}
        result = wp.humanize(lambda *a, **k: inflated, "qwen3:4b", text, config=None, project="p")
        self.assertEqual(result["added"], ["number 40", "name Acme", "claim word 'guaranteed'"])
        self.assertEqual(result["dropped_numbers"], ["3"])
        self.assertEqual(wp.check("Plain sentence. Another one."), [])
