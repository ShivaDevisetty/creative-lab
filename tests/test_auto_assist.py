"""Slice 4: requirement interpretation, timestamp revisions, B-roll, screenshots, tracking, caption measurement, snapshots."""
import json
import shutil
import subprocess
import tempfile
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import auto_ai
import auto_broll
import auto_editor as ae
import auto_motion as am
import auto_styles
import auto_vision as av
import execution
import local_engines
import studio
import studio_api
import studio_jobs

FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")
FACE_FIXTURE = studio.ROOT / ".local-runtime" / "fixtures" / "faces" / "portrait.jpg"


def words(text, start=0.0, step=.5):
    return [{"i": i, "word": " " + token, "start": round(start + i * step, 3), "end": round(start + i * step + .4, 3),
             "probability": .99} for i, token in enumerate(text.split())]


def ffmpeg(*args):
    execution.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)])


def luma(path, at, crop):
    out = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", *(["-ss", str(at)] if at else []), "-i", str(path), "-frames:v", "1",
                          "-vf", f"crop={crop},signalstats,metadata=mode=print:file=-", "-f", "null", "-"],
                         capture_output=True, text=True, check=True)
    if "YAVG=" not in out.stdout:
        raise AssertionError(out.stderr[-800:])
    return float(out.stdout.split("lavfi.signalstats.YAVG=")[1].split()[0])


class TrackingTests(unittest.TestCase):
    def test_points_map_through_rotation_and_fill_framing(self):
        settings = ae.Settings(width=1080, height=1920, framing="fill")
        # Landscape 1920x1080 filled into vertical: only the middle 608 px of width survive.
        self.assertEqual(av.to_output((.5, .5), [1920, 1080], settings), (.5, .5))
        self.assertEqual(av.to_output((.6, .3), [1920, 1080], settings)[1], .3)
        self.assertAlmostEqual(av.to_output((.6, .3), [1920, 1080], settings)[0], .5 + .1 * 1920 * (1920 / 1080) / 1080, 3)
        self.assertEqual(av.to_output((.9, .5), [1920, 1080], settings)[0], 1)  # outside the crop clamps to the edge
        turned = settings.model_copy(update={"rotate": 90, "width": 1080, "height": 1920})
        self.assertEqual(av.to_output((.25, .1), [1920, 1080], turned), (.9, .25))

    def test_anchor_uses_faces_then_moving_subject_then_nothing(self):
        report = {"display": [1080, 1920], "samples": [
            {"t": 0, "faces": [{"x": .2, "y": .2, "w": .2, "h": .1, "score": .9}], "motion": None},
            {"t": .5, "faces": [{"x": .3, "y": .2, "w": .2, "h": .1, "score": .9}, {"x": .8, "y": .8, "w": .05, "h": .03, "score": .7}], "motion": None},
            {"t": 4, "faces": [], "motion": {"x": .7, "y": .6, "area": .1}}]}
        settings = ae.Settings()
        spot = av.anchor(report, 0, .5, settings)
        self.assertEqual((spot["anchor_x"], spot["anchor_y"]), (.35, .25))
        self.assertIn("presenter in 2 of 2", spot["tracked"])
        self.assertIn("moving subject", av.anchor(report, 3.8, 4.2, settings)["tracked"])
        self.assertIsNone(av.anchor(report, 10, 11, settings))

    def test_zoom_follows_tracking_unless_the_anchor_is_manual(self):
        analysis = {"words": words("Today I will show you how to cut a talking head video in minutes")}
        result = {"removed_words": [], "keeps": [(0, 8)], "output_seconds": 8}
        tracking = {"display": [1080, 1920], "samples": [{"t": t / 2, "faces": [{"x": .6, "y": .1, "w": .2, "h": .1, "score": .9}],
                                                           "motion": None} for t in range(16)]}
        auto = am.events(ae.Edit(motion=ae.Motion(emphasis=[7])), analysis, result, tracking)
        self.assertEqual((auto["zooms"][0]["anchor_x"], auto["zooms"][0]["anchor_y"]), (.7, .15))
        manual = am.events(ae.Edit(motion=ae.Motion(emphasis=[7], anchor="manual")), analysis, result, tracking)
        self.assertNotIn("anchor_x", manual["zooms"][0])

    @unittest.skipUnless(local_engines.face_model().is_file() and FACE_FIXTURE.is_file() and FFMPEG,
                         "YuNet model and the local public-domain face fixture are not present")
    def test_yunet_follows_a_moving_face(self):
        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder) / "pan.mp4"
            ffmpeg("-f", "lavfi", "-i", "color=c=0x303840:s=1080x1920:d=4:r=30", "-i", FACE_FIXTURE, "-filter_complex",
                   "[1:v]scale=640:-2[p];[0:v][p]overlay=x='60+t*80':y=500", "-c:v", "libx264", "-pix_fmt", "yuv420p", clip)
            out = execution.run([local_engines.whisper_python(), "-I", av.RUNNER, local_engines.face_model(), shutil.which("ffmpeg"),
                                 clip, "--width", "360", "--height", "640"]).stdout
        samples = json.loads(out)["samples"]
        xs = [av.centre(av.biggest(s["faces"]))[0] for s in samples]
        self.assertTrue(all(s["faces"] for s in samples))
        self.assertAlmostEqual(xs[-1] - xs[0], 80 * 3.5 / 1080, delta=.02)  # the face moved 280 px in 3.5 s


def face(x, y, w=.2, h=.36):
    return {"x": x - w / 2, "y": y - h / 2, "w": w, "h": h, "score": .9}


