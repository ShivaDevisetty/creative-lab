import unittest
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch
import studio,execution

class ExecutionTests(unittest.TestCase):
    def test_captions(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.srt"
            execution.write_srt(p,[{"start":0,"end":1.25,"text":"Hello"}],2)
            self.assertIn("00:00:01,250",p.read_text())
            with self.assertRaises(ValueError):
                execution.write_srt(p,[{"start":1,"end":.5,"text":"bad"}],2)
    def test_number(self):
        for v in (float("nan"),True,-1):
            with self.assertRaises(ValueError):execution.number(v,0,1)
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg unavailable")
    def test_reel_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);shutil.copytree(studio.ROOT/"templates",root/"templates")
            with patch.object(studio,"ROOT",root):
                p=studio.new("smoke")
                execution.ff(["-f","lavfi","-i","color=c=blue:s=160x240:r=24","-t","1","-c:v","libx264","-threads","2",p/"source/clip.mp4"])
                execution.ff(["-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","1",p/"source/voice.wav"])
                result=execution.timeline("smoke",{"width":160,"height":240,"fps":24,"clips":[{"file":"clip.mp4","duration":1}],"audio":[{"file":"voice.wav","gain":.2}],"captions":[{"start":0,"end":.8,"text":"Synthetic demo"}]},"reel.mp4")
                info=execution.probe(Path(result["file"]))
                self.assertEqual({s["codec_type"] for s in info["streams"]},{"audio","video"})
