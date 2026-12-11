"""Auto Video Editor: cut planning, retakes, captions, approvals and a real FFmpeg render."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import auto_editor as ae
import execution
import local_engines
import studio
import studio_api
import studio_jobs


def word(i, text, start, end):
    return {"i": i, "word": text, "start": start, "end": end, "probability": .9}


def sentence(i, start, text, step=.3):
    return [word(i + k, part, round(start + k * step, 3), round(start + k * step + step - .05, 3))
            for k, part in enumerate(text.split())]


class PlanTests(unittest.TestCase):
    def setUp(self):
        # "Today I will show you" (abandoned) ... "Today I will show you how to cut." ... "Done."
        self.words = sentence(0, 1.0, "Today I will show you") + sentence(5, 3.0, "Today I will show you how to cut.") \
            + sentence(13, 7.0, "Done.")
        self.silences = [{"start": 0, "end": .98}, {"start": 2.46, "end": 2.98}, {"start": 5.36, "end": 6.98},
                         {"start": 7.26, "end": 9.0}]
        self.edit = ae.Edit(source="talk.mp4")

    def rows(self, **settings):
        return ae.suggestions(self.words, 9.0, ae.Settings(**settings))

    def test_restarted_sentence_is_suggested_with_evidence(self):
        retake = [row for row in self.rows() if row["kind"] == "retake"]
        self.assertEqual(len(retake), 1)
        self.assertEqual(retake[0]["words"], [0, 1, 2, 3, 4])
        self.assertEqual(retake[0]["evidence"]["rule"], "restarted sentence")
        self.assertEqual(retake[0]["evidence"]["kept"], "Today I will show you how to cut.")
        self.assertEqual(retake[0]["evidence"]["removed_time"], [1.0, 2.45])
        self.assertFalse([row for row in self.rows(remove_retakes=False) if row["kind"] == "retake"])

    def test_plan_removes_retake_and_long_pauses_without_clipping_words(self):
        rows = self.rows()
        result = ae.plan(self.words, 9.0, self.silences, rows, self.edit)
        self.assertEqual(result["clipped_words"], [])
        self.assertEqual(result["removed_words"], [0, 1, 2, 3, 4])
        keeps = result["keeps"]
        for kept in self.words[5:]:
            self.assertTrue(any(a <= kept["start"] and kept["end"] <= b for a, b in keeps), kept)
        self.assertFalse(any(a < 2.0 < b for a, b in keeps))  # inside the abandoned take
        self.assertLess(result["output_seconds"], 5.0)
        for a, b in keeps:  # frame aligned at 30 fps
            self.assertAlmostEqual(a * 30, round(a * 30), places=3)
            self.assertAlmostEqual(b * 30, round(b * 30), places=3)

    def test_switching_off_a_suggestion_and_protection_keep_material(self):
        rows = self.rows()
        everything = ae.plan(self.words, 9.0, self.silences, rows, self.edit)
        kept = ae.plan(self.words, 9.0, self.silences, rows, self.edit.model_copy(update={"decisions": {"retake-0": False}}))
        self.assertEqual(kept["removed_words"], [])
        self.assertGreater(kept["output_seconds"], everything["output_seconds"])
        protected = self.edit.model_copy(update={"protected": [ae.Range(start=5.4, end=6.9, reason="dramatic pause")]})
        held = ae.plan(self.words, 9.0, self.silences, rows, protected)
        self.assertTrue(any(a <= 5.4 and 6.9 <= b for a, b in held["keeps"]))
        shielded = self.edit.model_copy(update={"protected": [ae.Range(start=1.0, end=2.5)]})
        self.assertEqual(ae.plan(self.words, 9.0, self.silences, rows, shielded)["removed_words"], [])

    def test_pauses_without_measured_silence_are_kept(self):
        rows = self.rows()
        noisy = ae.plan(self.words, 9.0, [], rows, self.edit.model_copy(update={"decisions": {"retake-0": False}}))
        self.assertEqual(noisy["keeps"], [[0.0, 9.0]])

    def test_manual_cut_removes_covered_words(self):
        edit = self.edit.model_copy(update={"manual_cuts": [ae.Range(start=6.95, end=7.4)]})
        result = ae.plan(self.words, 9.0, self.silences, self.rows(), edit)
        self.assertIn(13, result["removed_words"])

    def test_stutter_filler_and_unheard_words(self):
        words = sentence(0, 0, "I I want um to go")
        words.append({**word(6, "And", 3.0, 3.2), "silent": True})
        kinds = {row["kind"]: row for row in ae.suggestions(words, 4, ae.Settings())}
        self.assertEqual(kinds["stutter"]["words"], [0])
        self.assertEqual(kinds["filler"]["words"], [3])
        self.assertEqual(kinds["unheard"]["words"], [6])

    def test_refine_snaps_word_edges_to_measured_silence(self):
        words = ae.refine([word(0, "Today", 3.8, 4.32), word(1, "And", 25.92, 25.99), word(2, "way.", 2.0, 2.6)],
                          [{"start": 2.35, "end": 4.14}, {"start": 25.9, "end": 27.6}])
        self.assertEqual(words[0]["start"], 4.14)
        self.assertTrue(words[1]["silent"])
        self.assertEqual(words[2]["end"], 2.35)

    def test_captions_follow_the_cut_and_stay_ordered(self):
        rows = self.rows()
        result = ae.plan(self.words, 9.0, self.silences, rows, self.edit)
        built = ae.timeline(self.edit, {"words": self.words}, result)
        captions = built["captions"]
        self.assertEqual(" ".join(c["text"] for c in captions), "Today I will show you how to cut. Done.")
        self.assertEqual(built["caption_style"], "word")
        previous = 0
        for caption in captions:
            self.assertGreaterEqual(caption["start"], previous)
            self.assertGreater(caption["end"], caption["start"])
            self.assertLessEqual(caption["end"], result["output_seconds"] + 1e-6)
            self.assertLessEqual(len(caption["words"]), 3)
            previous = caption["end"]
        first = captions[0]["words"][0]
        self.assertAlmostEqual(first["start"], 3.0 - result["keeps"][0][0], places=2)
        self.assertEqual(len(built["clips"]), len(result["keeps"]))
        self.assertTrue(all(clip["keep_audio"] for clip in built["clips"]))
        studio_api.Timeline.model_validate(built)

    def test_orientation_reads_rotation_metadata(self):
        info = {"streams": [{"codec_type": "video", "width": 1920, "height": 1080,
                             "side_data_list": [{"rotation": -90}]}]}
        self.assertEqual(ae.orientation(info)["display"], [1080, 1920])
        self.assertEqual(ae.orientation(info)["orientation"], "portrait")


class PathTests(unittest.TestCase):
    def test_saved_path_entries_are_appended_once(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(os.rmdir, folder)
        with patch.dict(os.environ, {"PATH": os.pathsep.join(["/usr/bin", folder.upper() if os.name == "nt" else "/bin"])}), \
                patch.object(studio, "registry_paths", return_value=[folder + os.pathsep + "/missing/dir"]):
            added = studio.refresh_path()
            self.assertEqual(added, [] if os.name == "nt" else [folder])
            self.assertEqual(studio.refresh_path(), [])


class AcquireTests(unittest.TestCase):
    def test_rights_and_public_address_are_required(self):
        public = [(2, 1, 6, "", ("208.80.154.224", 443))]
        with patch("socket.getaddrinfo", return_value=public):
            self.assertEqual(local_engines.rights_check("https://commons.wikimedia.org/wiki/File:A.webm", "public-domain", True),
                             ("commons.wikimedia.org", False))
            self.assertTrue(local_engines.rights_check("https://www.youtube.com/watch?v=x", "own", True)[1])
            for url, rights, terms in (("http://commons.wikimedia.org/a", "own", True), ("https://user:pw@example.com/a", "own", True),
                                       ("https://example.com/a", "found-online", True), ("https://example.com/a", "own", False)):
                with self.assertRaises(ValueError, msg=url):
                    local_engines.rights_check(url, rights, terms)
        for address in ("127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"):
            with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", (address, 443))]), self.assertRaises(ValueError):
                local_engines.rights_check("https://intranet.example/a", "own", True)


class ApiTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "projects").mkdir()
        shutil.copytree(studio.ROOT / "templates", root / "templates")
        self.enterContext(patch.object(studio, "ROOT", root))
        app = studio_api.create_app(root / "test.sqlite")
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1:8765"))
        self.client.get("/")
        self.client.headers.update({"X-Studio-Request": "1"})
        self.assertEqual(self.client.post("/api/projects", json={"slug": "talk", "title": "talk"}).status_code, 201)
        self.url = "/api/projects/talk/auto-editor"

    def test_revisions_conflicts_and_approval_gate(self):
        self.assertEqual(self.client.get(self.url).json()["revision"], 0)
        edit = ae.Edit(source="talk.mp4", analysis="auto-analysis-talk.json").model_dump()
        first = self.client.put(self.url, json={"revision": 0, "edit": edit})
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(self.client.put(self.url, json={"revision": 0, "edit": edit}).status_code, 409)
        approved = self.client.put(self.url, json={"revision": 1, "edit": edit | {"approved_revision": 2}}).json()
        self.assertEqual(approved["edit"]["approved_revision"], 2)
        changed = self.client.put(self.url, json={"revision": 2, "edit": approved["edit"] | {"requirement": "tighter"}}).json()
        self.assertIsNone(changed["edit"]["approved_revision"])
        result = self.client.post(self.url + "/render", json={"revision": 3, "output": "final.mp4"})
        self.assertEqual(result.status_code, 400)
        self.assertEqual(self.client.get(self.url, headers={"Origin": "https://example.com"}).status_code, 403)
        bad = edit | {"source": "../outside.mp4"}
        self.client.put(self.url, json={"revision": 3, "edit": bad})
        self.assertEqual(self.client.post(self.url + "/plan", json={"revision": 0, "edit": bad}).status_code, 400)

    def test_reference_download_needs_attestation_and_queues_one_job(self):
        url = "/api/projects/talk/references/acquire"
        body = {"url": "https://commons.wikimedia.org/wiki/File:A.webm", "rights": "public-domain", "platform_terms": True}
        with patch.object(local_engines, "ytdlp_status", return_value={"ready": True}), \
                patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("208.80.154.224", 443))]):
            self.assertEqual(self.client.post(url, json=body | {"platform_terms": False}).status_code, 400)
            self.assertEqual(self.client.post(url, json=body | {"rights": "found-online"}).status_code, 422)
            self.assertEqual(self.client.post(url, json=body | {"cookies": "x"}).status_code, 422)
            queued = self.client.post(url, json=body)
        self.assertEqual(queued.status_code, 201, queued.text)
        self.assertEqual(queued.json()["spec"]["operation"], "acquire-reference")
        self.assertTrue(queued.json()["output"].startswith("reference-commons-wikimedia-org-"))

    def test_analysis_requires_an_approved_engine(self):
        with patch.object(ae, "whisper_status", return_value={"ready": False, "remediation": "Install it"}):
            result = self.client.post(self.url + "/analyze", json={"source": "talk.mp4"})
        self.assertEqual(result.status_code, 400)
        self.assertIn("Install it", result.text)
        self.assertEqual(self.client.get("/api/jobs").json(), [])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and ffprobe required")
    def test_planned_cut_renders_portrait_video_with_word_captions(self):
        source = studio.ROOT / "projects" / "talk" / "source" / "talk.mp4"
        # Landscape footage with tone bursts where the words are, silence between sentences.
        tones = "+".join(f"between(t,{a},{b})" for a, b in ((1, 2.45), (3, 5.35), (7, 7.25)))
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=9",
                       "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=9", "-filter:a",
                       f"volume='if({tones},1,0)':eval=frame", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                       "-shortest", str(source)])
        words = (sentence(0, 1.0, "Today I will show you")
                                                + sentence(5, 3.0, "Today I will show you how to cut.")
                                                + sentence(13, 7.0, "Done."))
        silences = ae.video_tools.detect_silence(source, -35, .1)["intervals"]
        settings = ae.Settings(width=360, height=640)
        report = {"version": 1, "source": "talk.mp4", "source_sha256": ae.production.digest(source), "duration": 9.0,
                  "orientation": {}, "engine": {}, "silences": silences, "words": words,
                  "suggestions": ae.suggestions(words, 9.0, settings)}
        (studio.ROOT / "projects" / "talk" / "exports" / "analysis.json").write_text(json.dumps(report), encoding="utf-8")
        edit = ae.Edit(source="talk.mp4", analysis="analysis.json", settings=settings).model_dump()
        planned = self.client.post(self.url + "/plan", json={"revision": 0, "edit": edit})
        self.assertEqual(planned.status_code, 200, planned.text)
        plan = planned.json()["plan"]
        self.assertEqual(plan["clipped_words"], [])
        saved = self.client.put(self.url, json={"revision": 0, "edit": edit}).json()
        sent = self.client.post(self.url + "/timeline", json={"revision": saved["revision"], "edit": edit})
        self.assertEqual(sent.status_code, 200, sent.text)
        self.assertEqual(self.client.get("/api/projects/talk/timeline").json()["caption_style"], "word")
        out = studio.ROOT / "projects" / "talk" / "exports" / "cut.mp4"
        execution.timeline("talk", sent.json()["timeline"], "cut.mp4")
        info = execution.probe(out)
        video = next(s for s in info["streams"] if s["codec_type"] == "video")
        self.assertEqual((video["width"], video["height"]), (360, 640))
        self.assertTrue(any(s["codec_type"] == "audio" for s in info["streams"]))
        self.assertAlmostEqual(float(info["format"]["duration"]), plan["output_seconds"], delta=.1)
        # The cut keeps every tone burst that carries a kept word: total measured sound stays the same.
        quiet = ae.video_tools.detect_silence(out, -35, .1)["intervals"]
        sound = float(info["format"]["duration"]) - sum(row["end"] - row["start"] for row in quiet)
        self.assertAlmostEqual(sound, (5.35 - 3) + (7.25 - 7), delta=.15)
        self.assertEqual(studio_jobs.SUFFIXES["auto-analyze"], {".json"})

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and ffprobe required")
    def test_rotation_metadata_and_manual_rotation_produce_upright_portrait(self):
        folder = studio.ROOT / "projects" / "talk" / "source"
        plain = folder / "sideways.mp4"
        # Left half white, right half black: upright portrait means white on top after a 90° turn.
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=black:size=640x360:rate=30:duration=1",
                       "-vf", "drawbox=x=0:y=0:w=320:h=360:color=white:t=fill", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(plain)])
        tagged = folder / "tagged.mp4"
        try:  # FFmpeg 7+ input option; older releases accept the legacy rotate tag
            execution.run(["ffmpeg", "-nostdin", "-v", "error", "-display_rotation", "-90", "-i", str(plain), "-c", "copy", str(tagged)])
        except subprocess.CalledProcessError:
            execution.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(plain), "-c", "copy", "-metadata:s:v:0", "rotate=90", str(tagged)])
        cases = [("sideways.mp4", 90)]
        if ae.orientation(execution.probe(tagged))["orientation"] == "portrait":
            cases.append(("tagged.mp4", 0))

        def halves(name, rotate):
            manifest = {"width": 180, "height": 320, "fps": 30, "framing": "fill",
                        "clips": [{"file": name, "start": 0, "duration": .5, "rotate": rotate}]}
            output = f"out-{name}"
            execution.timeline("talk", manifest, output)
            raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i",
                                  str(studio.ROOT / "projects" / "talk" / "exports" / output), "-frames:v", "1",
                                  "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
            top, bottom = raw[:180 * 160], raw[180 * 160:180 * 320]
            return sum(top) / len(top), sum(bottom) / len(bottom)

        for name, rotate in cases:
            top, bottom = halves(name, rotate)
            self.assertGreater(abs(top - bottom), 150, (name, top, bottom))


if __name__ == "__main__":
    unittest.main()