class CameraTests(unittest.TestCase):
    def report(self, rows):
        return {"display": [1920, 1080], "samples": [{"t": i / 2, "faces": faces, "motion": None} for i, faces in enumerate(rows)]}

    def test_noisy_detections_give_a_still_camera_and_gaps_are_bridged(self):
        jitter = [.012, -.01, .008, -.014, .01, -.006]
        rows = [[] if 8 <= i < 12 else [face(.62 + jitter[i % 6], .4 + jitter[(i + 2) % 6] / 2)] for i in range(30)]
        rows = [r + ([face(.2, .45, .08, .14)] if i % 3 == 0 else []) for i, r in enumerate(rows)]  # a smaller second face
        path, evidence = av.camera(self.report(rows))
        self.assertEqual(len(path), 2)  # one still position for the whole clip
        self.assertAlmostEqual(path[0][1], .62, delta=.02)
        self.assertEqual((evidence["camera_jitter"], evidence["camera_cuts"]), (0, 0))
        self.assertGreater(evidence["detection_jitter"], .005)
        self.assertEqual(evidence["bridged"], 4)  # the 2-second dropout is bridged, not handed to the other face
        chosen, evidence = av.camera(self.report(rows), subject=(.2, .45))
        self.assertAlmostEqual(chosen[0][1], .2, delta=.01)
        self.assertEqual(evidence["chosen_by"], "manual subject point")

    def test_movement_is_eased_and_shot_changes_cut(self):
        moving = [[face(.3 + .4 * min(1, i / 10), .4)] for i in range(24)]
        path, _ = av.camera(self.report(moving))
        speeds = [abs(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(path, path[1:]) if b[0] > a[0]]
        self.assertLessEqual(max(speeds), av.SPEED + 1e-6)
        self.assertAlmostEqual(path[-1][1], .7, delta=av.DEAD + .001)
        shots = [[face(.35, .4)]] * 8 + [[face(.7, .4)]] * 8
        path, evidence = av.camera(self.report(shots))
        self.assertEqual(evidence["camera_cuts"], 1)
        self.assertEqual([p[0] for p in path if p[0] == 3.75], [3.75, 3.75])  # an instant cut between the samples
        self.assertEqual(av.at(path, 3.7)[0], .35)
        self.assertEqual(av.at(path, 3.8)[0], .7)

    def test_crop_keyframes_are_clip_relative_and_rotated(self):
        path = [(0, .3, .4), (10, .7, .4)]
        rows = av.crop_path(path, [1920, 1080], ae.Settings(), 5, 2)
        self.assertEqual(rows[0], [0, .5, .4])
        self.assertEqual(av.crop_path(path, [1920, 1080], ae.Settings(rotate=90), 5, 2)[0], [0, .6, .5])
        self.assertEqual(execution.follow(None), "")
        with self.assertRaises(ValueError):
            execution.follow([[2, .5, .5], [1, .5, .5]])

    @unittest.skipUnless(FFMPEG, "FFmpeg and ffprobe required")
    def test_follow_crop_keeps_an_off_centre_subject_in_a_vertical_frame(self):
        with tempfile.TemporaryDirectory() as folder:
            wide = Path(folder) / "wide.mp4"
            ffmpeg("-f", "lavfi", "-i", "color=c=black:s=640x360:r=30:d=2", "-vf", "drawbox=x=480:y=140:w=60:h=80:color=white:t=fill",
                   "-c:v", "libx264", "-pix_fmt", "yuv420p", wide)
            out = Path(folder) / "tall.mp4"
            crop = execution.follow([[0, (480 + 30) / 640, .5]])
            ffmpeg("-i", wide, "-vf", f"scale=202:360:force_original_aspect_ratio=increase,crop=202:360{crop}", "-frames:v", "5", out)
            centred = Path(folder) / "centre.mp4"
            ffmpeg("-i", wide, "-vf", "scale=202:360:force_original_aspect_ratio=increase,crop=202:360", "-frames:v", "5", centred)
            self.assertGreater(luma(out, 0, "40:60:81:150"), 200)  # the subject sits in the middle of the followed frame
            self.assertLess(luma(centred, 0, "40:60:81:150"), 30)  # a centred crop loses it


@unittest.skipUnless(FFMPEG, "FFmpeg and ffprobe required")
class CaptionMeasurementTests(unittest.TestCase):
    def clip(self, folder, y):
        # Changing white strokes on a dark outline band stand in for burned-in captions.
        boxes = ",".join([f"drawbox=x=40:y=ih*{y}:w=460:h=48:color=black:t=fill"] + [
            f"drawbox=x={52 + k * 18}:y=ih*{y}+8:w=8:h=32:color=white:t=fill:enable='lt(mod(t+{k % 4}*0.25,1),0.6)'"
            for k in range(24)])
        path = Path(folder) / f"text-{y}.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=540x960:r=30:d=6", "-vf", boxes or "null", "-c:v", "libx264", "-pix_fmt", "yuv420p", path)
        return path

    def test_lower_and_upper_text_are_measured_and_plain_footage_has_none(self):
        with tempfile.TemporaryDirectory() as folder:
            lower = av.caption_position(self.clip(folder, .76), 6)
            upper = av.caption_position(self.clip(folder, .1), 6)
            plain = Path(folder) / "plain.mp4"
            ffmpeg("-f", "lavfi", "-i", "testsrc2=s=540x960:r=30:d=6", "-c:v", "libx264", "-pix_fmt", "yuv420p", plain)
            none = av.caption_position(plain, 6)
        self.assertEqual(lower["position"], "lower")
        self.assertAlmostEqual(lower["top"], .76, delta=.03)
        self.assertEqual(upper["position"], "upper")
        self.assertEqual(none["position"], "none")

    def test_measured_position_beats_the_model_observation(self):
        report = {"references": {"a.mp4": {"cuts_per_minute": 10, "color": {"luma": 100, "saturation": 30, "spread": 120},
                                           "pauses": None, "captions": {"position": "upper", "top": .1, "bottom": .15,
                                                                        "frames_with_text": .8}}},
                  "observations": [{"captions": "lower"}]}
        params = auto_styles.compile_params(report)
        self.assertEqual((params.captions.position, params.captions.margin), ("upper", 192))


