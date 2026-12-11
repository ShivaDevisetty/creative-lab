import unittest
import engine_manager as m

class EngineCatalogTests(unittest.TestCase):
    def test_unique(self):
        ids=[e["id"] for e in m.ENTRIES]
        self.assertEqual(len(ids),len(set(ids)))
    def test_routes(self):
        for skill in m.ROUTES:
            self.assertTrue(m.route(skill),skill)
    def test_no_auto_install(self):
        for e in m.ENTRIES:
            self.assertFalse(e["automatic_install"])
            if e["status"] == "verified":  # reviewed, pinned local runtime with evidence
                self.assertTrue(e["license_status"].startswith("reviewed: ") and e["version"], e["id"])
            else:
                self.assertEqual(e["license_status"],"unverified")
            self.assertTrue(e["upstream"].startswith("https://"))
