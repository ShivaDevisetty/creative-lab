import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import auto_editor as ae
import auto_styles as st
import execution
import studio
import studio_api

FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")


def reference(cuts, median, luma, saturation=60.0, spread=120.0, audio=True):
    return {"duration": 60, "analyzed_seconds": 60, "width": 1080, "height": 1920, "shots": cuts + 1,
            "cuts_per_minute": cuts, "mean_shot_seconds": 60 / (cuts + 1),
            "color": {"luma": luma, "saturation": saturation, "spread": spread, "frames": 12},
            "pauses": {"count": 10, "per_minute": 10, "median": median, "p75": median} if audio else None}


class RuleTests(unittest.TestCase):
    def test_measurements_compile_into_pacing_colour_and_inferred_caption_position(self):
        report = {"rights": "own", "references": {"a.mp4": reference(20, .2, 150), "b.mp4": reference(30, .3, 170)},
                  "observations": [{"captions": "upper"}, {"captions": "none"}]}
        params = st.compile_params(report)
        self.assertEqual(params.cuts_per_minute, 25)
        self.assertAlmostEqual(params.keep_pause, .25)
        self.assertAlmostEqual(params.pause_threshold, .65)
        self.assertEqual((params.target.luma, params.captions.position), (160, "upper"))
        tight = st.compile_params({"references": {"a.mp4": reference(40, None, 100)}, "observations": []})
        self.assertEqual((tight.keep_pause, tight.pause_threshold), (.08, .3))
        silent = st.compile_params({"references": {"a.mp4": reference(10, None, 100, audio=False)}, "observations": []})
        self.assertEqual(silent.keep_pause, st.Params().keep_pause)

    def test_grade_moves_source_toward_target_within_bounds(self):
        g = st.grade(st.Target(luma=170, saturation=90, spread=150), {"luma": 90, "saturation": 30, "spread": 100})
        self.assertEqual((g.contrast, g.saturation), (1.5, 2.5))
        self.assertGreater(g.brightness, 0)
        extreme = st.grade(st.Target(luma=0, saturation=0, spread=1), {"luma": 255, "saturation": 0, "spread": 255})
        self.assertEqual((extreme.brightness, extreme.contrast, extreme.saturation), (-.3, .6, 0))

    def test_guide_is_a_readable_skill_with_rules_and_labelled_inference(self):
        profile = {"slug": "my-style", "name": "My style", "revision": 2, "notes": "Fast and bright.",
                   "params": st.Params(cuts_per_minute=12, target=st.Target(luma=150, saturation=70, spread=140)).model_dump(),
                   "references": [reference(12, .2, 150) | {"file": "a.mp4", "rights": "own"}],
                   "observations": [{"file": "a.mp4", "at": 3, "model": "gemma3:4b", "description": "A presenter.",
                                     "captions": "lower"}],
                   "feedback": [{"revision": 2, "project": "p", "note": "tighter", "changes": {"keep_pause": [.25, .1]}}]}
        text = st.guide(profile)
        self.assertTrue(text.startswith("---\nname: my-style\n"))
        for needle in ("## Pacing", "0.60 s", "12.0 visual cuts", "## Colour", "a.mp4 (own)", "(inferred",
                       "keep_pause 0.25 → 0.1"):
            self.assertIn(needle, text)


class ApiTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "projects").mkdir()
        shutil.copytree(studio.ROOT / "templates", root / "templates")
        self.enterContext(patch.object(studio, "ROOT", root))
        self.client = self.enterContext(TestClient(studio_api.create_app(root / "test.sqlite"), base_url="http://127.0.0.1:8765"))
        self.client.get("/")
        self.client.headers.update({"X-Studio-Request": "1"})
        for slug in ("first", "second", "third"):
            self.assertEqual(self.client.post("/api/projects", json={"slug": slug, "title": slug}).status_code, 201)

    def create(self, **extra):
        response = self.client.post("/api/auto-styles", json={"name": "Bright Fast", "project": "first"} | extra)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_revisions_history_and_rollback(self):
        profile = self.create(notes="first")
        self.assertEqual((profile["slug"], profile["revision"]), ("bright-fast", 1))
        self.assertEqual(self.client.post("/api/auto-styles", json={"name": "bright  fast", "project": "first"}).status_code, 400)
        params = st.Params.model_validate(profile["params"]).model_copy(update={"keep_pause": .1}).model_dump()
        edited = self.client.put("/api/auto-styles/bright-fast", json={"revision": 1, "params": params}).json()
        self.assertEqual((edited["revision"], edited["params"]["keep_pause"]), (2, .1))
        self.assertEqual(self.client.put("/api/auto-styles/bright-fast", json={"revision": 1, "params": params}).status_code, 409)
        self.assertEqual(self.client.get("/api/auto-styles/bright-fast/revisions/1").json()["params"]["keep_pause"], .25)
        back = self.client.post("/api/auto-styles/bright-fast/rollback", json={"revision": 2, "to": 1}).json()
        self.assertEqual((back["revision"], back["params"]["keep_pause"], back["notes"]), (3, .25, "first"))
        self.assertEqual([row["reason"] for row in back["history"]][-1], "Rolled back to revision 1")
        self.assertEqual(self.client.get("/api/auto-styles").json()[0]["revision"], 3)
        self.assertEqual(self.client.get("/api/auto-styles/..%2Fsecret").status_code, 404)
        self.assertEqual(self.client.get("/api/auto-styles/Bad.Name").status_code, 400)
        self.assertEqual(self.client.get("/api/auto-styles", headers={"Origin": "https://example.com"}).status_code, 403)

    def test_approved_feedback_updates_the_style_and_a_second_project_reuses_it(self):
        self.create()
        url = "/api/projects/first/auto-editor"
        edit = ae.Edit(settings=ae.Settings(keep_pause=.1, captions=ae.Captions(size=96))).model_dump()
        saved = self.client.put(url, json={"revision": 0, "edit": edit}).json()
        body = {"revision": 1, "style": "bright-fast", "style_revision": 1, "note": "Tighter, bigger captions"}
        self.assertEqual(self.client.post(url + "/feedback", json=body).status_code, 400)  # not approved yet
        self.client.put(url, json={"revision": saved["revision"], "edit": saved["edit"] | {"approved_revision": 2}})
        learned = self.client.post(url + "/feedback", json=body | {"revision": 2})
        self.assertEqual(learned.status_code, 200, learned.text)
        profile = learned.json()
        self.assertEqual((profile["revision"], profile["params"]["keep_pause"], profile["params"]["captions"]["size"]), (2, .1, 96))
        self.assertEqual(profile["feedback"][0]["changes"], {"keep_pause": [.25, .1], "captions.size": [72, 96]})
        self.assertIn("Tighter, bigger captions", profile["guide"])
        self.assertEqual(self.client.post(url + "/feedback", json=body | {"revision": 2}).status_code, 409)

        other = "/api/projects/second/auto-editor"
        self.client.put(other, json={"revision": 0, "edit": ae.Edit(approved_revision=1).model_dump()})
        used = self.client.post(other + "/style", json={"revision": 1, "style": "bright-fast"})
        self.assertEqual(used.status_code, 200, used.text)
        result = used.json()
        self.assertEqual(result["revision"], 2)
        self.assertEqual(result["edit"]["style"], {"slug": "bright-fast", "revision": 2})
        self.assertEqual((result["edit"]["settings"]["keep_pause"], result["edit"]["settings"]["captions"]["size"]), (.1, 96))
        self.assertIsNone(result["edit"]["approved_revision"])
        self.assertEqual(self.client.post(other + "/style", json={"revision": 1, "style": "bright-fast"}).status_code, 409)
        self.assertEqual(self.client.post(other + "/style", json={"revision": 2, "style": "missing"}).status_code, 404)

    def test_style_learns_from_two_projects_and_a_third_reuses_both_lessons(self):
        self.create()

        def approve(slug, settings):
            url = f"/api/projects/{slug}/auto-editor"
            stored = self.client.get(url).json()
            saved = self.client.put(url, json={"revision": stored["revision"], "edit": stored["edit"] | {"settings": settings}}).json()
            return self.client.put(url, json={"revision": saved["revision"], "edit": saved["edit"] | {"approved_revision": saved["revision"] + 1}}).json()

        def learn(slug, style_revision, note):
            approved = self.client.get(f"/api/projects/{slug}/auto-editor").json()
            response = self.client.post(f"/api/projects/{slug}/auto-editor/feedback", json={
                "revision": approved["revision"], "style": "bright-fast", "style_revision": style_revision, "note": note})
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        approve("first", ae.Settings(keep_pause=.1).model_dump())
        self.assertEqual(learn("first", 1, "Tighter pauses")["revision"], 2)
        second = self.client.post("/api/projects/second/auto-editor/style", json={"revision": 0, "style": "bright-fast"}).json()
        self.assertEqual(second["edit"]["style"]["revision"], 2)
        settings = second["edit"]["settings"] | {"captions": second["edit"]["settings"]["captions"] | {"uppercase": True}}
        approve("second", settings)
        learned = learn("second", 2, "Uppercase captions")
        self.assertEqual((learned["revision"], [row["project"] for row in learned["feedback"]]), (3, ["first", "second"]))
        third = self.client.post("/api/projects/third/auto-editor/style", json={"revision": 0, "style": "bright-fast"}).json()
        s = third["edit"]["settings"]
        self.assertEqual((third["edit"]["style"]["revision"], s["keep_pause"], s["captions"]["uppercase"]), (3, .1, True))
        # Earlier projects keep the revision they used; nothing changes them behind the editor's back.
        self.assertEqual(self.client.get("/api/projects/first/auto-editor").json()["edit"]["style"], None)
        self.assertEqual(self.client.get("/api/projects/second/auto-editor").json()["edit"]["style"]["revision"], 2)
        self.assertIn("Uppercase captions", learned["guide"])

    def test_measurement_requires_rights_and_videos(self):
        url = "/api/projects/first/auto-styles/measure"
        self.assertEqual(self.client.post(url, json={"references": ["a.mp4"]}).status_code, 422)
        self.assertEqual(self.client.post(url, json={"references": ["a.mp4"], "rights": "found-online"}).status_code, 422)
        self.assertEqual(self.client.post(url, json={"references": ["a.wav"], "rights": "own"}).status_code, 400)
        self.assertEqual(self.client.post(url, json={"references": ["../a.mp4"], "rights": "own"}).status_code, 400)

    @unittest.skipUnless(FFMPEG, "FFmpeg and ffprobe required")
    def test_measured_reference_profile_grades_footage_toward_its_colour(self):
        source = studio.ROOT / "projects" / "first" / "source"
        # Reference: bright, saturated, a hard cut every second, speech bursts separated by 0.3 s pauses.
        bursts = "+".join(f"between(t,{start:.1f},{start + 1:.1f})" for start in (0, 1.3, 2.6, 3.9, 5.2))
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                       "testsrc2=size=320x240:rate=30:duration=6.2,eq=brightness=.2:saturation=1.6,"
                       "drawbox=x=0:y=0:w=iw:h=ih/2:color=black:t=fill:enable='mod(floor(t),2)'",
                       "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000:duration=6.2",
                       "-filter:a", f"volume='if({bursts},1,0)':eval=frame", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                       "-c:a", "aac", "-shortest", str(source / "ref.mp4")])
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                       "testsrc2=size=320x240:rate=30:duration=2,eq=brightness=-.2:saturation=.5", "-c:v", "libx264",
                       "-pix_fmt", "yuv420p", str(source / "dull.mp4")])
        out = studio.ROOT / "projects" / "first" / "exports" / "measure.json"
        st.measure("first", {"references": ["ref.mp4"], "rights": "own"}, out, lambda *_: None)
        report = json.loads(out.read_text(encoding="utf-8"))
        measured = report["references"]["ref.mp4"]
        self.assertGreaterEqual(measured["shots"], 5)
        self.assertAlmostEqual(measured["pauses"]["median"], .3, delta=.06)
        params = st.compile_params(report)
        self.assertAlmostEqual(params.keep_pause, measured["pauses"]["median"], delta=.001)

        created = self.client.post("/api/auto-styles", json={"name": "Measured", "project": "first", "measurement": "measure.json"})
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["references"][0]["rights"], "own")
        target = st.Target.model_validate(created.json()["params"]["target"])
        self.client.put("/api/projects/first/auto-editor", json={"revision": 0, "edit": ae.Edit(source="dull.mp4").model_dump()})
        graded = self.client.post("/api/projects/first/auto-editor/style", json={"revision": 1, "style": "measured"}).json()
        g = graded["edit"]["grade"]
        manifest = {"width": 320, "height": 240, "fps": 30, "clips": [{"file": "dull.mp4", "start": 0, "duration": 1.5}]}
        studio_api.Timeline.model_validate(manifest | {"grade": g})
        execution.timeline("first", manifest, "plain.mp4")
        execution.timeline("first", manifest | {"grade": g}, "graded.mp4")
        exports = studio.ROOT / "projects" / "first" / "exports"
        plain, styled = (st.color_stats(exports / name, 1.5) for name in ("plain.mp4", "graded.mp4"))
        for key in ("luma", "saturation"):
            self.assertLess(abs(styled[key] - getattr(target, key)), abs(plain[key] - getattr(target, key)) * .6, (key, plain, styled))


if __name__ == "__main__":
    unittest.main()
