import random
import statistics
import unittest

from pydantic import ValidationError

import presenter


def frames(n=60, top=.1, head=.3, x=.6, gap=None, jitter=0):
    rows, noise = [], random.Random(1)
    for i in range(n):
        seen = not (gap and gap[0] <= i < gap[1])
        rows.append({"t": i / 30, "coverage": .3 if seen else 0, "box": [.3, top, .5, 1 - top] if seen else None,
                     "head": {"x": x + noise.uniform(-jitter, jitter), "top": top, "height": head, "neck": True} if seen else None})
    return rows


class CropTests(unittest.TestCase):
    def test_shot_sizes_follow_the_measured_head(self):
        aspect = (9 / 16) / (16 / 9)
        close, limited = presenter.rect("close", .6, .1, .2, 1, aspect)
        self.assertFalse(limited)
        self.assertAlmostEqual(close[3], .5)            # 2.5 head heights
        self.assertAlmostEqual(close[1], .1 - .2 * .3)  # headroom above the head
        self.assertAlmostEqual(close[0] + close[2] / 2, .6, places=3)
        medium, _ = presenter.rect("medium", .6, .1, .2, 1, aspect)
        self.assertGreater(medium[3], close[3])

    def test_a_shot_larger_than_the_frame_keeps_the_head_in_view(self):
        aspect = (4 / 5) / (9 / 16)  # wider canvas than the source: width-limited
        full, limited = presenter.rect("full", .8, .17, .15, 1, aspect)
        self.assertTrue(limited)
        self.assertAlmostEqual(full[2], 1, places=3)
        self.assertLessEqual(full[1], .17)               # top of the head inside the crop
        self.assertTrue(all(0 <= v <= 1 for v in full))

    def test_custom_crop_expands_to_the_canvas_aspect_and_stays_inside(self):
        crop, _ = presenter.rect("custom", 0, 0, 0, 0, 1.0, box=(.9, .1, .3, .2))
        self.assertAlmostEqual(crop[2], crop[3])
        self.assertLessEqual(crop[0] + crop[2], 1.0001)

    def test_plan_smooths_jitter_eases_transitions_and_maps_coordinates(self):
        shots = [{"at": 0, "shot": "medium"}, {"at": 1, "shot": "close"}]
        raw = frames(jitter=.02)
        plan = presenter.crop_plan(raw, 30, (1920, 1080), "9:16", shots, .5, step=1 / 30)
        xs = [row[1] + row[3] / 2 for row in plan["variants"]["close"]]
        before = statistics.pstdev(f["head"]["x"] for f in raw)
        self.assertLess(statistics.pstdev(xs), before / 4)  # head jitter mostly removed by median + mean
        seq = {round(row[0], 2): row[4] for row in plan["sequence"]}
        medium, close = plan["bounds"]["medium"]["median"][3], plan["bounds"]["close"]["median"][3]
        self.assertAlmostEqual(seq[.9], medium, places=3)
        self.assertTrue(close < seq[1.2] < medium)        # mid-transition
        self.assertAlmostEqual(seq[1.6], close, places=3)
        self.assertIn("source_xy - [x, y]", plan["mapping"])
        self.assertEqual(plan["canvas"], [720, 1280])

    def test_frames_before_the_first_detection_hold_the_first_measurement(self):
        plan = presenter.crop_plan(frames(gap=(0, 10)), 30, (1920, 1080), "1:1", [{"at": 0, "shot": "close"}], 0)
        self.assertEqual(plan["variants"]["close"][0][1:], plan["variants"]["close"][-1][1:])
        with self.assertRaises(ValueError):
            presenter.crop_plan(frames(gap=(0, 60)), 30, (1920, 1080), "1:1", [{"at": 0, "shot": "close"}], 0)

    def test_piecewise_expression_is_linear_between_keyframes(self):
        expr = presenter.piecewise([[0, .1], [1, .3]], 1, 100)
        self.assertEqual(expr, "if(lt(it,1.000),10.00+(20.00)*(it-0.000)/1.000,30.00)")


class RequestTests(unittest.TestCase):
    def test_requests_validate_corrections_boxes_and_shots(self):
        with self.assertRaises(ValidationError):
            presenter.Correction(mode="keep", x=.8, y=0, w=.3, h=.1)
        with self.assertRaises(ValidationError):
            presenter.CropRequest(source="a.mp4", shots=[{"at": 2, "shot": "close"}])
        with self.assertRaises(ValidationError):
            presenter.CropRequest(source="a.mp4", shots=[{"at": 0, "shot": "custom"}])
        with self.assertRaises(ValidationError):
            presenter.BehindRequest(source="a.mp4", box=(.5, 0, .6, .2))
        ok = presenter.BehindRequest(source="a.mp4", component={"kind": "kinetic", "text": "Harbor"})
        self.assertEqual(ok.component.text, "Harbor")

    def test_status_reports_remediation_without_an_approved_model(self):
        import os
        old = os.environ.get("STUDIO_SEGMENT_MODEL")
        os.environ["STUDIO_SEGMENT_MODEL"] = "missing-model.onnx"
        try:
            state = presenter.status()
        finally:
            os.environ.pop("STUDIO_SEGMENT_MODEL") if old is None else os.environ.__setitem__("STUDIO_SEGMENT_MODEL", old)
        self.assertFalse(state["ready"])
        self.assertIn("segment-model", state["remediation"])


try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "numpy is only in the engine environments")
class RunnerTests(unittest.TestCase):
    def setUp(self):
        import importlib.util
        import pathlib
        spec = importlib.util.spec_from_file_location("segment_runner", pathlib.Path(presenter.RUNNER))
        try:
            self.r = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.r)
        except ImportError:
            self.skipTest("onnxruntime is only in the Faster Whisper environment")

    def test_head_stops_at_the_neck(self):
        mask = np.zeros((192, 192), bool)
        yy, xx = np.ogrid[:192, :192]
        mask |= ((xx - 96) / 18) ** 2 + ((yy - 50) / 24) ** 2 <= 1   # head 48 rows
        mask[70:85, 88:105] = True                                    # neck
        mask[85:, 50:142] = True                                      # shoulders
        found = self.r.head(mask, self.r.bounds(mask), 1.0)
        self.assertAlmostEqual(found["top"], 26 / 192, places=2)
        self.assertTrue(40 / 192 < found["height"] < 60 / 192)
        self.assertAlmostEqual(found["x"], .5, places=2)

    def test_stabilise_blends_small_changes_and_follows_motion(self):
        prev, raw = np.full((2, 2), .2), np.array([[.4, .9], [.2, .2]])
        out = self.r.stabilise(raw, prev, .5)
        self.assertAlmostEqual(out[0, 0], .3)
        self.assertAlmostEqual(out[0, 1], .9)

    def test_corrections_apply_inside_their_time_range(self):
        matte = np.zeros((192, 192))
        box = [{"mode": "keep", "x": 0, "y": 0, "w": .5, "h": .5, "start": 1, "end": 2}]
        self.assertEqual(self.r.correct(matte.copy(), .5, box).sum(), 0)
        self.assertEqual(self.r.correct(matte.copy(), 1.5, box)[:96, :96].min(), 1)


if __name__ == "__main__":
    unittest.main()
