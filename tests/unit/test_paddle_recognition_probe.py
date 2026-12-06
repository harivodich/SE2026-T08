import importlib.util
import hashlib
from pathlib import Path
import tempfile
import unittest


SPEC = importlib.util.spec_from_file_location(
    'probe', Path(__file__).resolve().parents[2] / 'scripts/paddle_recognition_probe.py')
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


class ProbeContracts(unittest.TestCase):
    def test_asset_pin_and_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'crop.png').write_bytes(b'fixture')
            digest = hashlib.sha256(b'fixture').hexdigest()
            self.assertEqual(probe.checked_asset(root, 'crop.png', digest), root / 'crop.png')
            for name, pin in [('crop.png', 'wrong'), ('../outside.png', digest)]:
                with self.subTest(name=name), self.assertRaises(ValueError):
                    probe.checked_asset(root, name, pin)

    def test_dictionary_is_lossless(self):
        def config(chars):
            return {'PostProcess': {'name': 'CTCLabelDecode', 'character_dict': chars}}
        self.assertEqual(probe.checked_characters(config(['A', 'Ố'])), ['A', 'Ố'])
        for chars in [[], ['A', 'A'], ['A', ' '], ['AA'], [3]]:
            with self.subTest(chars=chars), self.assertRaises(ValueError):
                probe.checked_characters(config(chars))


if __name__ == '__main__':
    unittest.main()
