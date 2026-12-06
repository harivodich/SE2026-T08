import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from source_margin_probe import source_boxes


class MarginGeometry(unittest.TestCase):
    def test_fixed_margin_contains_original(self):
        base, expanded, clipped = source_boxes([[.1, .2], [.3, .2], [.3, .4], [.1, .4]], (100, 100))
        self.assertEqual(base, (10, 20, 30, 40))
        self.assertEqual(expanded, (7, 17, 33, 43))
        self.assertFalse(clipped)

    def test_boundary_clipping(self):
        self.assertEqual(source_boxes([[0, 0], [.1, 0], [.1, .2], [0, .2]], (100, 100)),
                         ((0, 0, 10, 20), (0, 0, 13, 23), True))

    def test_invalid_geometry(self):
        for quad in [[], [[.1, .1]]*4, [[float('nan'), .1]]*4, [[-.1, .1]]*4]:
            with self.subTest(quad=quad), self.assertRaises(ValueError):
                source_boxes(quad, (100, 100))


if __name__ == '__main__':
    unittest.main()
