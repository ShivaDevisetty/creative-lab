import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import auto_editor as ae
import auto_motion as am
import execution
import local_engines
import studio
import studio_api

FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")


def words(text, start=0.0, step=.5):
    return [{"i": i, "word": " " + token, "start": round(start + i * step, 3), "end": round(start + i * step + .4, 3),
             "probability": .99} for i, token in enumerate(text.split())]


def frame(path, at, size):
    return subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1",
                           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout[:size]


class EventTests(unittest.TestCase):
    def setUp(self):
        self.words = words("Today I will show you how to cut a talking head video in minutes with captions and zooms")
        self.result = {"removed_words": [], "keeps": [(0, 10)], "output_seconds": 10}
        self.analysis = {"words": self.words}

    def edit(self, **motion):
        return ae.Edit(motion=ae.Motion(**motion))

    def test_zooms_are_spaced_cards_avoid_heading_and_every_event_has_a_reason(self):
        plan = am.events(self.edit(emphasis=[3, 7, 9, 12, 15, 17], heading="Cut a talking head video"), self.analysis, self.result)
        starts = [row["start"] for row in plan["zooms"]]
        self.assertTrue(all(b - a >= 3 for a, b in zip(starts, starts[1:])), starts)
        self.assertTrue(all(row["start"] >= 2.5 for row in plan["cards"]))
        self.assertEqual(plan["cards"][0]["text"], "CUT")
        self.assertTrue(all(row["reason"] for row in plan["zooms"] + plan["cards"] + plan["sounds"]))
        self.assertIn("source 3.50s", plan["cards"][0]["reason"])
        self.assertEqual([row["kind"] for row in plan["sounds"]][0], "impact")
        quiet = am.events(self.edit(emphasis=[3], sfx=False, zoom=False), self.analysis, self.result)
        self.assertEqual((quiet["zooms"], quiet["sounds"]), ([], []))

    def test_hook_guard_rejects_new_numbers_and_claims(self):
        self.assertEqual(am.hook_check("Cut talking head videos in minutes", self.words), [])
        self.assertEqual(am.hook_check("Cut videos in 5 minutes", self.words), ["5"])
        self.assertEqual(am.hook_check("Guaranteed viral results", self.words), ["Guaranteed", "viral", "results"])
        self.assertEqual(am.suggest_hook(self.words), "Today I will show you how to cut")

    def test_composition_escapes_text_and_blocks_network(self):
        spec = {"kind": "card", "text": "<script>alert(1)</script>", "seconds": 1.2, "width": 1080, "height": 268,
                "color": "#FFFFFF", "highlight": "#FFD400", "outline": "#000000"}
        page = am.composition(spec)
        self.assertNotIn("<script>", page)
        self.assertIn(local_engines.CSP, page)
        self.assertIn("data-no-timeline", page)


