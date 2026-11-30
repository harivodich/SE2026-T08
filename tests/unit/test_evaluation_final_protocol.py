"""File-pin preflight on fictional non-final inputs."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from vietdoc.data.manifest import encoded, sha
from vietdoc.evaluation import final_protocol
from vietdoc.evaluation.extended import source_hash

REPO = Path(__file__).resolve().parents[2]


class FinalPinPreflightTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.protocol_path = self.root / 'protocol.json'
        self.protocol = {
            'artifact_version': final_protocol.VERSION,
            'dataset_manifest': self.file_pin('dev-manifest.json', b'{"samples": []}\n'),
            'schema': self.file_pin('schema.json', b'{"type":"object"}\n'),
            'evaluator_source_sha256': source_hash(),
            'candidates': {
                'fixture': {
                    role: [self.file_pin(f'fixture-{role}.txt', f'fictional {role}\n'.encode())]
                    for role in ('release', 'config', 'source', 'model', 'ocr')
                },
            },
        }

    def file_pin(self, name, content):
        path = self.root / name
        path.write_bytes(content)
        return {'path': name, 'sha256': sha(path)}

    def write_protocol(self):
        self.protocol_path.write_bytes(encoded(self.protocol))
        return sha(self.protocol_path)

    def verify(self):
        return final_protocol.verify(self.root, self.protocol_path, protocol_sha256=self.write_protocol())

    def test_verifies_multiple_candidates_and_all_files_in_role(self):
        second = dict(self.protocol['candidates']['fixture'])
        second['model'] = [self.file_pin('part-a', b'a'), self.file_pin('part-b', b'b')]
        self.protocol['candidates']['fixture_two'] = second
        result = self.verify()
        self.assertTrue(result['pins_verified'])
        self.assertEqual(result['protocol_sha256'], sha(self.protocol_path))
        self.assertEqual(result['candidates'], self.protocol['candidates'])
        (self.root / 'part-b').write_bytes(b'updated')
        with self.assertRaisesRegex(ValueError, 'fixture_two/model: artifact SHA-256 mismatch'):
            self.verify()

    def test_pins_required_for_every_role_and_shared_input(self):
        candidate = self.protocol['candidates']['fixture']
        for role in tuple(candidate):
            with self.subTest(role=role):
                removed = candidate.pop(role)
                try:
                    with self.assertRaisesRegex(ValueError, 'expected release, config, source, model and OCR pins'):
                        self.verify()
                finally:
                    candidate[role] = removed
        for key in ('dataset_manifest', 'schema'):
            with self.subTest(key=key):
                path = self.root / self.protocol[key]['path']
                original = path.read_bytes()
                path.write_bytes(b'changed')
                try:
                    with self.assertRaisesRegex(ValueError, f'{key}: artifact SHA-256 mismatch'):
                        self.verify()
                finally:
                    path.write_bytes(original)
        self.protocol['evaluator_source_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'evaluator source SHA-256 mismatch'):
            self.verify()

    def test_rejects_missing_files_and_non_file_references(self):
        pin = self.protocol['candidates']['fixture']['ocr'][0]
        for reference, error, message in (
                ('file-not-distributed', FileNotFoundError, 'file-not-distributed'),
                ('../outside', ValueError, 'relative artifact path'),
                ('https://example.invalid/latest', ValueError, 'relative artifact path')):
            with self.subTest(reference=reference), self.assertRaisesRegex(error, message):
                pin['path'] = reference
                self.verify()

    def test_cli_rejects_changed_protocol_even_with_well_formed_json(self):
        pin = self.write_protocol()
        command = [sys.executable, '-B', '-m', 'vietdoc.evaluation.final_protocol',
                   '--root', str(self.root), '--protocol', str(self.protocol_path),
                   '--protocol-sha256', pin]
        env = dict(os.environ, PYTHONPATH=str(REPO / 'src'))
        result = subprocess.run(command, capture_output=True, check=True, env=env)
        self.assertTrue(json.loads(result.stdout)['pins_verified'])
        self.protocol_path.write_bytes(self.protocol_path.read_bytes() + b'\n')
        result = subprocess.run(command, capture_output=True, env=env)
        self.assertEqual(result.returncode, 1)
        self.assertIn('input SHA-256 pin mismatch', json.loads(result.stdout)['error'])

    def test_rejects_link_attributes_on_candidate_files(self):
        target = self.root / 'fixture-model.txt'
        lstat = Path.lstat
        for mode, attributes in ((stat.S_IFLNK, 0), (stat.S_IFREG, stat.FILE_ATTRIBUTE_REPARSE_POINT)):
            def candidate_stat(path):
                if path == target:
                    return SimpleNamespace(st_mode=mode, st_file_attributes=attributes)
                return lstat(path)

            with self.subTest(mode=mode, attributes=attributes), patch.object(Path, 'lstat', candidate_stat):
                with self.assertRaisesRegex(ValueError, 'linked artifact path: fixture-model.txt'):
                    self.verify()


if __name__ == '__main__':
    unittest.main()
