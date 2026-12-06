"""Source-only training crop cleanup must preserve marks or abstain."""
import unittest

from PIL import Image, ImageDraw

from vietdoc.data.adapters.uit import source_line_box


def fixture(background=255, body=0, mark=0):
    image = Image.new('RGB', (120, 80), (background,) * 3)
    draw = ImageDraw.Draw(image)
    draw.rectangle((10, 30, 100, 43), fill=(body,) * 3)
    draw.rectangle((30, 23, 35, 25), fill=(mark,) * 3)
    draw.rectangle((5, 3, 65, 5), fill=(body,) * 3)
    draw.rectangle((5, 71, 65, 73), fill=(body,) * 3)
    return image


class UitLineIsolationTest(unittest.TestCase):
    def test_full_width_and_detached_marks_preserved(self):
        image = fixture()
        original = image.tobytes()
        box = source_line_box(image)
        self.assertIsNotNone(box)
        left, top, right, bottom = box
        self.assertEqual((left, right), (0, 120))
        self.assertLessEqual(top, 23)
        self.assertGreaterEqual(bottom, 44)
        self.assertGreater(top, 5)
        self.assertLess(bottom, 71)
        self.assertEqual(image.tobytes(), original)

    def test_faint_marks_not_lost(self):
        for background, body, mark in [(255, 0, 195), (250, 240, 247)]:
            with self.subTest(background=background):
                box = source_line_box(fixture(background, body, mark))
                self.assertIsNotNone(box)
                self.assertLessEqual(box[1], 23)

    def test_competing_rows_abstain(self):
        image = Image.new('RGB', (120, 80), 'white')
        draw = ImageDraw.Draw(image)
        draw.rectangle((10, 15, 100, 28), fill='black')
        draw.rectangle((10, 48, 100, 61), fill='black')
        self.assertIsNone(source_line_box(image))

    def test_blank_abstains(self):
        self.assertIsNone(source_line_box(Image.new('RGB', (120, 80), 'white')))

    def test_boundary_touching_body_abstains(self):
        image = Image.new('RGB', (120, 20), 'white')
        ImageDraw.Draw(image).rectangle((10, 0, 100, 15), fill='black')
        self.assertIsNone(source_line_box(image))

    def test_off_center_body_abstains(self):
        image = Image.new('RGB', (120, 100), 'white')
        ImageDraw.Draw(image).rectangle((10, 5, 100, 20), fill='black')
        self.assertIsNone(source_line_box(image))

    def test_invalid_input_rejected(self):
        with self.assertRaises(ValueError):
            source_line_box(Image.new('L', (120, 80), 255))


if __name__ == '__main__':
    unittest.main()
