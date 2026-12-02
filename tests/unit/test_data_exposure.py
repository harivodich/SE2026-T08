"""Exposure identity/hash/lineage isolation; all holdout candidates are fictional metadata."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from vietdoc.data import exposure
from vietdoc.data.manifest import encoded, read_json, sha

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / 'tests/fixtures/d12/manifest.json'


class ExposureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = exposure.record(ROOT, FIXTURE, 'tests/fixtures/d12: exposed integration fixture')

    def candidate(self):
        # This is deliberately metadata only, with no claim of existing assets.
        return dict(sample_id='new-sample', base_id='new-base', family_id='new-family',
                    source_group='new-source', assignment_group='new-assignment',
                    content_sha256='a'*64, source_gold_sha256='b'*64,
                    assets={'png': {'sha256': 'c'*64}, 'gold.json': {'sha256': 'd'*64}})

    def test_real_fixture_capture_and_unknown_legacy_lineage_stays_null(self):
        self.assertEqual(len(self.ledger['entries']), 2)
        self.assertEqual(self.ledger['version'], exposure.VERSION)
        for entry in self.ledger['entries']:
            self.assertIsNone(entry['source_group'])
            self.assertIsNone(entry['assignment_group'])
        before = deepcopy(self.ledger)
        result = exposure.check([self.ledger], [self.candidate()])
        self.assertEqual(result['status'], 'no_known_exposure_overlap')
        self.assertEqual(self.ledger, before)

    def test_renaming_ids_cannot_hide_image_gold_or_known_lineage_overlap(self):
        known = deepcopy(self.ledger)
        known['entries'][0].update(source_group='exposed-source', assignment_group='exposed-assignment',
                                   content_sha256='e'*64, source_gold_sha256='f'*64)
        entry = known['entries'][0]
        for key in exposure.IDENTITIES + exposure.HASHES:
            with self.subTest(key=key):
                sample = self.candidate()
                if key in ('png_sha256', 'gold_sha256'):
                    sample['assets']['png' if key == 'png_sha256' else 'gold.json']['sha256'] = entry[key]
                else:
                    sample[key] = entry[key]
                with self.assertRaisesRegex(ValueError, 'exposed candidate metadata'):
                    exposure.check([known], [sample])

    def test_bad_versions_empty_inventory_duplicate_ids_and_hashes_rejected(self):
        bad = deepcopy(self.ledger)
        bad['version'] = 'other'
        with self.assertRaisesRegex(ValueError, 'unsupported exposure ledger'):
            exposure.check([bad], [self.candidate()])
        for samples, message in [([], 'nonempty candidate'), ([self.candidate()]*2, 'duplicate candidate')]:
            with self.assertRaisesRegex(ValueError, message):
                exposure.check([self.ledger], samples)
        bad = deepcopy(self.ledger)
        bad['entries'].append(deepcopy(bad['entries'][0]))
        with self.assertRaisesRegex(ValueError, 'duplicate sample ID'):
            exposure.check([bad], [self.candidate()])
        sample = self.candidate()
        sample['assets']['png']['sha256'] = 'not-a-hash'
        with self.assertRaisesRegex(ValueError, 'invalid exposure hash'):
            exposure.check([self.ledger], [sample])

    def test_opened_holdout_layout_cannot_be_reused_under_a_new_family_name(self):
        from vietdoc.data.generator.holdout_rendering import catalog

        for layout in catalog()+catalog(layout_revision=2)+catalog(layout_revision=3):
            with self.subTest(family=layout['family_id']):
                known = deepcopy(self.ledger)
                known['entries'][0]['family_id'] = layout['family_id']
                sample = self.candidate()
                sample['document_type'] = layout['document_type']
                renamed = dict(layout, family_id=sample['family_id'], source_group=sample['source_group'])
                with self.assertRaisesRegex(ValueError, 'exposed layout structure'):
                    exposure.check([known], [sample], layouts={sample['family_id']: renamed})

    def test_verified_fully_masked_gold_alias_does_not_hide_source_exposure(self):
        known = deepcopy(self.ledger)
        known['entries'][0].update(content_sha256='e'*64, source_gold_sha256='f'*64)
        sample = self.candidate()
        sample.update(quality='unreadable', label_statuses={'obscured': 5, 'absent': 1})
        sample['assets']['gold.json']['sha256'] = known['entries'][0]['gold_sha256']
        with self.assertRaisesRegex(ValueError, 'exposed candidate'):
            exposure.check([known], [sample])
        result = exposure.check([known], [sample], masked_gold_ids={sample['sample_id']})
        self.assertEqual(result['masked_annotation_hash_aliases'], [dict(sample_id=sample['sample_id'],
            gold_sha256=known['entries'][0]['gold_sha256'], ledger_references=[known['reference']])])
        self.assertEqual(result['status'], 'no_known_source_exposure_overlap')
        for key in ('png_sha256', 'source_gold_sha256', 'content_sha256', 'family_id'):
            changed = deepcopy(sample)
            if key == 'png_sha256':
                changed['assets']['png']['sha256'] = known['entries'][0][key]
            else:
                changed[key] = known['entries'][0][key]
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'exposed candidate'):
                exposure.check([known], [changed], masked_gold_ids={sample['sample_id']})
        for changes in (dict(quality='clean'), dict(label_statuses={'present': 1, 'obscured': 5}),
                        dict(source_gold_sha256=None), dict(content_sha256=None),
                        dict(label_statuses={'obscured': 5, 'unlabeled': 1}), dict(label_statuses={'absent': 6})):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, 'exposed candidate'):
                exposure.check([known], [dict(sample, **changes)], masked_gold_ids={sample['sample_id']})

    def test_verified_crop_with_no_visible_labels_can_share_empty_gold_only(self):
        known = deepcopy(self.ledger)
        known['entries'][0].update(content_sha256='e'*64, source_gold_sha256='f'*64)
        sample = self.candidate()
        sample.update(quality='content-loss', label_statuses={'obscured': 3, 'absent': 2})
        sample['assets']['gold.json']['sha256'] = known['entries'][0]['gold_sha256']
        proof = {sample['sample_id']}
        with self.assertRaisesRegex(ValueError, 'exposed candidate'):
            exposure.check([known], [sample])
        result = exposure.check([known], [sample], masked_gold_ids=proof)
        self.assertEqual(result['status'], 'no_known_source_exposure_overlap')
        for statuses in ({'present': 1, 'obscured': 2, 'absent': 2},
                         {'unlabeled': 1, 'obscured': 3, 'absent': 1}):
            with self.subTest(statuses=statuses), self.assertRaisesRegex(ValueError, 'exposed candidate'):
                exposure.check([known], [dict(sample, label_statuses=statuses)], masked_gold_ids=proof)
        for key in ('png_sha256', 'source_gold_sha256', 'content_sha256', 'family_id'):
            leaked = deepcopy(sample)
            if key == 'png_sha256':
                leaked['assets']['png']['sha256'] = known['entries'][0][key]
            else:
                leaked[key] = known['entries'][0][key]
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'exposed candidate'):
                exposure.check([known], [leaked], masked_gold_ids=proof)

    def test_layout_copies_rejected_even_with_new_lineage_and_cosmetics(self):
        sample = dict(self.candidate(), document_type='receipt')
        layout = dict(document_type='receipt', source_group=sample['source_group'],
                      header=' Stacked ', totals='BELOW  TABLE',
                      columns=['description', 'quantity', 'unit', 'unit_price', 'line_total'],
                      font='new font')
        profiles = {sample['family_id']: layout}
        self.assertEqual(exposure.check([self.ledger], [sample])['status'], 'no_known_exposure_overlap')
        ledgers = [self.ledger, read_json(ROOT / 'datasets/manifests/d22-exposure-20261123.json')]
        with self.assertRaisesRegex(ValueError, 'exposed layout structure.*receipt-f00.*receipt-layout-0'):
            exposure.check(ledgers, [sample], layouts=profiles)

        layout['totals'] = 'beside item table'
        result = exposure.check(ledgers, [sample], layouts=profiles)
        self.assertEqual(result['layout_check']['candidate_families'], 1)
        self.assertEqual(result['layout_check']['profiled_exposed_families'], 22)
        self.assertEqual(result['layout_check']['unprofiled_exposed_families'], [])
        layout['source_group'] = 'unrelated-group'
        with self.assertRaisesRegex(ValueError, 'layout lineage mismatch'):
            exposure.check(ledgers, [sample], layouts=profiles)
        with self.assertRaisesRegex(ValueError, 'cover exactly the candidate families'):
            exposure.check(ledgers, [sample], layouts={})

    def test_cli_layout_audit_requires_matching_ledger_pins(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            sample = dict(self.candidate(), document_type='receipt')
            profiles = {sample['family_id']: dict(
                document_type='receipt', source_group=sample['source_group'], header='left-right blocks',
                totals='beside item table', columns=['description', 'quantity', 'unit', 'unit_price', 'line_total'])}
            ledger, manifest, layouts = (base / name for name in ('ledger.json', 'manifest.json', 'layouts.json'))
            ledger.write_bytes(encoded(self.ledger))
            manifest.write_bytes(encoded({'samples': [sample]}))
            layouts.write_bytes(encoded(profiles))
            command = [sys.executable, '-B', '-m', 'vietdoc.data.exposure', 'check', '--ledger', str(ledger),
                       '--manifest', str(manifest), '--layouts', str(layouts), '--output', str(base / 'report.json')]
            for arguments, message in (([], b'pin for every exposure ledger'),
                                       (['--ledger-sha256', '0' * 64], b'ledger SHA-256 pins mismatch')):
                run = subprocess.run(command + arguments, capture_output=True)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(message, run.stderr)
                self.assertFalse((base / 'report.json').exists())
            subprocess.run(command + ['--ledger-sha256', sha(ledger)], capture_output=True, check=True)
            result = read_json(base / 'report.json')['layout_check']
            self.assertEqual(result['profiled_exposed_families'], 2)
            self.assertEqual(result['unprofiled_exposed_families'], [])

    def test_normal_optimized_cli_rejects_exposed_without_output_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ledger = base / 'ledger.json'
            ledger.write_bytes(encoded(self.ledger))
            for optimized in (False, True):
                output = base / str(optimized) / 'preflight.json'
                run = subprocess.run([sys.executable, *(['-O'] if optimized else []), '-m',
                    'vietdoc.data.exposure', 'check', '--ledger', str(ledger), '--manifest', str(FIXTURE),
                    '--output', str(output)], capture_output=True)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(b'exposed candidate metadata', run.stderr)
                self.assertFalse(output.parent.exists())
            output = base / 'existing.json'
            output.write_bytes(b'keep')
            with self.assertRaisesRegex(ValueError, 'output already exists'):
                exposure.publish(output, {})
            self.assertEqual(output.read_bytes(), b'keep')


if __name__ == '__main__':
    unittest.main()