class MotionContextTests(unittest.TestCase):
    def setUp(self):
        self.analysis = {"duration": 12, "words": words("We grew sales 3 times this year because our dashboard shows sales live")}
        self.result = {"removed_words": [], "keeps": [(0, 12)], "output_seconds": 12}

    def test_broll_follows_words_suppresses_hidden_zooms_and_cards_count_numbers(self):
        edit = ae.Edit(motion=ae.Motion(emphasis=[3, 9], min_gap=1),
                       broll=[ae.Broll(file="dash.png", first=8, last=10, reason="shows the dashboard")])
        plan = am.events(edit, self.analysis, self.result)
        self.assertEqual(plan["cards"][0]["text"], "3 TIMES")
        self.assertEqual([round(z["start"], 2) for z in plan["zooms"]], [1.4])  # the dashboard zoom sits under B-roll
        self.assertEqual((plan["broll"][0]["start"], plan["broll"][0]["end"]), (4.0, 5.5))
        self.assertIn("source 8-10", plan["broll"][0]["reason"])
        cut = {"removed_words": [0, 1, 2], "keeps": [(1.5, 12)], "output_seconds": 10.5}
        self.assertEqual(am.events(edit, self.analysis, cut)["broll"][0]["start"], 2.5)  # moves with the cut
        gaps = [b["at"] - a["at"] for a, b in zip(plan["sounds"], plan["sounds"][1:])]
        self.assertTrue(all(g >= .35 for g in gaps))
        files, overlays, _, _ = am.layout(edit, plan)
        self.assertEqual(overlays[-1]["fit"], "cover")
        titled = edit.model_copy(update={"motion": edit.motion.model_copy(update={"heading": "Sales grew", "heading_seconds": 4.5})})
        self.assertEqual(am.events(titled, self.analysis, self.result)["broll"][0]["start"], 4.5)  # waits for the heading

    def test_emphasis_is_measured_with_evidence(self):
        self.analysis["words"][12]["db"] = -10  # "live" is louder than its phrase
        for w in self.analysis["words"][:12]:
            w["db"] = -20
        picked = am.suggest_emphasis(self.analysis, set())
        by_word = {row["word"]: row for row in picked}
        self.assertIn("3", by_word)
        self.assertIn("number", by_word["3"]["evidence"])
        self.assertIn("+10.0 dB above its phrase", by_word["live"]["evidence"])
        self.assertTrue(all(b["i"] != a["i"] for a, b in zip(picked, picked[1:])))
        starts = [self.analysis["words"][row["i"]]["start"] for row in picked]
        self.assertTrue(all(b - a >= 2.5 for a, b in zip(starts, starts[1:])))