class GraphicTests(unittest.TestCase):
    def setUp(self):
        self.words = words("Our revenue grew to forty thousand dollars this year and the team doubled in size")
        self.analysis = {"words": self.words}

    def plan(self, graphics, removed=(), keeps=((0, 10),), **settings):
        edit = ae.Edit(motion=ae.Motion(graphics=graphics, sfx=False, zoom=False), **settings)
        return edit, am.events(edit, self.analysis, {"removed_words": list(removed), "keeps": list(keeps), "output_seconds": 10})

    def test_components_validate_escape_and_format_numbers(self):
        import motion_components as mc
        with self.assertRaises(Exception):
            ae.Graphic.model_validate({"component": {"kind": "kinetic", "text": "x", "color": "red"}, "first": 0})
        with self.assertRaises(Exception):
            ae.Graphic.model_validate({"component": {"kind": "phone", "image": "../secret.png"}, "first": 0})
        with self.assertRaises(Exception):
            ae.Graphic.model_validate({"component": {"kind": "kinetic", "text": "x"}, "first": 0, "box": [.5, .5, .6, .2]})
        graphic = ae.Graphic.model_validate({"component": {"kind": "comment", "author": "<b>", "text": "</style><script>x</script>"},
                                             "first": 0})
        page = mc.composition(graphic.component, 900, 300, 2)
        self.assertNotIn("<script>", page)
        self.assertNotIn("</style><", page.split("<body>")[1])
        self.assertIn(local_engines.CSP, page)
        self.assertEqual(mc.number(1234567.5, 1, "en-US"), "1,234,567.5")
        self.assertEqual(mc.number(1234567, 0, "hi-IN"), "12,34,567")
        self.assertEqual(mc.number(1234, 0, "es-ES"), "1234")
        self.assertEqual(mc.number(12345.25, 2, "de-DE"), "12.345,25")

    def test_graphics_follow_words_avoid_face_and_captions_and_survive_cuts(self):
        kinetic = {"component": {"kind": "kinetic", "text": "Revenue up"}, "first": 1}
        counter = {"component": {"kind": "counter", "end": 40000, "prefix": "$"}, "first": 4, "box": [.1, .6, .5, .2]}
        _, plan = self.plan([kinetic, counter], removed=[1])
        first, second = plan["graphics"]
        self.assertEqual(first["start"], 1.0)  # word 1 was cut, so it starts on word 2
        self.assertIn("word 1 was cut", first["reason"])
        self.assertEqual(second["box"], [.1, .6, .5, .2])
        cued = am.events(ae.Edit(motion=ae.Motion(graphics=[kinetic], zoom=False)), self.analysis,
                         {"removed_words": [], "keeps": [(0, 10)], "output_seconds": 10})
        self.assertEqual([(row["kind"], row["at"]) for row in cued["sounds"]], [("pop", .5)])
        self.assertIn("placed by you", second["reason"])
        # a face where the default box would be moves the graphic down, clear of the face and the captions
        face = (.5, .2)
        edit = ae.Edit(motion=ae.Motion(graphics=[kinetic]))
        box, note = am.place(edit, edit.motion.graphics[0], face)
        band = am.caption_band(edit)
        self.assertTrue(box[1] >= face[1] + .14 or box[1] + box[3] <= face[1] - .14, box)
        self.assertTrue(box[1] + box[3] <= band[0] or box[1] >= band[1], (box, band))
        self.assertIn("moved", note)
        tall = ae.Edit(motion=ae.Motion(graphics=[{"component": {"kind": "calendar", "year": 2027, "month": 3, "day": 1}, "first": 0}]))
        box, note = am.place(tall, tall.motion.graphics[0], (.5, .31))  # no full-size room between face and captions
        self.assertIn("shrunk", note)
        self.assertTrue(box[1] >= .45 and box[1] + box[3] <= am.caption_band(tall)[0], box)
        _, late = self.plan([{"component": {"kind": "kinetic", "text": "late"}, "first": 15}], keeps=((0, 5),))
        self.assertEqual(late["graphics"], [])
        self.assertIn("after the end", late["graphic_warnings"][0])

    def test_graphics_keep_clear_of_the_presenter_matte_moving_or_shrinking(self):
        edit = ae.Edit.model_validate({"settings": {"width": 1920, "height": 1080, "captions": {"mode": "off"}}})
        counter = ae.Graphic.model_validate({"component": {"kind": "counter", "end": 5}, "first": 0})
        right_half = [((c + .5) / 12, (r + .5) / 12, (c + .5) / 12 > .5) for r in range(12) for c in range(12)]
        box, note = am.place(edit, counter, None, right_half)
        self.assertLessEqual(am.covered_share(right_half, box), .05)
        self.assertIn("shrunk", note)
        everywhere = [(x, y, True) for x, y, _ in right_half]
        box, note = am.place(edit, counter, None, everywhere)
        self.assertIn("least overlap", note)
        behind = ae.Graphic.model_validate({"component": {"kind": "kinetic", "text": "Hi"}, "first": 0, "behind": True})
        self.assertEqual(am.place(edit, behind, None, everywhere)[1], "behind the presenter")
        matte = {"grid": 12, "display": [1920, 1080], "frames": [{"t": 0, "grid": "".join("9" if c >= 6 else "0" for r in range(12) for c in range(12))},
                                                                 {"t": .5, "grid": "".join("9" if c == 0 else "0" for r in range(12) for c in range(12))}]}
        cells = am.presenter_cells(matte, 0, 1, edit)
        self.assertEqual(sum(p for *_, p in cells), 7 * 12)  # a hand passing the left column counts for the window

    def test_stamp_click_and_map_validate_and_escape(self):
        import motion_components as mc
        with self.assertRaises(ValueError):
            mc.Map(places=["A", "B"], xs=[.1], ys=[.1, .2])
        with self.assertRaises(ValueError):
            mc.Map(places=["A"], xs=[1.4], ys=[.1])
        plain = mc.Map(places=["<b>A</b>"], xs=[.2], ys=[.3])
        self.assertEqual(mc.IMAGES(plain), [])  # no image: a drawn grid, nothing to copy
        self.assertEqual(mc.IMAGES(mc.Map(image="city.png", places=["A"], xs=[.2], ys=[.3])), ["city.png"])
        html = mc.composition(plain, 800, 400, 3)
        self.assertIn("&lt;b&gt;A&lt;/b&gt;", html)
        self.assertNotIn("<script", html)
        click = mc.composition(mc.Click(label="Go", done="Done", from_x=.1, from_y=.2), 600, 200, 2.5)
        self.assertIn("left:10.0%; top:20.0%", click)
        stamp = mc.composition(mc.Stamp(text="OK", shape="circle", angle=12), 400, 200, 2)
        self.assertIn("--a:12.0deg", stamp)
        for kind in ("stamp", "click", "map"):
            self.assertIn(kind, mc.BOXES)

    def test_layout_names_each_graphic_by_its_properties(self):
        edit, plan = self.plan([{"component": {"kind": "toggle", "label": "Captions"}, "first": 2}])
        files, overlays, _, _ = am.layout(edit, plan)
        spec = next(f for f in files if f["kind"] == "component")
        self.assertRegex(spec["name"], r"^motion-graphic-[0-9a-f]+\.webm$")
        self.assertEqual(spec["component"]["label"], "Captions")
        over = next(o for o in overlays if o["file"] == spec["name"])
        self.assertEqual((over["offset"], over["x"]), (1.0, round(edit.settings.width * .1)))
        edit2, plan2 = self.plan([{"component": {"kind": "toggle", "label": "Captions", "on": False}, "first": 2}])
        self.assertNotEqual(spec["name"], next(f for f in am.layout(edit2, plan2)[0] if f["kind"] == "component")["name"])


class ApiTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "projects").mkdir()
        shutil.copytree(studio.ROOT / "templates", root / "templates")
        self.enterContext(patch.object(studio, "ROOT", root))
        self.client = self.enterContext(TestClient(studio_api.create_app(root / "test.sqlite"), base_url="http://127.0.0.1:8765"))
        self.client.get("/")
        self.client.headers.update({"X-Studio-Request": "1"})
        self.client.post("/api/projects", json={"slug": "talk", "title": "talk"})
        self.project = root / "projects" / "talk"

    def test_operations_listing_includes_new_jobs(self):
        listing = self.client.get("/api/operations")
        self.assertEqual(listing.status_code, 200, listing.text)
        self.assertTrue({"auto-motion", "auto-analyze", "style-measure", "acquire-reference"} <= set(listing.json()))

    @unittest.skipUnless(FFMPEG, "FFmpeg and ffprobe required")
    def test_motion_must_be_rendered_before_export_and_hook_comes_from_the_transcript(self):
        source = self.project / "source" / "talk.mp4"
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=10",
                       "-f", "lavfi", "-i", "sine=duration=10", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(source)])
        spoken = words("Most people edit slowly. Today I cut talking head videos in minutes with captions")
        report = {"version": 1, "source": "talk.mp4", "source_sha256": ae.production.digest(source), "duration": 10.0,
                  "orientation": {}, "engine": {}, "silences": [], "words": spoken, "suggestions": []}
        (self.project / "exports" / "analysis.json").write_text(json.dumps(report), encoding="utf-8")
        edit = ae.Edit(source="talk.mp4", analysis="analysis.json", settings=ae.Settings(width=320, height=568),
                       motion=ae.Motion(emphasis=[6, 9], heading="Talking head videos in minutes", graphics=[
                           {"component": {"kind": "counter", "end": 10, "suffix": " min"}, "first": 10},
                           {"component": {"kind": "phone", "image": "absent.png"}, "first": 4}]))
        url = "/api/projects/talk/auto-editor"
        kinds = self.client.get("/api/auto-editor/components").json()
        self.assertEqual(len(kinds), 15)
        self.assertTrue({"stamp", "click", "map"} <= set(kinds))
        self.assertIn("end", kinds["counter"]["schema"]["properties"])
        saved = self.client.put(url, json={"revision": 0, "edit": edit.model_dump() | {"approved_revision": 1}}).json()
        motion = self.client.post(url + "/plan", json=saved).json()["plan"]["motion"]
        self.assertEqual(len(motion["missing"]), len(motion["files"]))
        self.assertEqual(motion["heading"]["unsupported_words"], [])
        self.assertEqual([row["component"]["kind"] for row in motion["graphics"]], ["counter"])
        self.assertIn("absent.png is not in the project", " ".join(motion["warnings"]))
        blocked = self.client.post(url + "/render", json={"revision": 1, "output": "final.mp4"})
        self.assertIn("motion graphics", blocked.text)
        with patch.object(local_engines, "hyperframes_status", return_value={"ready": True}):
            queued = self.client.post(url + "/motion", json={"revision": 1, "output": "motion.json"})
        self.assertEqual(queued.status_code, 201, queued.text)
        self.assertEqual(queued.json()["spec"]["operation"], "auto-motion")
        hook = self.client.post(url + "/hook", json={"revision": 1}).json()
        self.assertEqual((hook["hook"], hook["unsupported_words"]), ("Most people edit slowly", []))
        # With every file in place the plan has nothing missing and the timeline validates with zoom and mastering.
        for row in motion["files"]:
            shutil.copy(source, self.project / "source" / (row["name"].rsplit(".", 1)[0] + ".mp4"))
            (self.project / "source" / row["name"]).write_bytes((self.project / "source" / "talk.mp4").read_bytes())
        planned = self.client.post(url + "/plan", json=saved).json()
        self.assertEqual(planned["plan"]["motion"]["missing"], [])
        timeline = studio_api.Timeline.model_validate(planned["timeline"])
        self.assertEqual((timeline.master.lufs, len(timeline.zoom.events)), (-14, 1))  # keywords 1.5 s apart: one zoom
        self.assertTrue(any(row.file.startswith("motion-heading-") for row in timeline.overlays))
        self.assertTrue(any(row.file.startswith("motion-graphic-") for row in timeline.overlays))


