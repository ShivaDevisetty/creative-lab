import json
import tempfile
import unittest
from pathlib import Path
import optional_engines,setup_manager,production

class OptionalEngineTests(unittest.TestCase):
    def test_approval(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"approval.json"
            p.write_text(json.dumps({"engine":"hyperframes","approved":False}))
            with self.assertRaises(ValueError):optional_engines.approved(p,"hyperframes")
    def test_hash(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"data";p.write_bytes(b"hello")
            setup_manager.verify(p,production.digest(p))
            with self.assertRaises(ValueError):setup_manager.verify(p,"0"*64)