class ModelDecisionTests(unittest.TestCase):
    def setUp(self):
        self.analysis = {"duration": 10, "silences": [], "suggestions": [],
                         "words": words("Hi everyone. Um this part is boring. Today I show three editing tricks that save hours.")}
        self.edit = ae.Edit(requirement="Fast Reels cut, uppercase captions, drop the boring part")

    def steps(self, *rows, summary=""):
        return auto_ai.Steps(steps=[auto_ai.Step(clause=c, action=a, quote=q, value=v) for c, a, q, v in rows], summary=summary)

    def test_free_wording_for_parts_fillers_and_protection(self):
        spoken = words("So we met the coach, and then Randy Johnson. Yeah so the event starts at noon. Um this part is boring.")
        rows = auto_ai.sentence_rows(spoken)
        ops = lambda text, n: [(o.action, o.first, o.last) for o in auto_ai.revision_rules(text, rows[n])]
        johnson = [w["i"] for w in spoken if w["word"].strip(" ,.").lower() in ("and", "then", "randy", "johnson")]
        self.assertEqual(ops("Take out the part about Randy Johnson", 0), [("cut", 5, 8)])  # only the phrase that names him
        self.assertEqual(johnson, [5, 6, 7, 8])
        self.assertEqual(ops("Remove the filler word at the start", 1), [("cut", 9, 10)])  # “Yeah so”
        self.assertEqual(ops("remove the filler", 2), [("cut", 16, 16)])  # “Um”
        self.assertEqual(ops("Protect this sentence from any cuts", 1), [("restore", rows[1]["first"], rows[1]["last"])])
        self.assertEqual(ops("Remove the filler word at the end", 0)[0][0], "unsupported")
        self.assertEqual(ops("Take out the part about pricing", 0), [])  # not said here: left to the model and its checks

    def test_a_marked_region_says_what_this_refers_to(self):
        result = ae.plan(self.analysis["words"], 10, [], [], self.edit)
        with_broll = self.edit.model_copy(update={"broll": [ae.Broll(file="dash.png", first=9, last=14, reason="x")]})
        never = patch.object(auto_ai, "ask", side_effect=AssertionError("the model is not needed"))
        with never:
            # over the captions (lower band of a 1080 x 1920 frame), “move this” moves the captions away
            moved = auto_ai.revise("p", self.edit, self.analysis, result, 4.0, "Move this", region=[.1, .75, .8, .1])
            # over B-roll, “remove this” removes the B-roll, not the sentence under it
            dropped = auto_ai.revise("p", with_broll, self.analysis, result, 4.0, "Remove this", region=[.2, .2, .5, .4])
        self.assertEqual(moved["changes"], ["Captions moved to the upper third"])
        self.assertEqual(moved["region_covers"], ["captions"])
        self.assertEqual(dropped["changes"], ["Removed B-roll dash.png"])
        self.assertEqual(ae.Edit.model_validate(dropped["edit"]).manual_cuts, [])
        self.assertEqual(ae.Edit.model_validate(dropped["edit"]).requests[-1].region, [.2, .2, .5, .4])
        # without a region the same words cut the target sentence
        with never:
            cut = auto_ai.revise("p", with_broll, self.analysis, result, 4.0, "Remove this")
        self.assertEqual(len(ae.Edit.model_validate(cut["edit"]).manual_cuts), 1)

    def test_a_marked_region_over_a_graphic_removes_moves_or_resizes_that_graphic(self):
        counter = {"component": {"kind": "counter", "end": 3}, "first": 9}
        edit = self.edit.model_copy(update={"motion": ae.Motion(graphics=[counter, {"component": {"kind": "stamp", "text": "OK"}, "first": 2}])})
        result = ae.plan(self.analysis["words"], 10, [], [], edit)
        # as placed by the plan: the counter (graphic 0) is on screen from 4 s in the lower middle
        result["motion"] = {"graphics": [{"index": 0, "component": {"kind": "counter"}, "start": 4.0, "seconds": 2.5, "box": [.15, .55, .7, .2]},
                                         {"index": 1, "component": {"kind": "stamp"}, "start": 1.0, "seconds": 2.0, "box": [.2, .1, .6, .2]}]}
        mark = [.3, .6, .3, .1]
        never = patch.object(auto_ai, "ask", side_effect=AssertionError("the model is not needed"))
        with never:
            removed = auto_ai.revise("p", edit, self.analysis, result, 4.5, "Remove this", region=mark)
            moved = auto_ai.revise("p", edit, self.analysis, result, 4.5, "Move this", region=mark)
            smaller = auto_ai.revise("p", edit, self.analysis, result, 4.5, "Make this smaller", region=mark)
            later = auto_ai.revise("p", edit, self.analysis, result, 8.0, "Remove this", region=mark)  # nothing on screen there
        self.assertEqual((removed["changes"], removed["region_covers"]), (["Removed counter graphic"], ["graphic counter"]))
        self.assertEqual([g.component.kind for g in ae.Edit.model_validate(removed["edit"]).motion.graphics], ["stamp"])
        self.assertEqual(ae.Edit.model_validate(removed["edit"]).manual_cuts, [])  # the sentence stays
        self.assertEqual(moved["changes"], ["Moved counter graphic to the upper part of the frame"])
        self.assertEqual(ae.Edit.model_validate(moved["edit"]).motion.graphics[0].box, [.15, .06, .7, .2])
        self.assertEqual(ae.Edit.model_validate(smaller["edit"]).motion.graphics[0].box, [.238, .575, .525, .15])  # 75% around its centre
        self.assertNotIn("Removed counter graphic", later["changes"])

    def test_requirement_steps_are_resolved_against_the_transcript_and_every_clause_is_reported(self):
        edit = self.edit.model_copy(update={"requirement": "Fast pace with yellow uppercase captions at the top. Remove the sentence "
                                            "about the boring part. Zoom on three. Add a glitch effect to the intro. Make it go viral."})
        answer = self.steps(("Remove the sentence about the boring part", "remove_sentence", "this part is boring", ""),
                            ("Zoom on three", "zoom", "three", ""),
                            ("Add a glitch effect to the intro", "effect", "Hi everyone", "glitch"),
                            ("Ten secret tricks", "heading", "", "Ten secret tricks"))
        with patch.object(auto_ai, "ask", return_value=(answer, "qwen3:4b")):
            out = auto_ai.direct("p", edit, self.analysis, set())
        result = ae.Edit.model_validate(out["edit"])
        c = result.settings.captions
        self.assertEqual((result.settings.pause_threshold, c.position, c.uppercase, c.color), (.35, "upper", True, "#FFD400"))
        self.assertEqual((result.manual_cuts[0].start, result.manual_cuts[0].end),
                         (self.analysis["words"][2]["start"], self.analysis["words"][6]["end"]))  # "Um this part is boring."
        self.assertEqual(result.motion.emphasis, [10])  # "three"
        status = {row["clause"]: row["status"] for row in out["coverage"]}
        self.assertEqual(status["Add a glitch effect to the intro"], "rejected")  # unsupported effect, said so
        self.assertEqual(status["Make it go viral"], "not interpreted")  # never silently ignored
        self.assertTrue(any("not words from the requirement" in row for row in out["rejected"]))  # the invented heading
        self.assertEqual(result.motion.heading, "")
        self.assertLess(out["output_seconds"][1], out["output_seconds"][0])

    def test_rules_beat_the_model_and_timestamps_cut_whole_words(self):
        edit = self.edit.model_copy(update={"requirement": "Relaxed natural pacing; remove the footage between 1.2s and 0:03.3"})
        with patch.object(auto_ai, "ask", return_value=(self.steps(), "qwen3:4b")):
            out = auto_ai.direct("p", edit, self.analysis, set())
        result = ae.Edit.model_validate(out["edit"])
        self.assertEqual(result.settings.pause_threshold, .8)
        cut = result.manual_cuts[0]
        # 1.2 s falls inside "this" (1.5-1.9 is mostly inside the range; 1.0-1.4 "Um" is mostly outside) -> whole words only
        self.assertEqual((cut.start, cut.end), (1.4, 3.4))
        self.assertTrue(any("times in the original footage" in row for row in out["operations"]))
        with patch.object(auto_ai, "ask", return_value=(self.steps(), "qwen3:4b")):
            late = auto_ai.direct("p", edit.model_copy(update={"requirement": "Cut 0:20 to 0:30"}), self.analysis, set())
        self.assertEqual(late["edit"]["manual_cuts"], [])
        self.assertTrue(any("outside the footage" in row for row in late["rejected"]))

    def test_plain_wording_and_the_clause_topic_outrank_the_model(self):
        self.assertEqual(auto_ai.rules("Show the ship photo when ship tours are mentioned and zoom on misinformation"),
                         [("broll", {"quote": "ship tours", "value": "", "asset": "ship", "screenshot": False}),
                          ("emphasis", {"quote": "misinformation"})])
        self.assertEqual(auto_ai.topic("Keep the sentence where they required statistics"), "they required statistics")
        # the model quotes the numbered listing and the clause copy; the clause topic still finds the sentence
        steps = auto_ai.Steps(summary="", steps=[auto_ai.Step(clause="Remove the sentence about the boring part", action="remove_sentence",
                                                              quote="S0 [0.0-1.0s]: Hi everyone.", value="")])
        edit = self.edit.model_copy(update={"requirement": "Remove the sentence about the boring part"})
        with patch.object(auto_ai, "ask", return_value=(steps, "qwen3:4b")):
            out = auto_ai.direct("p", edit, self.analysis, set())
        cut = out["edit"]["manual_cuts"][0]
        self.assertEqual((cut["start"], cut["end"]), (self.analysis["words"][2]["start"], self.analysis["words"][6]["end"]))
        # a clause the model skipped is asked about once more, then reported as not interpreted
        none = auto_ai.Steps(summary="", steps=[])
        with patch.object(auto_ai, "ask", return_value=(none, "qwen3:4b")) as asked:
            out = auto_ai.direct("p", edit.model_copy(update={"requirement": "Make it feel warmer"}), self.analysis, set())
        self.assertEqual((asked.call_count, out["coverage"][0]["status"]), (2, "not interpreted"))

    def test_every_wish_in_a_clause_is_carried_out_or_reported(self):
        none = auto_ai.Steps(summary="", steps=[])
        with patch.object(auto_ai, "ask", return_value=(none, "qwen3:4b")):
            named = auto_ai.direct("p", self.edit.model_copy(update={"requirement": "Relaxed pace and a heading from the first sentence"}),
                                   self.analysis, set())
            missing = auto_ai.direct("p", self.edit.model_copy(update={"requirement": "Fast pace with a strong hook"}), self.analysis, set())
            styled = auto_ai.direct("p", self.edit.model_copy(update={"requirement": "Tight cut with uppercase captions"}), self.analysis, set())
        self.assertEqual(styled["coverage"][0]["status"], "applied")  # "tight cut" is pacing, not a removal
        self.assertEqual((named["edit"]["motion"]["heading"], named["coverage"][0]["status"]), ("Hi everyone.", "applied"))
        self.assertEqual(missing["coverage"][0]["status"], "partly applied")
        self.assertTrue(any("heading: asked for here but no step carried it out" in row for row in missing["rejected"]))

    def test_ambiguous_or_missing_sentences_are_rejected_not_guessed(self):
        rows = auto_ai.sentence_rows(words("Captions help. Add captions now. Thanks for watching."))
        self.assertIsNone(auto_ai.find_sentence("captions", rows)[0])
        self.assertIn("matches 2 sentences", auto_ai.find_sentence("captions", rows)[1])
        self.assertEqual(auto_ai.find_sentence("add captions", rows)[0]["n"], 1)
        self.assertIn("no sentence", auto_ai.find_sentence("pricing table", rows)[1])
        self.assertEqual(auto_ai.times("from 1:05 to 70.5 seconds, 3 tips"), [65.0, 70.5])

    def test_revision_only_touches_words_near_the_timestamp_and_is_recorded(self):
        result = ae.plan(self.analysis["words"], 10, [], [], self.edit)
        with patch.object(auto_ai, "ask", return_value=(auto_ai.Intent(action="cut", words="this part is boring"), "qwen3:4b")) as ask:
            out = auto_ai.revise("p", self.edit, self.analysis, result, 1.5, "drop the boring bit and move the captions up")
        self.assertEqual(ask.call_count, 1)  # the caption part is read from the wording
        edit = ae.Edit.model_validate(out["edit"])
        self.assertEqual(len(edit.manual_cuts), 1)
        self.assertEqual(edit.requests[-1].instruction, "drop the boring bit and move the captions up")
        self.assertIn("Captions moved to the upper third", out["changes"])
        with patch.object(auto_ai, "ask", return_value=(auto_ai.Intent(action="emphasize", words="boring"), "qwen3:4b")):
            out = auto_ai.revise("p", self.edit, self.analysis, result, 1.5, "drop the boring bit")
        self.assertEqual(out["edit"]["motion"]["emphasis"], [])  # not asked for
        self.assertTrue(any("does not ask to emphasize" in row for row in out["rejected"]))
        with patch.object(auto_ai, "ask", return_value=(auto_ai.Intent(action="cut", words="Hi everyone"), "qwen3:4b")):
            out = auto_ai.revise("p", self.edit, self.analysis, result, 9.5, "cut the greeting")
        self.assertEqual(ae.Edit.model_validate(out["edit"]).manual_cuts, [])
        self.assertTrue(any("not in this sentence" in row for row in out["rejected"]))

    def test_revision_by_quote_or_source_time_targets_one_sentence(self):
        result = ae.plan(self.analysis["words"], 10, [], [], self.edit)
        whole = (auto_ai.Intent(action="cut", words=""), "qwen3:4b")
        with patch.object(auto_ai, "ask", return_value=whole):
            out = auto_ai.revise("p", self.edit, self.analysis, result, None, "lose it", quote="editing tricks that save hours")
        cut = ae.Edit.model_validate(out["edit"]).manual_cuts[0]
        self.assertEqual((cut.start, cut.end), (self.analysis["words"][7]["start"], self.analysis["words"][15]["end"]))
        self.assertEqual(out["target"]["first"], 7)
        with patch.object(auto_ai, "ask", return_value=whole):
            out = auto_ai.revise("p", self.edit, self.analysis, result, .2, "lose it", timeline="source")
        cut = ae.Edit.model_validate(out["edit"]).manual_cuts[0]
        self.assertEqual((cut.start, cut.end), (0, self.analysis["words"][1]["end"]))  # only "Hi everyone."
        with self.assertRaises(ValueError):
            auto_ai.revise("p", self.edit, self.analysis, result, None, "cut it", quote="pricing table")

    def test_named_words_must_be_in_the_target_sentence_and_unambiguous(self):
        row = auto_ai.sentence_rows(words("And so and then we start. Next one."))[0]
        ops = lambda intent, text: [(o.action, o.first, o.last) for o in auto_ai.intent_ops(intent, row, text)]
        self.assertEqual(ops(auto_ai.Intent(action="cut", words="and"), "lose the repeated and"), [("cut", 2, 2)])
        self.assertEqual(ops(auto_ai.Intent(action="cut", words="and"), "lose the and")[0][0], "unsupported")  # which one?
        self.assertEqual(ops(auto_ai.Intent(action="emphasize", words="start"), "zoom on start"), [("emphasize", 5, 5)])
        self.assertEqual(ops(auto_ai.Intent(action="cut", words="Next one"), "cut next one")[0][0], "unsupported")
        self.assertEqual(ops(auto_ai.Intent(action="cut", words=""), "trim the well at the start")[0][0], "unsupported")  # not widened
        self.assertEqual(ops(auto_ai.Intent(action="cut", words=""), "lose this line"), [("cut", 0, 5)])
        self.assertEqual(ops(auto_ai.Intent(action="cut", words="And so and then we start."), "trim the so")[0][0], "unsupported")
        self.assertEqual(auto_ai.asks("Don't let this line get cut"), {"restore"})
        self.assertIn("cut", auto_ai.asks("This line isn't needed"))

    def test_free_wording_is_read_as_one_action_a_question_or_unsupported(self):
        row = auto_ai.sentence_rows(words("Yeah so we and and ship tours. Next one."))[0]
        rule = lambda text: [(o.action, o.first, o.last, o.value) for o in auto_ai.revision_rules(text, row)]
        self.assertEqual(auto_ai.asks("Scrap this, we don't need it"), {"cut"})
        self.assertEqual(auto_ai.asks("Hold on to this, don't trim it"), {"restore"})
        self.assertEqual(auto_ai.asks("Undo the cut here"), {"restore"})
        self.assertEqual(auto_ai.asks("Spotlight the ship tours"), {"emphasize"})
        self.assertEqual(rule("Scrap this, we don't need it"), [("cut", 0, 6, "")])  # no words named: the whole sentence
        self.assertEqual(rule("Make sure this stays in"), [("restore", 0, 6, "")])
        self.assertEqual(rule("Get rid of the doubled and"), [("cut", 4, 4, "")])  # the second of “and and”
        self.assertEqual(rule("Trim the yeah so at the beginning"), [("cut", 0, 1, "")])
        self.assertEqual(rule("Spotlight ship tours"), [("emphasize", 5, 6, "")])  # the phrase, once
        self.assertEqual(rule("Use this as the title"), [("heading", 0, 0, "Yeah so we and and ship tours")])
        self.assertEqual(rule("Get rid of the ship tours"), [])  # words named: the model finds them
        self.assertEqual(auto_ai.unanswerable("Add background music", row)[0], "unsupported")
        self.assertEqual(auto_ai.unanswerable("Make the text bigger", row)[0], "unsupported")  # captions, but no place
        self.assertEqual(auto_ai.unanswerable("Make it better", row)[0], "clarify")
        self.assertEqual(auto_ai.unanswerable("Could be tighter maybe?", row)[0], "clarify")  # shorter, but which words?
        self.assertIsNone(auto_ai.unanswerable("Trim the yeah", row))
        result = ae.plan(self.analysis["words"], 10, [], [], self.edit)
        with patch.object(auto_ai, "ask", side_effect=AssertionError("the model is not asked")):
            vague = auto_ai.revise("p", self.edit, self.analysis, result, 1.5, "Do something with this")
            music = auto_ai.revise("p", self.edit, self.analysis, result, 1.5, "Slow this part down")
        self.assertEqual((vague["changes"], vague["rejected"], vague["edit"]), ([], [], self.edit.model_dump() | {"requests": vague["edit"]["requests"]}))
        self.assertIn("A revision can", vague["clarify"])
        self.assertTrue(music["rejected"][0] == "Not supported yet: a revision cannot do this (speed changes)" and not music["clarify"])
        self.assertEqual(auto_ai.request_parts("drop the boring bit and move the captions up, then zoom on sales"),
                         ["drop the boring bit", "move the captions up", "zoom on sales"])

    def test_plain_wording_is_resolved_without_the_model(self):
        result = ae.plan(self.analysis["words"], 10, [], [], self.edit)
        with patch.object(auto_ai, "ask", side_effect=AssertionError("model called")):
            cut = auto_ai.revise("p", self.edit, self.analysis, result, 1.5, "Cut this sentence.")
            top = auto_ai.revise("p", self.edit, self.analysis, result, 1.5, "Move the captions to the top")
        self.assertEqual((cut["model"], cut["target"]["first"]), ("rules", 2))
        self.assertEqual(cut["edit"]["manual_cuts"][0]["end"], self.analysis["words"][6]["end"])
        self.assertEqual(top["edit"]["settings"]["captions"]["position"], "upper")
        row = auto_ai.sentence_rows(self.analysis["words"])[1]
        self.assertEqual(auto_ai.revision_rules("Cut only the word boring", row), [auto_ai.Op(action="cut", first=6, last=6, value="")])
        self.assertEqual(auto_ai.revision_rules("Cut only the word pricing", row), [])  # not in the sentence: the model is asked
        self.assertEqual(auto_ai.revision_rules("Make this part punchier", row), [])
        self.assertEqual(auto_ai.revision_rules("Emphasize the boring part here", row), [auto_ai.Op(action="emphasize", first=i, last=i, value="") for i in (4, 6)])
        self.assertEqual(auto_ai.revision_rules("Emphasize the pricing", row), [])  # not said in this sentence: the model is asked

    def test_model_operations_must_follow_the_request(self):
        result = ae.plan(self.analysis["words"], 10, [], [], self.edit)
        answers = [(auto_ai.Intent(action="cut", words="boring"), "qwen3:4b"), (auto_ai.Intent(action="emphasize", words="boring"), "qwen3:4b")]
        with patch.object(auto_ai, "ask", side_effect=answers):
            out = auto_ai.revise("p", self.edit, self.analysis, result, 1.5, "protect the boring bit from the trim and make boring pop")
        # a cut does not follow “protect … from the trim”; the emphasis does follow “make boring pop”
        self.assertEqual((out["edit"]["manual_cuts"], out["edit"]["motion"]["emphasis"]), ([], [6]))
        self.assertTrue(any("does not ask to cut" in row for row in out["rejected"]))

    def test_a_pause_inside_a_sentence_does_not_split_it(self):
        spoken = words("Third, add captions now. Done.")
        spoken[1]["start"] += .5
        self.assertEqual([len(g) for g in auto_ai.sentences(spoken)], [4, 1])

    def test_output_time_maps_back_to_source(self):
        self.assertEqual(auto_ai.source_time([[0, 2], [5, 8]], 3), 6)
        self.assertEqual(auto_ai.source_time([[0, 2], [5, 8]], 1), 1)


