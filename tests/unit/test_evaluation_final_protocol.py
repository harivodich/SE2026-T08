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

from vietdoc.data.manifest import encoded, read_json, sha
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
        (self.root / 'path-alias').mkdir()
        self.root = self.root / 'path-alias' / '..'
        target = (self.root / 'fixture-model.txt').resolve()
        lstat = Path.lstat
        for mode, attributes in ((stat.S_IFLNK, 0), (stat.S_IFREG, stat.FILE_ATTRIBUTE_REPARSE_POINT)):
            def candidate_stat(path):
                if path == target:
                    return SimpleNamespace(st_mode=mode, st_file_attributes=attributes)
                return lstat(path)

            with self.subTest(mode=mode, attributes=attributes), patch.object(Path, 'lstat', candidate_stat):
                with self.assertRaisesRegex(ValueError, 'linked artifact path: fixture-model.txt'):
                    self.verify()

    def final_fixture(self):
        members = [dict(sample_id=k, base_id=k, document_type=k, quality='clean', split='final')
                   for k in ('receipt', 'invoice')]
        (self.root / 'dataset').mkdir()
        self.protocol['dataset_manifest'] = self.file_pin(
            'dataset/manifest.json', encoded(dict(samples=members)))
        protocol_sha = self.write_protocol()
        policy = dict(status='frozen', final_open_permitted=True, population=dict(base_documents=2),
                      minimums={f'{kind}/{metric}': .9 for kind in ('receipt', 'invoice')
                                for metric in final_protocol.QUALITY_METRICS})
        self.final_counts = dict(bases=2, bases_by_type={'receipt': 1, 'invoice': 1})
        self.final_files = {'dataset/manifest.json': dict(
            size=(self.root / 'dataset/manifest.json').stat().st_size,
            sha256=self.protocol['dataset_manifest']['sha256'])}
        custody = dict(artifact_version='vietdoc.holdout-custody-packet.v1', purpose='holdout',
                       counts=self.final_counts, files=self.final_files)
        self.freeze = dict(artifact_version=final_protocol.FINAL_VERSION,
            protocol_sha256=protocol_sha,
            policy=self.file_pin('accepted-policy.json', encoded(policy)),
            custody=self.file_pin('custody.json', encoded(custody)),
            decision=dict(final_open_permitted=True, actor='fictional unit control',
                          authority_reference='not a real final-open approval'),
            prediction_provenance={'fixture': dict(config_file_sha256=self.protocol['candidates']['fixture']['config'][0]['sha256'],
                snapshot_manifest_sha256=self.protocol['candidates']['fixture']['model'][0]['sha256'],
                run_manifest_sha256=None, output_semantics='serving-raw-schema-and-evidence.v1')})
        self.freeze_path = self.root / 'freeze.json'

    def final_preflight(self):
        self.freeze_path.write_bytes(encoded(self.freeze))
        return final_protocol.verify_final(self.root, self.protocol_path,
            protocol_sha256=sha(self.protocol_path), freeze_path=self.freeze_path,
            freeze_sha256=sha(self.freeze_path))

    def test_final_preflight_binds_policy_custody_and_final_only_membership(self):
        self.final_fixture()
        from vietdoc.data import holdout_packet
        with patch.object(holdout_packet, '_inventory', return_value=(
                self.final_counts, {'status':'fixture'}, self.final_files)) as inventory:
            result = self.final_preflight()
            self.assertTrue(result['final_inputs_verified'])
            inventory.assert_called_once_with(self.root.resolve(), 'holdout')
        for key, value in (('decision', {}), ('protocol_sha256', '0'*64)):
            original = self.freeze[key]
            self.freeze[key] = value
            try:
                with self.subTest(key=key), patch.object(holdout_packet, '_inventory') as inventory:
                    with self.assertRaises(ValueError):
                        self.final_preflight()
                    inventory.assert_not_called()
            finally:
                self.freeze[key] = original
        self.freeze['prediction_provenance']['fixture']['config_file_sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'config pin'):
            self.final_preflight()

    def test_final_scoring_records_frozen_identity_without_granting_quality_acceptance(self):
        self.final_fixture()
        prediction=self.root/'fictional-prediction.json'
        prediction.write_bytes(encoded(self.freeze['prediction_provenance']['fixture']))
        receipt=dict(self.protocol,protocol_sha256=sha(self.protocol_path),frozen_controls=self.freeze)
        with patch.object(final_protocol,'verify_final',return_value=receipt), patch.object(
                final_protocol,'evaluate_files',return_value={'freeze_record':{}}):
            result=final_protocol.evaluate_final(self.root,self.protocol_path,
                protocol_sha256=sha(self.protocol_path),freeze_path=self.freeze_path,freeze_sha256='a'*64,
                prediction_paths={'fixture':prediction},prediction_sha256={'fixture':sha(prediction)})
        recorded=result['freeze_record']
        self.assertEqual(recorded['status'],'scored_frozen_final')
        self.assertEqual(recorded['final_protocol']['freeze_sha256'],'a'*64)
        self.assertEqual(recorded['final_protocol']['policy_sha256'],self.freeze['policy']['sha256'])
        self.assertNotIn('accepted',recorded)

    def test_non_final_rehearsal_scores_dev_and_refuses_bad_inputs(self):
        from vietdoc.data.generator import d22, integration

        schema_path = 'specs/contracts/business.schema.json'
        (self.root / schema_path).parent.mkdir(parents=True)
        self.protocol['schema'] = self.file_pin(schema_path, (REPO / schema_path).read_bytes())
        font = integration.resolve_font()
        config = dict(read_json(d22.DEFAULT_CONFIG), rows=[0], augmentations=[],
                      family_ids=['receipt-f00', 'receipt-f06', 'invoice-f06'],
                      dataset_version='rehearsal-fixture', font_sha256=sha(font))
        config_path = self.root / 'fixture-config.json'
        config_path.write_bytes(encoded(config))
        dataset = d22.build(self.root, self.root / 'dataset', config_path, font=font)
        manifest = self.root / 'dataset/manifest.json'
        self.protocol['dataset_manifest'] = {'path': 'dataset/manifest.json', 'sha256': sha(manifest)}
        train = next(s for s in dataset['samples'] if s['split'] == 'train')
        dev = [s for s in dataset['samples'] if s['split'] == 'dev']
        # The staged dev replay has no train image. Successful scoring proves
        # the runner did not try to load assets for that manifest member.
        (manifest.parent / train['assets']['png']['path']).unlink()
        rows = [dict(sample_id=dev[0]['sample_id'], status='failed', error='fixture failure')]
        artifact = dict(artifact_version='vietdoc.predictions.v1', candidate='fixture',
                        model_version='fixture', normalizer_version='fixture', ocr_version='fixture',
                        dataset_manifest_sha256=sha(manifest), predictions=rows)
        prediction = self.root / 'prediction.json'
        prediction.write_bytes(encoded(artifact))

        def run(output, *, pins=None, selection=('--dev-only',), name='fixture'):
            protocol_pin, prediction_pin = pins if pins is not None else (self.write_protocol(), sha(prediction))
            command = [
                sys.executable, '-B', '-m', 'vietdoc.evaluation', '--root', str(self.root),
                '--manifest', str(manifest), *selection, '--candidate', f'{name}={prediction}',
                '--prediction-sha256', f'{name}={prediction_pin}', '--rehearsal-protocol',
                str(self.protocol_path), '--rehearsal-protocol-sha256', protocol_pin,
                '--output', str(self.root / output),
            ]
            return subprocess.run(command, capture_output=True,
                                  env=dict(os.environ, PYTHONPATH=str(REPO / 'src')))

        def refused(output, message, **options):
            result = run(output, **options)
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn(message.encode(), result.stderr)
            self.assertFalse((self.root / output).exists())

        result = run('accepted')
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        freeze = read_json(self.root / 'accepted/freeze-record.json')
        self.assertEqual(freeze['status'], 'prepared_not_frozen')
        self.assertEqual(freeze['rehearsal'], dict(
            protocol_sha256=sha(self.protocol_path), pins_verified=True, selection='dev'))
        self.assertEqual(freeze['evaluation_population']['sample_ids'], sorted(s['sample_id'] for s in dev))
        report = read_json(self.root / 'accepted/fixture/report.json')
        self.assertEqual(report['accounting']['outcomes'], {'failed': 1, 'missing': 1})

        refused('full-population', 'rehearsal requires both protocol options', selection=())
        refused('candidate', 'prediction candidates do not match the protocol inventory', name='other')
        refused('protocol-digest', 'input SHA-256 pin mismatch', pins=('0' * 64, sha(prediction)))
        refused('prediction-digest', 'input SHA-256 pin mismatch', pins=(self.write_protocol(), '0' * 64))

        model = self.root / 'fixture-model.txt'
        original = model.read_bytes()
        model.write_bytes(b'changed model')
        refused('changed-model', 'fixture/model: artifact SHA-256 mismatch')
        model.write_bytes(original)

        source = self.protocol['candidates']['fixture'].pop('source')
        refused('missing-source-pin', 'expected release, config, source, model and OCR pins')
        self.protocol['candidates']['fixture']['source'] = source

        schema = self.protocol['schema']
        self.protocol['schema'] = self.file_pin('other-schema.json', b'{}\n')
        refused('wrong-scoring-schema', 'evaluation schema does not match the protocol pin')
        self.protocol['schema'] = schema

        rows[0]['sample_id'] = train['sample_id']
        prediction.write_bytes(encoded(artifact))
        refused('train-prediction', 'prediction ID outside evaluation population')


if __name__ == '__main__':
    unittest.main()
