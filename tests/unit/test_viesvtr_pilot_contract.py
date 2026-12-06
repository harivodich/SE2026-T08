"""CPU-only contract checks; no training, dataset or third-party model imports."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main


spec = spec_from_file_location('pilot', Path(__file__).parents[2] / 'scripts/viesvtr_exploratory_pilot.py')
pilot = module_from_spec(spec)
spec.loader.exec_module(pilot)


class Charset:
    def oov(self, text):
        return [c for c in text if c not in 'AB ']

    def encode(self, text):
        return ['AB '.index(c) + 1 for c in text if c in 'AB ']


class PilotContractTests(TestCase):
    def test_repeated_ctc_target_needs_a_blank_step(self):
        self.assertEqual(pilot.encode_target('AA', Charset(), 3), [1, 1])
        with self.assertRaisesRegex(ValueError, 'Impossible CTC'):
            pilot.encode_target('AA', Charset(), 2)

    def test_bad_labels_are_rejected_instead_of_silently_rewritten(self):
        for text in ['', 'A\n', 'AX', '🙂']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                pilot.encode_target(text, Charset(), 100)

    def test_asset_checksum_and_traversal(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'crop.png'
            path.write_bytes(b'controlled fixture')
            self.assertEqual(pilot.asset(root, 'crop.png', pilot.sha(path)), path)
            with self.assertRaisesRegex(ValueError, 'checksum'):
                pilot.asset(root, 'crop.png', '0' * 64)
            with self.assertRaisesRegex(ValueError, 'escapes'):
                pilot.asset(root, '../outside.png', '0' * 64)


if __name__ == '__main__':
    main()