class BrollTests(unittest.TestCase):
    def test_keyword_matching_and_validation(self):
        phrases = [{"n": 0, "first": 0, "last": 3, "start": 0, "end": 2, "text": "Hello there friends"},
                   {"n": 1, "first": 4, "last": 9, "start": 2.2, "end": 5, "text": "our sales dashboard updates live"},
                   {"n": 2, "first": 10, "last": 12, "start": 5.2, "end": 5.6, "text": "dashboard again"}]
        items = [{"file": "dash.png", "kind": "image", "description": "A sales dashboard with charts", "label": "provenance", "provenance": {"x": 1}},
                 {"file": "beach.mp4", "kind": "video", "description": "Waves on sand", "label": "editor", "provenance": None}]
        pairs, review = auto_broll.keyword_pairs(phrases, items)
        self.assertEqual(pairs[0][:2], (1, 0))
        chosen, rejected = auto_broll.validate(pairs + [(2, 1, "x"), (7, 0, "x")], phrases, items)
        self.assertEqual([(row["n"], row["file"], row["fit"]) for row in chosen], [(1, "dash.png", "contain")])
        self.assertTrue(any("not in the lists" in row for row in rejected))
        self.assertTrue(any("too short" in row or "repeats" in row for row in rejected))
        self.assertTrue(all("heading" not in row for row in rejected))


