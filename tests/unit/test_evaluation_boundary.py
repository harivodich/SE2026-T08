"""Gold file-boundary regressions; predictions are deliberately synthetic controls."""
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from vietdoc.data.manifest import encoded, read_json, sha
from vietdoc.evaluation import scalar_ocr, extended
from test_evaluation import artifact

ROOT = Path(__file__).resolve().parents[2]


class GoldBoundaryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'specs/contracts').mkdir(parents=True)
        shutil.copyfile(ROOT / 'specs/contracts/business.schema.json',
                        self.root / 'specs/contracts/business.schema.json')
        self.data = read_json(ROOT / 'tests/fixtures/d12/manifest.json')
        for entry in self.data['samples']:
            for suffix, asset in entry['assets'].items():
                name = entry['sample_id'] + '.' + suffix
                shutil.copyfile(ROOT / asset['path'], self.root / name)
                asset['path'] = name
        self.manifest = self.root / 'manifest.json'
        self.predictions = self.root / 'predictions.json'
        self.save()

    def save(self):
        self.manifest.write_bytes(encoded(self.data))
        self.predictions.write_bytes(encoded(dict(artifact(), dataset_manifest_sha256=sha(self.manifest))))

    def evaluate_both(self, **options):
        return (scalar_ocr.evaluate_files(self.root, self.manifest, self.predictions, **options),
                extended.evaluate_files(self.root, self.manifest, {'control': self.predictions}, **options)
                ['reports']['control'])

    def test_valid_controls_and_versioned_validation_provenance(self):
        for report in self.evaluate_both():
            validation = report['inputs']['gold_validation']
            self.assertEqual(validation['status'], 'validated')
            self.assertEqual(validation['manifest_sha256'], sha(self.manifest))
            self.assertEqual(len(validation['assets']), 10)
            self.assertEqual(validation['schema_sha256'], sha(self.root / 'specs/contracts/business.schema.json'))
            self.assertIn('generator/integration.py', validation['validator_sources'])
            self.assertEqual(report['accounting']['outcomes'], {'missing': 2})

    def test_coordinated_wrong_gold_is_rejected_by_both_apis_and_cli(self):
        entry = self.data['samples'][0]
        for suffix in ('gold.json', 'labels.json'):
            path = self.root / entry['assets'][suffix]['path']
            value = read_json(path)
            if suffix == 'gold.json':
                self.assertEqual(value['total_amount'], '178000')
                value['total_amount'] = '0'
            else:
                value['/total_amount']['raw'] = '0 đ'
            path.write_bytes(encoded(value))
            entry['assets'][suffix]['sha256'] = sha(path)
        self.save()
        for evaluator, args in ((scalar_ocr.evaluate_files, self.predictions),
                                (extended.evaluate_files, {'control': self.predictions})):
            with self.subTest(evaluator=evaluator.__module__), self.assertRaisesRegex(
                    ValueError, 'd12-receipt-03: exact occurrence mismatch: /total_amount'):
                evaluator(self.root, self.manifest, args)
        for optimized in (False, True):
            for flag, value in (('--predictions', str(self.predictions)),
                                ('--candidate', 'control=' + str(self.predictions))):
                with self.subTest(optimized=optimized, flag=flag):
                    out = self.root / ('output-' + str(optimized) + flag)
                    run = subprocess.run([sys.executable, *(['-O'] if optimized else []), '-m',
                        'vietdoc.evaluation', '--root', str(self.root), '--manifest', str(self.manifest),
                        flag, value, '--output', str(out)], capture_output=True,
                        env=dict(os.environ, PYTHONPATH=str(ROOT / 'src')))
                    self.assertNotEqual(run.returncode, 0)
                    self.assertIn(b'exact occurrence mismatch: /total_amount', run.stderr)
                    self.assertFalse(out.exists())

    def test_metadata_schema_type_and_image_hash_fail_before_scoring(self):
        original = deepcopy(self.data)
        for key, value, reason in (('schema_id', 'bad', 'unsupported business schema'),
                                   ('row_count', 20, 'D1 row profile mismatch'),
                                   ('document_type', 'invoice', 'unsupported label pointer/format')):
            self.data = deepcopy(original)
            self.data['samples'][0][key] = value
            self.save()
            for evaluator, args in ((scalar_ocr.evaluate_files, self.predictions),
                                    (extended.evaluate_files, {'control': self.predictions})):
                with self.subTest(key=key, evaluator=evaluator.__module__), self.assertRaisesRegex(ValueError, reason):
                    evaluator(self.root, self.manifest, args)
        self.data = original
        self.data['samples'][0]['assets']['png']['sha256'] = '0' * 64
        self.save()
        with self.assertRaisesRegex(ValueError, 'hash mismatch: png'):
            scalar_ocr.load_gold(self.root, self.manifest)

    def test_prediction_version_duplicate_keys_and_truncated_json_are_rejected(self):
        original = self.predictions.read_bytes()
        cases = (
            ('wrong dataset version', encoded(dict(read_json(self.predictions), dataset_version='wrong')),
             'dataset version mismatch'),
            ('duplicate prediction key',
             original.replace(b'"predictions": []',
                              b'"predictions": [{"sample_id": "a", "sample_id": "b"}]'),
             'duplicate JSON key: sample_id'),
            ('truncated JSON', original.rstrip()[:-1], 'Expecting'),
        )
        for case, content, reason in cases:
            self.predictions.write_bytes(content)
            for evaluator, args in ((scalar_ocr.evaluate_files, self.predictions),
                                    (extended.evaluate_files, {'control': self.predictions})):
                with self.subTest(case=case, evaluator=evaluator.__module__), self.assertRaisesRegex(
                        ValueError, reason):
                    evaluator(self.root, self.manifest, args)

    def test_explicit_annotated_mode_cannot_bypass_known_renderer(self):
        with self.assertRaisesRegex(ValueError, 'gold mode mismatch'):
            self.evaluate_both(gold_mode='annotated')
        self.data['version'] = 'manual-annotations.v1'
        self.save()
        with self.assertRaisesRegex(ValueError, 'gold mode mismatch'):
            self.evaluate_both()
        for report in self.evaluate_both(gold_mode='annotated'):
            self.assertEqual(report['inputs']['gold_validation']['status'], 'unvalidated')
        code = ('import sys; sys.path.insert(0, sys.argv[1]); '
                'from vietdoc.evaluation.scalar_ocr import evaluate_files; from pathlib import Path; '
                'r=Path(sys.argv[2]); evaluate_files(r,r/"manifest.json",r/"predictions.json",gold_mode="annotated"); '
                'assert "PIL" not in sys.modules and "jsonschema" not in sys.modules')
        run = subprocess.run([sys.executable, '-I', '-S', '-c', code, str(ROOT / 'src'), str(self.root)],
                             capture_output=True)
        self.assertEqual(run.returncode, 0, run.stderr.decode())

    def test_wrong_gold_types_and_unknown_keys_reject_even_with_new_hashes(self):
        entry = self.data['samples'][0]
        path = self.root / entry['assets']['gold.json']['path']
        original = path.read_bytes()
        for key, value in (('total_amount', 178000.0), ('unexpected', 'value')):
            gold = json.loads(original)
            gold[key] = value
            path.write_bytes(encoded(gold))
            entry['assets']['gold.json']['sha256'] = sha(path)
            self.save()
            for evaluator, args in ((scalar_ocr.evaluate_files, self.predictions),
                                    (extended.evaluate_files, {'control': self.predictions})):
                with self.subTest(key=key, evaluator=evaluator.__module__), self.assertRaisesRegex(
                        ValueError, 'business schema/type mismatch'):
                    evaluator(self.root, self.manifest, args)

    def test_validation_runs_once_for_multiple_candidates(self):
        from vietdoc.data.generator import integration
        with patch.object(integration, 'check_sample', wraps=integration.check_sample) as check:
            extended.evaluate_files(self.root, self.manifest,
                                    {'a': self.predictions, 'b': self.predictions})
        self.assertEqual(check.call_count, 2)

    def test_pinned_candidates_preflight_before_any_scoring(self):
        first = self.predictions
        second = self.root / 'second.json'
        manifest_pin = sha(self.manifest)
        predictions = {'a': first, 'b': second}
        base = read_json(first)
        for changes, error in (
                ({}, 'input SHA-256 pin mismatch'),
                ({'dataset_manifest_sha256': '0' * 64}, 'prediction dataset pin mismatch'),
                ({'schema_sha256': '0' * 64}, 'prediction schema hash mismatch'),
                ({'candidate': 'a'}, 'prediction candidate name mismatch'),
                ({'ocr_index_sha256': 'mutable'}, 'invalid ocr_index_sha256'),
                ({'predictions': [{'sample_id': 'other', 'status': 'failed'}]},
                 'prediction ID outside evaluation population')):
            second.write_bytes(encoded(dict(base, **changes)))
            pins = {'a': sha(first), 'b': sha(second) if changes else '0' * 64}
            with self.subTest(changes=changes), patch.object(extended, 'evaluate') as score:
                with self.assertRaisesRegex(ValueError, error):
                    extended.evaluate_files(self.root, self.manifest, predictions,
                                            manifest_sha256=manifest_pin, prediction_sha256=pins)
                score.assert_not_called()
        with patch.object(scalar_ocr, 'asset_path') as load_asset:
            with self.assertRaisesRegex(ValueError, 'input SHA-256 pin mismatch'):
                extended.evaluate_files(self.root, self.manifest, {'a': first},
                                        manifest_sha256='0' * 64, prediction_sha256={'a': sha(first)})
            load_asset.assert_not_called()
        with self.assertRaisesRegex(ValueError, 'one SHA-256 per candidate'):
            extended.evaluate_files(self.root, self.manifest, predictions,
                                    manifest_sha256=manifest_pin, prediction_sha256={'a': sha(first)})

    def test_pinned_comparison_checks_ocr_index_even_with_matching_public_versions(self):
        pins = dict(dataset_version=self.data['version'], preprocess_version='fixture',
                    schema_version='urn:vietdoc:business:v1')
        candidates = {}
        for name, ocr_index in (('B0', 'a'), ('M0', 'a'), ('M1', 'b')):
            path = self.root / f'{name}.json'
            path.write_bytes(encoded(dict(read_json(self.predictions), **pins, candidate=name,
                                          ocr_index_sha256=ocr_index * 64)))
            candidates[name] = path
        result = extended.evaluate_files(self.root, self.manifest, candidates,
                                         manifest_sha256=sha(self.manifest),
                                         prediction_sha256={key: sha(p) for key, p in candidates.items()})
        self.assertFalse(result['comparison']['fair'])
        self.assertEqual([m['pin'] for m in result['comparison']['mismatches']], ['ocr_index_sha256'])
        self.assertEqual(set(result['reports']), set(candidates))

    def test_dev_selection_does_not_read_other_split_assets(self):
        self.data['version'] = 'manual-annotations.v1'
        dev, excluded = self.data['samples']
        dev['split'] = 'dev'
        excluded.update(split='final', assets={})
        self.save()
        options = dict(gold_mode='annotated', manifest_sha256=sha(self.manifest),
                       prediction_sha256={'fixture': sha(self.predictions)})
        candidates = {'fixture': self.predictions}
        with self.assertRaisesRegex(ValueError, 'requires --dev-only'):
            extended.evaluate_files(self.root, self.manifest, candidates, **options)
        bundle = extended.evaluate_files(self.root, self.manifest, candidates, dev_only=True, **options)
        self.assertEqual(bundle['freeze_record']['evaluation_population'],
                         {'selection': 'dev', 'sample_ids': [dev['sample_id']]})
        self.assertEqual(bundle['reports']['fixture']['accounting']['outcomes'], {'missing': 1})

    def test_final_selection_requires_pins_and_a_wholly_final_population(self):
        self.data['version'] = 'manual-annotations.v1'
        for entry in self.data['samples']:
            entry['split'] = 'final'
        self.save()
        options = dict(gold_mode='annotated', manifest_sha256=sha(self.manifest),
                       prediction_sha256={'fixture': sha(self.predictions)})
        result = extended.evaluate_files(self.root, self.manifest,
                                        {'fixture': self.predictions}, final_only=True, **options)
        self.assertEqual(result['freeze_record']['evaluation_population'],
                         {'selection': 'final', 'sample_ids': sorted(
                             s['sample_id'] for s in self.data['samples'])})
        for invalid in (dict(manifest_sha256=None), dict(dev_only=True)):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, 'final'):
                extended.evaluate_files(self.root, self.manifest, {'fixture': self.predictions},
                                        final_only=True, **dict(options, **invalid))
        for split in ('train', 'dev', None):
            self.data['samples'][0]['split'] = split
            self.save()
            with self.subTest(split=split), patch.object(scalar_ocr, 'asset_path') as read_asset:
                with self.assertRaisesRegex(ValueError, 'final-only'):
                    extended.evaluate_files(self.root, self.manifest, {'fixture': self.predictions},
                                            final_only=True, **dict(options,
                                                manifest_sha256=sha(self.manifest),
                                                prediction_sha256={'fixture': sha(self.predictions)}))
                read_asset.assert_not_called()

    def test_holdout_source_mixed_split_is_rejected_before_replay_reads_other_assets(self):
        from vietdoc.data.generator import holdout_source

        self.data.update(version=holdout_source.VERSION, purpose='rehearsal')
        self.data['samples'][0]['split'] = 'dev'
        self.data['samples'][1].update(split='final', assets={})
        self.save()
        with patch.object(holdout_source, 'verify') as replay:
            with self.assertRaisesRegex(ValueError, 'one declared split'):
                scalar_ocr.load_bundle(self.root, self.manifest,
                                       manifest_sha256=sha(self.manifest), dev_only=True)
            replay.assert_not_called()

    def test_pinned_cli_records_snapshot_hash_and_rejects_changed_file(self):
        output = self.root / 'report'
        prediction_pin = sha(self.predictions)
        command = [
            sys.executable, '-B', '-m', 'vietdoc.evaluation', '--root', str(self.root),
            '--manifest', str(self.manifest), '--manifest-sha256', sha(self.manifest),
            '--candidate', f'fixture={self.predictions}', '--prediction-sha256',
            f'fixture={prediction_pin}', '--output',
        ]
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
        subprocess.run(command + [str(output)], check=True, capture_output=True, env=env)
        report = read_json(output / 'fixture/report.json')
        self.assertEqual(report['inputs']['predictions_sha256'], prediction_pin)
        self.assertEqual(report['accounting']['outcomes'], {'missing': 2})
        self.predictions.write_bytes(self.predictions.read_bytes() + b'\n')
        rejected = self.root / 'rejected'
        result = subprocess.run(command + [str(rejected)], capture_output=True, env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'input SHA-256 pin mismatch', result.stderr)
        self.assertFalse(rejected.exists())

    def test_manifest_drift_during_validation_is_rejected(self):
        from vietdoc.data.generator import integration
        original = integration.check_sample
        def change_manifest(*args):
            result = original(*args)
            self.manifest.write_bytes(self.manifest.read_bytes() + b'\n')
            return result
        with patch.object(integration, 'check_sample', side_effect=change_manifest):
            with self.assertRaisesRegex(ValueError, 'manifest changed during validation'):
                scalar_ocr.evaluate_files(self.root, self.manifest, self.predictions)


if __name__ == '__main__':
    unittest.main()
