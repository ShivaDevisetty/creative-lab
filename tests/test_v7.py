import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import shutil
import xml.etree.ElementTree as ET
import content_tools,social_tools,studio,execution,video_tools
class V7Tests(unittest.TestCase):
    def test_beats(self):
        self.assertEqual(content_tools.beats("one two three",180)["estimated_seconds"],1)
    def test_hooks(self):
        self.assertGreater(content_tools.hooks("A better way to test code\nHey guys today")[0]["heuristic_score"],30)
    def test_card(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);shutil.copytree(studio.ROOT/"templates",root/"templates")
            with patch.object(studio,"ROOT",root):
                studio.new("card")
                p=social_tools.card("card","cover.svg","A & B","Example","instagram-portrait")
                self.assertEqual(ET.parse(p).getroot().attrib["height"],"1350")
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg unavailable")
    def test_silence(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);shutil.copytree(studio.ROOT/"templates",root/"templates")
            with patch.object(studio,"ROOT",root):
                p=studio.new("sound")
                execution.ff(["-f","lavfi","-i","anullsrc=r=48000:cl=mono","-t","1",p/"source/silence.wav"])
                self.assertTrue(video_tools.silence("sound","silence.wav")["intervals"])
