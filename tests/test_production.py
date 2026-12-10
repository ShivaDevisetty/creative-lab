import unittest
from pathlib import Path
import production

class ProductionTests(unittest.TestCase):
    def test_invalid_names(self):
        for n in ("../x","/tmp/x","a/b","a..b"):
            with self.assertRaises(ValueError): production.filename(n)
    def test_command(self):
        cmd=production.build("video-convert",Path("in.mp4"),Path("out.mp4"),1080,1920,0,5)
        self.assertEqual(cmd[0],"ffmpeg")
        self.assertIn("-n",cmd)
    def test_reject_bad_format(self):
        with self.assertRaises(ValueError):
            production.build("gif",Path("in.mp4"),Path("out.exe"),1080,1920,0,5)
