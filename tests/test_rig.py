import math, shutil, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient  # noqa: E402
from pydantic import ValidationError  # noqa: E402

import rig  # noqa: E402
import studio  # noqa: E402
import studio_api  # noqa: E402


def arm(**extra):
    parts = [{"id": "body", "x": 100, "y": 100, "points": [(-10, -10), (10, -10), (10, 10), (-10, 10)]},
             {"id": "hand", "parent": "body", "x": 0, "y": 10, "points": [(-2, 0), (2, 0), (2, 30), (-2, 30)]}]
    return rig.Rig.model_validate({"seconds": 2, "fps": 10, "parts": parts} | extra)


class RigTests(unittest.TestCase):
    def test_the_walker_plants_its_feet_and_walks_forward(self):
        walker = rig.walker()
        report = rig.report(walker, rig.evaluate(walker))
        self.assertEqual(report["frames"], 91)
        self.assertEqual(report["contact_windows"], 6)
        self.assertLess(report["max_contact_slip_px"], .05)  # planted points stay put
        self.assertGreater(report["travel_px"][0], 300)  # and the figure travels to the right

    def test_keys_ease_cycle_and_redraw(self):
        square = [(-10, -10), (10, -10), (10, 10), (-10, 10)]
        wide = [(-20, -10), (20, -10), (20, 10), (-20, 10)]
        r = arm(tracks=[{"part": "body", "cycle": 1, "keys": [{"t": 0, "angle": 0, "points": square, "ease": "linear"},
                                                               {"t": .5, "angle": 90, "points": wide, "ease": "linear"}]},
                        {"part": "hand", "keys": [{"t": 0, "angle": 0, "ease": "hold"}, {"t": 1, "angle": 50}]}])
        body = r.tracks[0]
        self.assertAlmostEqual(rig.sample(body, .25)[0], 45)
        self.assertEqual(rig.sample(body, .25)[4][0], (-15, -10))  # the drawing is halfway between the two outlines
        self.assertAlmostEqual(rig.sample(body, .75)[0], 45)  # wrapping back from the last key to the first
        self.assertAlmostEqual(rig.sample(body, 1.25)[0], rig.sample(body, .25)[0])  # the cycle repeats
        self.assertEqual(rig.sample(r.tracks[1], .9)[0], 0)  # a hold keeps the pose until the next key
        frames = rig.evaluate(r)["frames"]
        self.assertEqual(frames[5]["hand"]["m"][:4], frames[5]["body"]["m"][:4])  # the hand turns with the body (hold at 0)

    def test_a_spring_lags_its_parent_and_settles(self):
        r = arm(tracks=[{"part": "body", "keys": [{"t": 0, "angle": 0, "ease": "hold"}, {"t": .1, "angle": 60}]}],
                springs=[{"part": "hand", "stiffness": 120, "damping": 10, "limit": 45}], seconds=4)
        frames = rig.evaluate(r)["frames"]
        turn = lambda f, p: math.degrees(math.atan2(f[p]["m"][1], f[p]["m"][0]))
        self.assertLess(turn(frames[1], "hand"), turn(frames[1], "body") - 10)  # lags on the frame the body turns
        self.assertGreater(max(turn(f, "hand") for f in frames), 61)  # then swings past it (follow-through)
        self.assertAlmostEqual(turn(frames[-1], "hand"), turn(frames[-1], "body"), delta=1)  # and settles

    def test_validation_refuses_broken_rigs(self):
        with self.assertRaises(ValidationError):
            arm(parts=[{"id": "a", "parent": "b", "points": [(0, 0), (1, 0), (0, 1)]}])  # unknown parent
        with self.assertRaises(ValidationError):
            arm(parts=[{"id": "a", "parent": "b", "points": [(0, 0), (1, 0), (0, 1)]}, {"id": "b", "parent": "a", "points": [(0, 0), (1, 0), (0, 1)]}])
        with self.assertRaises(ValidationError):
            arm(tracks=[{"part": "body", "keys": [{"t": 0, "points": [(0, 0), (1, 1), (2, 2)]}]}])  # redraw must keep 4 points
        with self.assertRaises(ValidationError):
            arm(tracks=[{"part": "ghost", "keys": [{"t": 0}]}])
        with self.assertRaises(ValidationError):
            arm(contacts=[{"part": "hand", "start": 1, "end": 1}])

    def test_the_composition_is_self_contained_with_one_keyframe_per_frame(self):
        walker = rig.walker()
        html = rig.composition(walker)
        self.assertIn("Content-Security-Policy", html)
        self.assertNotIn("<script", html)
        self.assertEqual(html.count("@keyframes k-"), len(walker.parts))
        self.assertEqual(html.split("@keyframes k-torso")[1].split("}\n")[0].count("d: path("), 91)  # the redrawn torso morphs


class RigApiTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "projects").mkdir()
        shutil.copytree(studio.ROOT / "templates", root / "templates")
        self.enterContext(patch.object(studio, "ROOT", root))
        self.client = self.enterContext(TestClient(studio_api.create_app(root / "test.sqlite"), base_url="http://127.0.0.1:8765"))
        self.client.get("/")
        self.client.headers.update({"X-Studio-Request": "1"})
        self.client.post("/api/projects", json={"slug": "anim", "title": "anim"})

    def test_save_open_evaluate_and_queue_a_render(self):
        url = "/api/projects/anim/rig-v101"
        walker = self.client.get("/api/rig-v101/starter").json()
        self.assertEqual(self.client.put(url + "/other", json=walker).status_code, 400)  # name must match
        saved = self.client.put(url + "/walker", json=walker)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertLess(saved.json()["max_contact_slip_px"], .05)
        self.assertEqual(self.client.get(url).json(), {"rigs": ["walker"]})
        self.assertEqual(self.client.get(url + "/walker").json()["parts"][0]["id"], "hips")
        motion = self.client.post(url + "/evaluate", json=walker).json()
        self.assertEqual(len(motion["frames"]), 91)
        broken = walker | {"tracks": [{"part": "ghost", "keys": [{"t": 0}]}]}
        self.assertEqual(self.client.post(url + "/evaluate", json=broken).status_code, 422)
        self.assertEqual(self.client.post(url + "/render", json={"name": "missing"}).status_code, 404)
        job = self.client.post(url + "/render", json={"name": "walker", "format": "webm"})
        self.assertEqual(job.status_code, 201, job.text)
        self.assertTrue(job.json()["output"].startswith("rig-v101-walker-"))


if __name__ == "__main__":
    unittest.main()