class BrollModelTests(unittest.TestCase):
    @staticmethod
    def fake_vectors(project, texts, kind):
        """Stand-in for nomic embeddings: a shared baseline plus one axis per topic, so related texts score near 1."""
        topics = [{"sales", "dashboard", "revenue", "numbers"}, {"seaside", "waves", "sand", "holiday"}]
        out = []
        for text in texts:
            said = set(re.findall(r"[a-z]+", text.lower()))
            v = [1.0] + [1.2 * len(said & t) for t in topics]
            norm = sum(x * x for x in v) ** .5
            out.append([x / norm for x in v])
        return out, {"model": "nomic-embed-text:v1.5", "embedded": len(texts), "cached": 0, "seconds": 0}

    def test_hybrid_retrieval_places_clear_matches_and_lists_ambiguous_ones(self):
        analysis = {"words": words("Our sales dashboard shows revenue live. Then we went to the seaside for a holiday. "
                                   "Other people help. Thanks for coming along today.")}
        items = [{"file": "dash.png", "kind": "image", "description": "Sales dashboard with revenue charts", "label": "editor", "provenance": None},
                 {"file": "dash-copy.png", "kind": "image", "description": "Sales dashboard with revenue charts", "label": "editor", "provenance": None},
                 {"file": "waves.png", "kind": "image", "description": "Waves on sand at the seaside", "label": "inferred by gemma3:4b",
                  "provenance": None}]
        with patch.object(auto_broll, "library", return_value=items), patch.object(auto_broll, "vectors", side_effect=self.fake_vectors), \
                patch.object(auto_broll, "EXPAND", False):
            broll, report = auto_broll.match("p", ae.Edit(), analysis, {"removed_words": []}, True, "hybrid")
            loose, _ = auto_broll.match("p", ae.Edit(), analysis, {"removed_words": []}, True, "embedding")
        self.assertEqual([b.file for b in broll], ["waves.png"])  # a clear match is placed
        self.assertIn("similarity", broll[0].reason)
        self.assertIn("ahead of the next asset", broll[0].reason)
        # two identical candidates are too close to call, so hybrid only lists them; similarity alone would insert one
        self.assertEqual({r["file"] for r in report["review"]} & {"dash.png", "dash-copy.png"}, {"dash.png", "dash-copy.png"})
        self.assertIn("dash", " ".join(b.file for b in loose))
        self.assertEqual(report["method"], "hybrid")
        self.assertTrue(all(a["confidence"] <= 1 for row in report["placements"] for a in row["alternatives"]))
        self.assertEqual(auto_broll.document({"file": "IMG_2034.jpg", "description": "A ship", "tags": ["navy"]}), "A ship Tags: navy.")
        self.assertIn("File: high school.", auto_broll.document({"file": "high-school.jpg", "description": "A building"}))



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
        self.url = "/api/projects/talk/auto-editor"

    def test_operations_and_screenshot_guards(self):
        self.assertTrue({"auto-track", "auto-snapshots", "capture-screenshot"} <= set(self.client.get("/api/operations").json()))
        shot = {"url": "https://127.0.0.1/admin", "kind": "website", "rights": "own", "platform_terms": True}
        self.assertEqual(self.client.post("/api/projects/talk/screenshots", json=shot).status_code, 400)
        self.assertIn("terms", self.client.post("/api/projects/talk/screenshots", json=shot | {"url": "https://example.com/",
                                                                                              "platform_terms": False}).text)
        with patch.object(local_engines, "public_url", return_value="example.com"):
            github = self.client.post("/api/projects/talk/screenshots", json=shot | {"url": "https://example.com/", "kind": "github"})
            self.assertIn("github.com", github.text)
            queued = self.client.post("/api/projects/talk/screenshots", json=shot | {"url": "https://example.com/"})
        self.assertEqual(queued.status_code, 201, queued.text)
        self.assertEqual(queued.json()["spec"]["params"]["width"], 1280)

    @unittest.skipUnless(FFMPEG, "FFmpeg and ffprobe required")
    def test_broll_library_matching_and_keyframe_snapshots(self):
        source = self.project / "source"
        ffmpeg("-f", "lavfi", "-i", "color=c=0x204060:size=320x568:rate=30:duration=8", "-f", "lavfi", "-i", "sine=duration=8",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", source / "talk.mp4")
        ffmpeg("-f", "lavfi", "-i", "color=c=white:size=640x400", "-frames:v", "1", source / "dashboard.png")
        (source / "motion-card-x.webm").write_bytes(b"")  # generated assets are not B-roll
        spoken = words("Welcome back everyone. Our new sales dashboard shows revenue live. Thanks for watching today", step=.55)
        report = {"version": 1, "source": "talk.mp4", "source_sha256": ae.production.digest(source / "talk.mp4"), "duration": 8.0,
                  "orientation": {"display": [320, 568]}, "engine": {}, "silences": [], "words": spoken, "suggestions": []}
        (self.project / "exports" / "analysis.json").write_text(json.dumps(report), encoding="utf-8")
        edit = ae.Edit(source="talk.mp4", analysis="analysis.json", settings=ae.Settings(width=320, height=568),
                       motion=ae.Motion(cards=False, sfx=False, master=False))
        saved = self.client.put(self.url, json={"revision": 0, "edit": edit.model_dump()}).json()
        library = self.client.get(self.url + "/broll").json()
        self.assertEqual([row["file"] for row in library], ["dashboard.png"])
        self.assertIn("first", self.client.post(self.url + "/broll/match", json={"revision": 1, "model": False}).text)
        self.client.post(self.url + "/broll/describe", json={"file": "dashboard.png", "description": "Sales dashboard with revenue charts"})
        proposal = self.client.post(self.url + "/broll/match", json={"revision": 1, "model": False}).json()
        self.assertEqual(proposal["placements"][0]["file"], "dashboard.png")
        self.assertIn("shared words: dashb", proposal["placements"][0]["reason"])
        saved = self.client.put(self.url, json={"revision": 1, "edit": proposal["edit"]}).json()
        compared = self.client.get(self.url + "/history/compare", params={"a": 1, "b": 2}).json()
        self.assertEqual([row["n"] for row in compared["sentences"]], [1])  # only the sentence under the new B-roll changed
        self.assertEqual(compared["unchanged_sentences"], 2)
        planned = self.client.post(self.url + "/plan", json=saved).json()
        timeline = studio_api.Timeline.model_validate(planned["timeline"])
        self.assertEqual(timeline.overlays[0].file, "dashboard.png")
        start = timeline.overlays[0].offset
        queued = self.client.post(self.url + "/snapshots", json={"revision": 2, "output": "snaps.json"}).json()
        params = queued["spec"]["params"]
        self.assertTrue(any("B-roll" in row["reason"] for row in params["keyframes"]))
        self.assertEqual(params["prefix"], "snaps")
        av.snapshots("talk", params, self.project / "exports" / "v8-stage-temporary.json", lambda *a: None)
        (self.project / "exports" / "v8-stage-temporary.json").rename(self.project / "exports" / "snaps.json")
        served = self.client.get("/api/projects/talk/files/exports/snaps-01.jpg")
        self.assertEqual((served.status_code, served.headers["content-type"]), (200, "image/jpeg"))
        snaps = json.loads((self.project / "exports" / "snaps.json").read_text(encoding="utf-8"))
        self.assertFalse((self.project / "exports" / "snaps-draft.mp4").exists())
        broll = next(row for row in snaps["frames"] if "B-roll" in row["reason"])
        image = self.project / "exports" / broll["file"]
        self.assertTrue(image.is_file())
        self.assertGreater(luma(image, 0, "iw/2:ih/8:iw/4:ih/2"), 200)  # the white dashboard covers the frame
        self.assertLess(luma(self.project / "exports" / snaps["frames"][0]["file"], 0, "iw/2:ih/8:iw/4:ih/2"), 120)
        self.assertGreater(start, 1)
        around = self.client.post(self.url + "/snapshots", json={"revision": 2, "output": "near.json", "around": 4}).json()["spec"]["params"]
        self.assertEqual(around["window"], [30, 210])
        self.assertTrue(all(1 <= row["t"] <= 7 for row in around["keyframes"]))
        self.assertTrue(any(row["reason"] == "Revised moment" for row in around["keyframes"]))
        av.snapshots("talk", around, self.project / "exports" / "v8-stage-near.json", lambda *a: None)
        near = json.loads((self.project / "exports" / "v8-stage-near.json").read_text(encoding="utf-8"))
        moment = next(row for row in near["frames"] if row["reason"] == "Revised moment")
        self.assertTrue((self.project / "exports" / moment["file"]).is_file())

    def test_history_undo_and_rollback_keep_every_revision(self):
        first = self.client.put(self.url, json={"revision": 0, "edit": ae.Edit(requirement="one").model_dump()}).json()
        second = self.client.put(self.url, json={"revision": 1, "edit": ae.Edit(requirement="two", motion=ae.Motion(heading="Hi")).model_dump()}).json()
        history = self.client.get(self.url + "/history").json()
        self.assertEqual([row["revision"] for row in history], [2, 1])
        self.assertIn("heading: “” → “Hi”", history[0]["changes"])
        undone = self.client.post(self.url + "/rollback", json={"revision": 2, "to": 1}).json()
        self.assertEqual((undone["revision"], undone["restored_from"], undone["edit"]["requirement"]), (3, 1, "one"))
        self.assertEqual(self.client.post(self.url + "/rollback", json={"revision": 2, "to": 1}).status_code, 409)
        self.assertEqual(self.client.post(self.url + "/rollback", json={"revision": 3, "to": 3}).status_code, 400)
        redo = self.client.post(self.url + "/rollback", json={"revision": 3, "to": 2}).json()
        self.assertEqual(redo["edit"]["motion"]["heading"], "Hi")
        self.assertEqual(len(self.client.get(self.url + "/history").json()), 4)
        self.assertEqual((first["revision"], second["revision"]), (1, 2))

    @unittest.skipUnless(FFMPEG, "FFmpeg and ffprobe required")
    def test_contain_fit_centres_a_screenshot_and_tracked_anchor_renders(self):
        source = self.project / "source"
        ffmpeg("-f", "lavfi", "-i", "color=c=black:size=320x568:rate=30:duration=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", source / "bg.mp4")
        ffmpeg("-f", "lavfi", "-i", "color=c=white:size=640x400", "-frames:v", "1", source / "shot.png")
        manifest = {"width": 320, "height": 568, "fps": 30, "clips": [{"file": "bg.mp4", "start": 0, "duration": 3}],
                    "overlays": [{"file": "shot.png", "x": 0, "y": 0, "width": 320, "height": 568, "offset": 0, "duration": 3, "fit": "contain"},
                                 # an odd-sized logo box (a brand watermark at 14 % of 1080) used to fail the contain pad
                                 {"file": "shot.png", "x": 11, "y": 400, "width": 151, "height": 151, "offset": 0, "duration": 3, "fit": "contain"}],
                    "zoom": {"anchor_x": .5, "anchor_y": .5, "events": [{"start": 1, "end": 2, "scale": 1.2, "anchor_x": .9, "anchor_y": .2}]}}
        execution.timeline("talk", manifest, "contain.mp4")
        out = self.project / "exports" / "contain.mp4"
        self.assertGreater(luma(out, .5, "100:60:110:254"), 200)  # centred band is the white screenshot
        self.assertLess(luma(out, .5, "100:60:110:10"), 40)  # above it the transparent padding shows the black clip


class JobTests(unittest.TestCase):
    def test_new_operations_are_dispatched(self):
        for name in ("auto-track", "auto-snapshots", "capture-screenshot"):
            self.assertIn(name, studio_jobs.SUFFIXES)
            self.assertEqual(studio_jobs.TOOLS[name], ("ffmpeg", "ffprobe"))


if __name__ == "__main__":
    unittest.main()
