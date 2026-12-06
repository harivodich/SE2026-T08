"""Explicit mark preservation must retain source pixels before contrast."""
import importlib.util
from pathlib import Path
import unittest

from PIL import Image, ImageDraw


SPEC = importlib.util.spec_from_file_location(
    'crop', Path(__file__).resolve().parents[2] / 'src/vietdoc/pipeline/ocr/neural_crop.py')
crop = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(crop)


class FaintMarks(unittest.TestCase):
    def test_white_edge_keeps_faint_disconnected_mark(self):
        for contrast in (False, True):
            for color in [(251,)*3, (254,)*3, (254, 255, 255)]:
                with self.subTest(contrast=contrast, color=color):
                    with Image.new('RGB', (30, 24), 'white') as image:
                        draw = ImageDraw.Draw(image)
                        draw.rectangle((8, 10, 17, 15), fill='black')
                        draw.point((19, 5), fill=color)
                        before = image.tobytes()
                        with crop.prepare_neural_crop(image, contrast=contrast, preserve_marks=True) as result:
                            self.assertEqual(result.size, (16, 15))
                            if not contrast:
                                self.assertEqual(result.getpixel((13, 2)), color)
                        self.assertEqual(image.tobytes(), before)

    def test_legacy_trimming_remains_explicit(self):
        with Image.new('RGB', (30, 24), 'white') as image:
            draw = ImageDraw.Draw(image)
            draw.rectangle((8, 10, 17, 15), fill='black')
            draw.point((19, 5), fill=(254,)*3)
            with crop.prepare_neural_crop(image) as result:
                self.assertEqual(result.size, (14, 10))


if __name__ == '__main__':
    unittest.main()
