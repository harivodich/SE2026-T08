"""UIT source labels are OCR observations, never business-payload gold."""
from copy import deepcopy
import unittest

from vietdoc.data.adapters.uit import load_receipt_lines


def source():
    return {
        'images': [{'id': 1, 'file_name': '001.jpg', 'width': 100, 'height': 80}],
        'annotations': [dict(id=7, image_id=1, category_id=15,
                             bbox=[2, 3, 90, 12], segmentation=[], text='CỬA HÀNG MẪU')],
    }


class UitLinesTest(unittest.TestCase):
    def test_preserves_original_geometry_and_text(self):
        data = source()
        before = deepcopy(data)
        result = load_receipt_lines(data)
        self.assertEqual(result.lines[0].text, 'CỬA HÀNG MẪU')
        self.assertEqual(result.lines[0].bbox, (2, 3, 90, 12))
        self.assertEqual(result.lines[0].category, 'seller')
        self.assertEqual(data, before)

    def test_placeholder_not_a_transcript(self):
        data = source()
        data['annotations'][0]['text'] = 'a'
        result = load_receipt_lines(data)
        self.assertEqual(result.lines, ())
        self.assertEqual(result.placeholder_ids, (7,))

    def test_duplicate_ids_rejected(self):
        for field in ('images', 'annotations'):
            with self.subTest(field=field):
                data = source()
                data[field].append(deepcopy(data[field][0]))
                with self.assertRaises(ValueError):
                    load_receipt_lines(data)

    def test_invalid_geometry_rejected(self):
        for box in ([2, 3, 0, 12], [95, 3, 10, 12], [2, 3, float('nan'), 12],
                    [-1, 3, 20, 12], [True, 3, 20, 12]):
            with self.subTest(box=box):
                data = source()
                data['annotations'][0]['bbox'] = box
                with self.assertRaises(ValueError):
                    load_receipt_lines(data)

    def test_missing_image_and_unknown_category_rejected(self):
        for key, value in [('image_id', 99), ('category_id', 99)]:
            with self.subTest(key=key):
                data = source()
                data['annotations'][0][key] = value
                with self.assertRaises(ValueError):
                    load_receipt_lines(data)

    def test_unsafe_filename_rejected(self):
        for name in ('../001.jpg', 'sub/001.jpg', 'C:\\001.jpg', '/001.jpg', '001\x00.jpg'):
            with self.subTest(name=name):
                data = source()
                data['images'][0]['file_name'] = name
                with self.assertRaises(ValueError):
                    load_receipt_lines(data)

    def test_unhandled_segmentation_rejected(self):
        data = source()
        data['annotations'][0]['segmentation'] = [[1, 2, 3, 4]]
        with self.assertRaises(ValueError):
            load_receipt_lines(data)

    def test_invalid_transcripts_rejected(self):
        for text in ('', '  ', None, 'text\nother line', 'text\x00'):
            with self.subTest(text=text):
                data = source()
                data['annotations'][0]['text'] = text
                with self.assertRaises(ValueError):
                    load_receipt_lines(data)

    def test_nonplaceholder_text_not_normalized(self):
        data = source()
        data['annotations'][0]['text'] = ' aA 35 000 '
        self.assertEqual(load_receipt_lines(data).lines[0].text, ' aA 35 000 ')


if __name__ == '__main__':
    unittest.main()
