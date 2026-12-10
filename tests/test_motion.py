import unittest
import xml.etree.ElementTree as ET
import motion
class MotionTests(unittest.TestCase):
    def test_styles(self):
        for key,s in motion.STYLES.items():
            root=ET.fromstring(motion.svg(key,"A & B",.5,[10,20,30]))
            self.assertEqual(root.attrib["width"],"1080")
    def test_chart_data(self):
        with self.assertRaises(ValueError):motion.svg("stat-chart","x",1,[])
    def test_animation(self):
        self.assertNotEqual(motion.svg("hologram","x",0),motion.svg("hologram","x",1))
