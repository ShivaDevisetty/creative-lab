import shutil, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import auto_editor as ae  # noqa: E402
import auto_motion as am  # noqa: E402
import beats  # noqa: E402

FFMPEG = shutil.which("ffmpeg")


def grid(bpm, seconds=20, offset=0., confidence=.9):
    return {"bpm": bpm, "confidence": confidence, "beats": [[round(offset + k * 60 / bpm, 3), 1.] for k in range(int(seconds * bpm / 60))]}


class AlignTests(unittest.TestCase):
    words = [{"i": 0, "word": " one", "start": .1, "end": .5}, {"i": 1, "word": " two", "start": .6, "end": 1.0},
             {"i": 2, "word": " three", "start": 2.5, "end": 2.9}, {"i": 3, "word": " four", "start": 3.0, "end": 3.4}]

    def result(self):
        return {"keeps": [[0.0, 1.1], [2.4, 3.6]], "removed_words": [], "output_seconds": 2.3}

    def test_a_cut_moves_into_its_pause_onto_the_beat_without_clipping(self):
        edit = ae.Edit(motion=ae.Motion(beat_sync=True, music="bed.wav"))
        result = self.result()
        report = ae.align_cuts(result, self.words, grid(50), edit)  # beats every 1.2 s: the cut at 1.1 s moves to 1.2 s
        self.assertEqual(report["aligned"], 1)
        self.assertAlmostEqual(result["keeps"][0][1], 1.2, places=3)
        self.assertLess(result["keeps"][0][1], self.words[2]["start"])  # still inside the pause
        self.assertAlmostEqual(result["output_seconds"], 2.4, places=3)

    def test_a_beat_that_would_clip_a_word_or_low_confidence_moves_nothing(self):
        edit = ae.Edit(motion=ae.Motion(beat_sync=True, music="bed.wav"))
        result = self.result()
        ae.align_cuts(result, self.words, grid(60, offset=.98), edit)  # beat at 0.98 s would cut "two" (ends 1.0 + 0.04)
        self.assertEqual(result["keeps"][0][1], 1.1)
        result = self.result()
        report = ae.align_cuts(result, self.words, grid(50, confidence=.2), edit)
        self.assertEqual((report["aligned"], result["keeps"][0][1]), (0, 1.1))
        self.assertIn("below", report["note"])

    def test_effects_and_their_cues_start_on_the_nearest_beat(self):
        plan = {"total": 10, "zooms": [{"start": 2.1, "end": 3.0, "reason": "Keyword"}],
                "cards": [{"start": 7.32, "reason": "Card"}, {"start": 8.7, "reason": "Card"}],
                "broll": [], "graphics": [{"start": 4.0, "seconds": 2, "reason": "Graphic"}], "sounds": [{"at": 2.1}, {"at": 6.6}]}
        moved = am.on_beat(plan, grid(120), .35)  # beats every 0.5 s
        self.assertEqual(moved, 2)  # the graphic already sits on a beat
        # 7.32 s: the beat before is 0.32 s early and the one after 0.18 s late, so it stays; 8.7 s starts 0.2 s early on 8.5 s
        self.assertEqual([row["start"] for row in plan["cards"]], [7.32, 8.5])
        self.assertEqual((plan["zooms"][0]["start"], plan["zooms"][0]["end"]), (2.0, 2.9))
        self.assertIn("on the beat (-0.10 s)", plan["zooms"][0]["reason"])
        self.assertEqual([row["at"] for row in plan["sounds"]], [2.0, 6.5])


@unittest.skipUnless(FFMPEG, "FFmpeg required")
class TrackerTests(unittest.TestCase):
    def test_a_drum_bed_is_tracked_and_noise_has_no_pulse(self):
        import eval_beats
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "bed.wav"
            reference = eval_beats.bed(path, 120, .2, seconds=12, snare=True)
            out = beats.track(path)
            self.assertAlmostEqual(out["bpm"], 120, delta=2)
            self.assertGreaterEqual(out["confidence"], beats.SNAP_CONFIDENCE)
            self.assertGreaterEqual(eval_beats.f_measure([t for t, _ in out["beats"]], reference), .9)
            noise = Path(work) / "noise.wav"
            beats.subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "anoisesrc=d=12:c=pink:a=0.4", str(noise)], check=True)
            self.assertLess(beats.track(noise)["confidence"], beats.SNAP_CONFIDENCE)


if __name__ == "__main__":
    unittest.main()
