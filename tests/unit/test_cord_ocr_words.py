"""CORD OCR supervision must retain source characters and pixel quadrilaterals."""
from copy import deepcopy
import unittest

from vietdoc.data.adapters.cord import load_cord_words


def source():
    return dict(meta=dict(image_id=1, split='train', image_size=dict(width=100, height=80)),
                valid_line=[dict(category='menu.nm', words=[dict(
                    text=' Nasi  Goreng ', row_id=2,
                    quad=dict(x1=2, y1=3, x2=90, y2=3, x3=90, y3=20, x4=2, y4=20))])])


class CordWordsTest(unittest.TestCase):
    def test_source_text_and_quad_preserved(self):
        data = source()
        old = deepcopy(data)
        word, = load_cord_words(data)
        self.assertEqual(word.text, ' Nasi  Goreng ')
        self.assertEqual(word.quad, ((2, 3), (90, 3), (90, 20), (2, 20)))
        self.assertEqual(word.id, 'cord-train-1-0-0')
        self.assertEqual(word.category, 'menu.nm')
        self.assertEqual(data, old)

    def test_quad_must_be_within_image(self):
        data = source()
        data['valid_line'][0]['words'][0]['quad']['x2'] = 101
        with self.assertRaises(ValueError):
            load_cord_words(data)

    def test_degenerate_or_crossed_quad_rejected(self):
        for quad in [dict.fromkeys(('x1', 'y1', 'x2', 'y2', 'x3', 'y3', 'x4', 'y4'), 0),
                     dict(x1=0, y1=0, x2=90, y2=20, x3=0, y3=20, x4=90, y4=0)]:
            with self.subTest(quad=quad):
                data = source()
                data['valid_line'][0]['words'][0]['quad'] = quad
                with self.assertRaises(ValueError):
                    load_cord_words(data)

    def test_bad_dimensions_rejected(self):
        for width in (0, True, -1):
            with self.subTest(width=width):
                data = source()
                data['meta']['image_size']['width'] = width
                with self.assertRaises(ValueError):
                    load_cord_words(data)

    def test_empty_or_control_containing_text_rejected(self):
        for text in ('', '  ', None, 'name\nprice'):
            with self.subTest(text=text):
                data = source()
                data['valid_line'][0]['words'][0]['text'] = text
                with self.assertRaises(ValueError):
                    load_cord_words(data)

    def test_parse_without_word_labels_not_used_as_ocr_gold(self):
        data = source()
        data['valid_line'] = []
        data['gt_parse'] = {'menu': {'nm': 'NOT AN OCR TARGET'}}
        self.assertEqual(load_cord_words(data), ())

    def test_invalid_identity_rejected(self):
        for key, value in [('image_id', True), ('image_id', -1), ('split', '../train')]:
            with self.subTest(key=key):
                data = source()
                data['meta'][key] = value
                with self.assertRaises(ValueError):
                    load_cord_words(data)

    def test_original_validation_metadata_uses_valid(self):
        data = source()
        data['meta']['split'] = 'valid'
        word, = load_cord_words(data)
        self.assertEqual(word.split, 'valid')
        self.assertEqual(word.id, 'cord-valid-1-0-0')


if __name__ == '__main__':
    unittest.main()