@unittest.skipUnless(FFMPEG, "FFmpeg and ffprobe required")
class RenderTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "projects").mkdir()
        shutil.copytree(studio.ROOT / "templates", root / "templates")
        self.enterContext(patch.object(studio, "ROOT", root))
        studio.new("fx")
        self.source = root / "projects" / "fx" / "source"
        self.exports = root / "projects" / "fx" / "exports"
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=4",
                       "-f", "lavfi", "-i", "sine=frequency=500:duration=4", "-filter:a", "volume=0.05",
                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(self.source / "clip.mp4")])
        self.base = {"width": 320, "height": 240, "fps": 30, "clips": [{"file": "clip.mp4", "start": 0, "duration": 4, "keep_audio": True}]}

    def test_zoom_moves_only_inside_its_event_and_mastering_reaches_target_loudness(self):
        execution.timeline("fx", self.base, "plain.mp4")
        zoom = {"anchor_x": .5, "anchor_y": .5, "events": [{"start": 1, "end": 2.5, "scale": 1.25}]}
        execution.timeline("fx", self.base | {"zoom": zoom, "master": {"lufs": -14}}, "zoomed.mp4")
        size = 320 * 240 * 3

        def diff(at):
            a, b = frame(self.exports / "plain.mp4", at, size), frame(self.exports / "zoomed.mp4", at, size)
            return sum(abs(x - y) for x, y in zip(a, b)) / size
        self.assertLess(diff(.4), 2)
        self.assertGreater(diff(1.8), 15)
        self.assertLess(diff(3.5), 2)
        loud = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(self.exports / "zoomed.mp4"), "-af", "ebur128",
                               "-f", "null", "-"], capture_output=True, text=True).stderr
        integrated = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", loud)[-1])
        self.assertAlmostEqual(integrated, -14, delta=1.5)

    def test_transparent_webm_overlay_keeps_its_alpha(self):
        overlay = self.source / "card.webm"
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=c=black@0.0:size=320x120:rate=30:duration=2,format=yuva420p,"
                       "drawbox=x=0:y=0:w=160:h=120:color=red@1:t=fill:replace=1", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p",
                       "-auto-alt-ref", "0", str(overlay)])
        layer = {"file": "card.webm", "x": 0, "y": 0, "width": 320, "height": 120, "offset": 0, "duration": 2, "opacity": 1}
        execution.timeline("fx", self.base | {"overlays": [layer]}, "layered.mp4")
        execution.timeline("fx", self.base, "plain.mp4")
        size = 320 * 240 * 3
        layered, plain = frame(self.exports / "layered.mp4", 1, size), frame(self.exports / "plain.mp4", 1, size)
        left = (60 * 320 + 80) * 3
        right = (60 * 320 + 240) * 3
        self.assertGreater(layered[left], 180)
        self.assertLess(layered[left + 1], 80)
        self.assertLess(sum(abs(layered[right + k] - plain[right + k]) for k in range(3)), 40)

    def test_graphic_behind_the_presenter_is_hidden_where_the_matte_covers_and_follows_the_cut(self):
        # matte: the right half is the presenter (192x192 grey, like the segmentation runner writes)
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=black:size=192x192:rate=30:duration=4,"
                       "drawbox=x=96:y=0:w=96:h=192:color=white:t=fill", "-pix_fmt", "gray", "-c:v", "ffv1", str(self.source / "clip.matte.mkv")])
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=red:size=320x120:rate=30:duration=3",
                       "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", str(self.source / "band.webm")])
        layer = {"file": "band.webm", "x": 0, "y": 60, "width": 320, "height": 120, "offset": 0, "duration": 3, "opacity": 1, "behind": True}
        clips = [{"file": "clip.mp4", "start": 0, "duration": 1.5, "matte": "clip.matte.mkv"},
                 {"file": "clip.mp4", "start": 2, "duration": 1.5, "matte": "clip.matte.mkv"}]
        execution.timeline("fx", self.base | {"clips": clips, "overlays": [layer]}, "behind.mp4")
        execution.timeline("fx", self.base | {"clips": clips}, "plain.mp4")
        size = 320 * 240 * 3
        for at in (.5, 2.2):  # before and after the cut
            behind, plain = frame(self.exports / "behind.mp4", at, size), frame(self.exports / "plain.mp4", at, size)
            left, right = (120 * 320 + 60) * 3, (120 * 320 + 260) * 3
            self.assertGreater(behind[left], 180)
            self.assertLess(behind[left + 1], 80)  # the graphic shows over the background
            self.assertLess(sum(abs(behind[right + k] - plain[right + k]) for k in range(3)), 40)  # the presenter stays in front
        with self.assertRaises(ValueError):
            execution.timeline("fx", self.base | {"overlays": [layer]}, "no-matte.mp4")

    @unittest.skipUnless(local_engines.hyperframes_status()["ready"], "HyperFrames runtime not installed")
    def test_hyperframes_renders_a_transparent_keyword_card(self):
        spec = {"kind": "card", "text": "MINUTES", "seconds": 1.2, "width": 540, "height": 134, "color": "#FFFFFF",
                "highlight": "#FFD400", "outline": "#000000", "name": "motion-card-test.webm"}
        am.render("fx", {"files": [spec, {"kind": "pop", "seconds": .6, "name": "sfx-pop-test.wav"}]}, self.exports / "m.json", lambda *_: None)
        info = execution.probe(self.source / "motion-card-test.webm")
        video = info["streams"][0]
        self.assertEqual((video["codec_name"], video["width"], video["height"]), ("vp9", 540, 134))
        self.assertEqual(video.get("tags", {}).get("alpha_mode") or video.get("tags", {}).get("ALPHA_MODE"), "1")
        self.assertTrue((self.source / "sfx-pop-test.wav").is_file())
        report = json.loads((self.exports / "m.json").read_text(encoding="utf-8"))
        self.assertEqual(len(report["rendered"]), 2)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(FFMPEG, "FFmpeg and ffprobe required")
class MixTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "projects").mkdir()
        shutil.copytree(studio.ROOT / "templates", root / "templates")
        self.enterContext(patch.object(studio, "ROOT", root))
        studio.new("mix")
        self.source, self.exports = root / "projects" / "mix" / "source", root / "projects" / "mix" / "exports"
        # Speech-like voice only from 2 s to 4 s; a steady music bed throughout.
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=6",
                       "-f", "lavfi", "-i", "aevalsrc='0.5*sin(2*PI*300*t)*between(t,2,4)':s=48000:d=6",
                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(self.source / "talk.mp4")])
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=110:duration=8", "-filter:a", "volume=0.3",
                       str(self.source / "bed.wav")])

    def level(self, path, start, end):
        out = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-ss", str(start), "-t", str(end - start), "-i", str(path),
                              "-af", "astats=measure_overall=RMS_level:measure_perchannel=none", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        return float(re.findall(r"RMS level dB: (-?[\d.]+)", out)[-1])

    def test_music_ducks_under_the_voice_stems_match_buses_and_streams_stay_in_sync(self):
        timeline = studio_api.Timeline.model_validate({
            "width": 320, "height": 240, "fps": 30, "clips": [{"file": "talk.mp4", "start": 0, "duration": 6, "keep_audio": True}],
            "audio": [{"file": "bed.wav", "bus": "music", "fade_in": .5, "fade_out": 1}],
            "mix": {"duck": "strong", "stems": True, "clean_voice": True}, "master": {"lufs": -16, "true_peak": -2}}).model_dump()
        result = execution.timeline("mix", timeline, "mixed.mp4")
        self.assertEqual(sorted(row["bus"] for row in result["stems"]), ["music", "voice"])
        music = self.exports / "mixed-music.wav"
        ducked = self.level(music, 2.5, 3.5) - self.level(music, 1, 1.8)
        self.assertLess(ducked, -6, "music is at least 6 dB lower while the voice speaks")
        self.assertLess(self.level(music, 5.6, 5.95), self.level(music, 4.6, 5) - 6, "fade out at the end")
        self.assertLess(abs(result["av_sync"]["start_offset"]), 1 / 30)
        loud = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(self.exports / "mixed.mp4"), "-af", "ebur128=peak=true",
                               "-f", "null", "-"], capture_output=True, text=True).stderr
        self.assertLess(float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", loud)[-1]), -1.4)
        self.assertLessEqual(abs(result["loudness"]["lufs"] + 16), .5, result["loudness"])  # measured, corrected if needed
        self.assertLessEqual(result["loudness"]["true_peak"], -1.4)
        plain = execution.timeline("mix", timeline | {"mix": {"duck": "off"}}, "plain.mp4")
        self.assertNotIn("stems", plain)


@unittest.skipUnless(FFMPEG, "FFmpeg and ffprobe required")
class SplitTests(unittest.TestCase):
    def render(self, slide=0):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "projects").mkdir()
        shutil.copytree(studio.ROOT / "templates", root / "templates")
        self.enterContext(patch.object(studio, "ROOT", root))
        studio.new("split")
        source, exports = root / "projects" / "split" / "source", root / "projects" / "split" / "exports"
        # red above, blue below (the "presenter" is the blue band); a green still as B-roll
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=red:s=320x120:d=4", "-f", "lavfi", "-i",
                       "color=blue:s=320x120:d=4", "-filter_complex", "vstack", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source / "talk.mp4")])
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=green:s=200x200", "-frames:v", "1", str(source / "still.png")])
        timeline = studio_api.Timeline.model_validate({
            "width": 320, "height": 240, "fps": 30, "clips": [{"file": "talk.mp4", "start": 0, "duration": 4}],
            "splits": [{"start": 1, "end": 3, "face_y": .75, "presenter": "top", "slide": slide}],
            "overlays": [{"file": "still.png", "x": 0, "y": 120, "width": 320, "height": 120, "offset": 1, "duration": 2, "fit": "cover",
                          "slide": slide}]}).model_dump()
        execution.timeline("split", timeline, "split.mp4")
        size = 320 * 240 * 3

        def colour(at, y):
            raw = frame(exports / "split.mp4", at, size)
            r, g, b = raw[(y * 320 + 160) * 3:(y * 320 + 160) * 3 + 3]
            return max((r, "red"), (g, "green"), (b, "blue"))[1]
        return colour

    def test_split_moves_the_presenter_band_into_its_half_only_inside_the_window(self):
        colour = self.render()
        self.assertEqual((colour(.5, 60), colour(.5, 180)), ("red", "blue"))
        self.assertEqual((colour(2, 60), colour(2, 180)), ("blue", "green"))
        self.assertEqual((colour(3.5, 60), colour(3.5, 180)), ("red", "blue"))

    def test_slide_glides_the_band_up_and_the_broll_in_from_below_and_back(self):
        colour = self.render(slide=1)
        # halfway through the 1 s slide in: the band has risen from 120 to 60 and the B-roll from 240 to 180
        self.assertEqual([colour(1.5, y) for y in (30, 100, 150, 215)], ["red", "blue", "blue", "green"])
        self.assertEqual((colour(2, 60), colour(2, 180)), ("blue", "green"))
        self.assertEqual([colour(2.5, y) for y in (30, 100, 150, 215)], ["red", "blue", "blue", "green"])
        self.assertEqual((colour(3.5, 60), colour(3.5, 180)), ("red", "blue"))

    def test_compare_frames_counts_identical_frames_and_measures_changed_ones(self):
        with tempfile.TemporaryDirectory() as work:
            a, b = Path(work) / "a.mkv", Path(work) / "b.mkv"
            execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=160x90:d=1:r=30", "-c:v", "ffv1", str(a)])
            execution.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(a), "-vf", "drawbox=x=0:y=0:w=40:h=40:color=red:t=fill:enable='gte(n,20)'",
                           "-c:v", "ffv1", str(b)])
            same = execution.compare_frames(a, a)
            changed = execution.compare_frames(a, b)
            self.assertEqual((same["frames"], same["identical"]), (30, 30))
            self.assertEqual((changed["frames"], changed["identical"]), (30, 20))
            self.assertLess(changed["psnr_min"], 30)

    def test_split_layout_places_broll_on_the_caption_side(self):
        words_ = words("Today we visit the ship and its harbour team")
        edit = ae.Edit(broll=[{"file": "ship.jpg", "first": 4, "last": 6, "layout": "split"}], motion=ae.Motion(sfx=False, zoom=False))
        plan = am.events(edit, {"words": words_}, {"removed_words": [], "keeps": [(0, 6)], "output_seconds": 6})
        row = plan["broll"][0]
        self.assertEqual(row["presenter"], "top")  # captions are lower, so the presenter goes on top
        self.assertNotIn("slide", am.layout(edit, plan)[1][0])
        edit.broll[0].transition = "slide"
        plan = am.events(edit, {"words": words_}, {"removed_words": [], "keeps": [(0, 6)], "output_seconds": 6})
        self.assertEqual(am.layout(edit, plan)[1][0]["slide"], am.SLIDE)
        overlay = next(o for o in am.layout(edit, plan)[1] if o["file"] == "ship.jpg")
        self.assertEqual((overlay["y"], overlay["height"]), (edit.settings.height - edit.settings.height // 4 * 2, edit.settings.height // 4 * 2))
