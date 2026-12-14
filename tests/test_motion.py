import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from arcfilm import motion


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.image = Image.new("RGB", (1366, 768), "#3972cc")
        ImageDraw.Draw(self.image).ellipse((-1200, 382, 2566, 3400), fill="#e76128")

    def test_presets(self):
        self.assertEqual(len(motion.MAOMING_EFFECTS), 38)
        self.assertEqual(set(motion.MAOMING_EFFECTS), motion.EFFECTS)
        with self.assertRaises(ValueError):
            next(motion.frames(self.image, {"index": 1, "effect": "unknown"}, 5, 24))

    @patch.object(motion, "gl", None)
    def test_cpu_push(self):
        original = self.image.copy()
        with self.assertWarnsRegex(RuntimeWarning, "CPU"):
            first, last = motion.frames(self.image, {"index": 2}, 2, 24)
        self.assertEqual(self.image, original)
        self.assertNotEqual(first, last)
        self.assertEqual(last.size, (1366, 768))

    def test_shader_families(self):
        ctx = motion._context()
        if ctx is None:
            self.skipTest("OpenGL 3.3 unavailable")
        ctx.release()
        for name in ("dew", "leaves", "surf", "sea"):
            with self.subTest(effect=name):
                first, last = motion.frames(self.image, {"index": 1, "effect": name}, 2, 24)
                self.assertEqual(first.mode, "RGB")
                self.assertEqual(first.size, self.image.size)
                self.assertNotEqual(first, last)
                self.assertEqual(first.getpixel((10,10)), self.image.getpixel((10,10)))
