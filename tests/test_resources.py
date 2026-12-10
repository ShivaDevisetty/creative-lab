import unittest
import resource_manager as r
class ResourceTests(unittest.TestCase):
    def test_catalog(self):
        rows=r.load("catalog.json")["entries"]
        self.assertTrue(rows)
        self.assertTrue(all(x["url"].startswith("https://") and x["review"]=="required" for x in rows))
    def test_styles(self):
        rows=r.load("styles.json")
        self.assertEqual(len(rows),len({x["id"] for x in rows}))
        for x in rows:
            for color in x["colors"].values(): self.assertRegex(color,r"^#[0-9A-Fa-f]{6}$")
