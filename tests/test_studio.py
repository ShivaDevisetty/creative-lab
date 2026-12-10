import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import studio

class StudioTests(unittest.TestCase):
    def test_paths(self):
        for slug in ("../escape","a/b","C:\\test",""):
            with self.assertRaises(ValueError):
                studio.workspace(slug)
    def test_registry(self):
        ids=[s["id"] for s in studio.SKILLS]
        self.assertEqual(len(ids),len(set(ids)))
        for s in studio.SKILLS:
            self.assertTrue((studio.ROOT/s["path"]).is_file())
    def test_presets(self):
        self.assertEqual(studio.PRESETS["instagram-reel"]["height"],1920)
        for p in studio.PRESETS.values():
            self.assertGreater(p["width"],0)
            self.assertGreater(p["width"],0)
            self.assertGreater(p["height"],0)
    def test_workspace_logo_and_package(self):
        import shutil
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            shutil.copytree(studio.ROOT/"templates",root/"templates")
            with patch.object(studio,"ROOT",root):
                studio.new("test")
                studio.plan("test","logo-design","app-icon")
                f=studio.logo("test","A & B")
                self.assertIn("A &amp; B",f.read_text())
                self.assertEqual(len(studio.validate("test")["files"]),1)
                self.assertTrue(studio.package("test").exists())
                with self.assertRaises(FileExistsError):
                    studio.logo("test","another")
if __name__=="__main__":
    unittest.main()
