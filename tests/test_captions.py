import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageFont

from arcfilm.captions import caption


class CaptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Exercise the file-based API without relying on OS-specific fonts.
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.font = Path(temp.name) / "sample.ttf"
        cls.font.write_bytes(ImageFont.load_default(size=24).font_bytes)

    def test_short_shot_and_auto_ink(self):
        for bg in ("white", "black"):
            source = Image.new("RGB", (1366, 768), bg)
            shot = {"title": "COAST"}
            image = caption(source, shot, 0, 4, self.font)
            area = ImageChops.difference(source, image).getbbox()
            self.assertIsNotNone(area)
            self.assertLess(area[3], 380)
            self.assertEqual(len(source.getcolors()), 1)
            self.assertEqual(image, caption(source, shot, 3, 4, self.font))

    def test_split_avoids_centre(self):
        source = Image.new("RGB", (1366, 768), "white")
        shot = {"caption_cn": "HILL · SEA", "caption_en": "CLOUD · WAVES",
                "split_spire": True}
        diff = ImageChops.difference(source, caption(source, shot, 10, 24, self.font))
        self.assertIsNone(diff.crop((520, 0, 846, 768)).getbbox())
        self.assertIsNotNone(diff.crop((0, 0, 520, 768)).getbbox())
        self.assertIsNotNone(diff.crop((846, 0, 1366, 768)).getbbox())

    def test_finale_fades_in_and_stays_visible(self):
        shot = {"is_finale": True, "caption_en": "MAOMING"}
        source = Image.new("RGB", (1366, 768), "white")
        self.assertEqual(source, caption(source, shot, 6, 97, self.font))
        full = caption(source, shot, 32, 97, self.font)
        self.assertNotEqual(full, source)
        self.assertEqual(full, caption(source, shot, 96, 97, self.font))
        self.assertEqual(full, caption(source, shot, 40, 120, self.font, fps=30))
