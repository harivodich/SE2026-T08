"""Rehearsal source assets only; never generate actual final for tests."""
from pathlib import Path
import hashlib
import shutil
import tempfile
import unittest
from unittest.mock import patch

from vietdoc.data import exposure, holdout_packet
from vietdoc.data.generator import holdout_source
from vietdoc.data.manifest import encoded, read_json, sha
from vietdoc.evaluation import scalar_ocr

ROOT = Path(__file__).resolve().parents[2]


class HoldoutSourceTest(unittest.TestCase):
    def test_v10_value_domain_is_bound_to_the_new_layouts(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'dataset'
            options = dict(seed=879, bases_per_family=1, dataset_version='r6-unit-test',
                           purpose='rehearsal', layout_revision=5, recipe_revision=2)
            with self.assertRaisesRegex(ValueError, 'independent value domain'):
                holdout_source.build(ROOT, output, value_revision=2, **options)
            self.assertFalse(output.exists())
            self.assertNotEqual(holdout_source.VALUE_DOMAIN['date_start'], holdout_source.V10_VALUE_DOMAIN['date_start'])
            self.assertNotEqual(holdout_source.VALUE_DOMAIN['unit_price_offset'], holdout_source.V10_VALUE_DOMAIN['unit_price_offset'])

    def test_revision4_source_semantic_replay_and_nine_ledger_guard(self):
        from vietdoc.evaluation import extended
        from vietdoc.data.generator import holdout_rendering
        self.assertEqual(len(holdout_packet.LEDGER_PINS_R4),9)
        self.assertTrue(holdout_packet.LEDGER_PINS_R3 < holdout_packet.LEDGER_PINS_R4)
        self.assertIn('ded8d2ad519791257b39fe70dcf902fe8d91b86a0f61fe960bb5b662b931272d',holdout_packet.LEDGER_PINS_R4)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);schema=root/holdout_packet.SCHEMA;schema.parent.mkdir(parents=True)
            shutil.copyfile(ROOT/holdout_packet.SCHEMA,schema)
            manifest=holdout_source.build(ROOT,root/'dataset',seed=9971,bases_per_family=1,
                dataset_version='revision4-unit-only-not-final',purpose='rehearsal',layout_revision=4,recipe_revision=2,value_revision=2)
            path=root/'dataset/manifest.json'
            self.assertEqual(manifest['plan']['layout_revision'],4)
            self.assertEqual(manifest['plan']['value_revision'],2)
            self.assertEqual(manifest['plan']['value_domain'],holdout_source.VALUE_DOMAIN)
            dates=[]
            for sample in manifest['samples']:
                if sample['quality'] == 'clean':
                    gold=read_json(root/'dataset'/sample['assets']['gold.json']['path'])
                    dates.append(gold['transaction_date' if sample['document_type']=='receipt' else 'issue_date'])
            self.assertEqual(len(set(dates)),4)
            self.assertTrue(all(day.startswith('2027-') for day in dates))
            actual,selected,_,validation=extended.load_bundle(root,path,manifest_sha256=sha(path),dev_only=True)
            self.assertEqual(actual,manifest);self.assertEqual(len(selected),16)
            self.assertTrue(validation['source_replay']['semantic_replay'])
            self.assertTrue(all(s['template_id'].endswith('holdout-layouts-v4') for s in manifest['samples']))
            for key,value in [('value_revision',1),('value_domain',dict(holdout_source.VALUE_DOMAIN,date_start='2026-01-01'))]:
                forged=dict(manifest,plan=dict(manifest['plan'],**{key:value}))
                path.write_bytes(encoded(forged))
                with patch.object(holdout_source,'build',return_value=manifest),self.assertRaisesRegex(ValueError,'producer pins mismatch'):
                    holdout_source.verify(ROOT,path)
            path.write_bytes(encoded(manifest))
            manifest['plan']['layout_revision']=3;path.write_bytes(encoded(manifest))
            with self.assertRaisesRegex(ValueError,'source plan|replay'):holdout_source.verify(ROOT,path)
        schema=read_json(ROOT/holdout_packet.SCHEMA)
        manifest=dict(schema_sha256='a'*64,samples=[],version='vietdoc.holdout-source.v2',plan=dict(layout_revision=4))
        review=dict(ledgers={f'ledger-{i}.json':v for i,v in enumerate(sorted(holdout_packet.LEDGER_PINS_R3))})
        with patch.object(holdout_packet,'_read',side_effect=[manifest,review,schema]), \
             patch.object(holdout_packet,'_file',return_value=Path('unused')), \
             patch.object(holdout_packet,'_file_sha',return_value='a'*64):
            with self.assertRaisesRegex(ValueError,'nine pinned exposure ledgers'):
                holdout_packet._inventory(Path('.'),'holdout')

    def test_revision3_pins_opened_final_and_latest_development_cohort(self):
        opened = ROOT/'datasets/manifests/v1-final-r2-exposure-20261202.json'
        development = ROOT/'datasets/manifests/v1-r3-development-exposure-20261202.json'
        ledger = read_json(development)
        self.assertEqual(ledger['classification'], 'exposed_integration')
        self.assertEqual(len(ledger['entries']), 80)
        required = holdout_packet.LEDGER_PINS_R2 | {sha(opened), sha(development)}
        self.assertEqual(len(required), 8)
        self.assertEqual(holdout_packet.LEDGER_PINS_R3, required)

    def test_revision3_rejects_seven_ledgers_which_omit_new_DEV(self):
        schema = read_json(ROOT/holdout_packet.SCHEMA)
        manifest = dict(schema_sha256='a'*64, samples=[], version='vietdoc.holdout-source.v2',
                        plan=dict(layout_revision=3))
        pins = holdout_packet.LEDGER_PINS_R2 | {sha(ROOT/'datasets/manifests/v1-final-r2-exposure-20261202.json')}
        review = dict(ledgers={f'ledger-{i}.json': value for i, value in enumerate(sorted(pins))})
        with patch.object(holdout_packet, '_read', side_effect=[manifest, review, schema]), \
             patch.object(holdout_packet, '_file', return_value=Path('unused')), \
             patch.object(holdout_packet, '_file_sha', return_value='a'*64):
            with self.assertRaisesRegex(ValueError, 'eight pinned exposure ledgers'):
                holdout_packet._inventory(Path('.'), 'holdout')

    def test_revision3_build_replays_through_existing_v2_evaluator_boundary(self):
        from vietdoc.evaluation import extended
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            schema=root/holdout_packet.SCHEMA;schema.parent.mkdir(parents=True)
            shutil.copyfile(ROOT/holdout_packet.SCHEMA,schema)
            manifest=holdout_source.build(ROOT,root/'dataset',seed=9971,bases_per_family=1,
                dataset_version='revision3-unit-only-not-final',purpose='rehearsal',layout_revision=3,recipe_revision=2)
            path=root/'dataset/manifest.json'
            self.assertEqual(manifest['version'],'vietdoc.holdout-source.v2')
            self.assertEqual(manifest['plan']['layout_revision'],3)
            self.assertEqual({f['family_id'] for f in manifest['families']},
                             {f'{kind}-h{i:02}' for kind in ('receipt','invoice') for i in (5,6)})
            self.assertTrue(all(s['template_id'].endswith('holdout-layouts-v3') for s in manifest['samples']))
            actual,selected,_,validation=extended.load_bundle(root,path,manifest_sha256=sha(path),dev_only=True)
            self.assertEqual(actual,manifest)
            self.assertEqual(len(selected),16)
            self.assertTrue(validation['source_replay']['semantic_replay'])
            manifest['plan']['layout_revision']=2
            path.write_bytes(encoded(manifest))
            with self.assertRaisesRegex(ValueError,'source plan|replay'):
                holdout_source.verify(ROOT,path)

    def test_revision3_custody_fixture_replays_producer_with_eight_ledgers(self):
        # Tiny fictional custody fixture; never a candidate or final population.
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);source=base/'source'
            schema=source/holdout_packet.SCHEMA;schema.parent.mkdir(parents=True)
            shutil.copyfile(ROOT/holdout_packet.SCHEMA,schema)
            manifest=holdout_source.build(ROOT,source/'dataset',seed=9971,bases_per_family=1,
                dataset_version='revision3-custody-unit-only',purpose='holdout',layout_revision=3,recipe_revision=2)
            (source/'layouts.json').write_bytes(encoded({f['family_id']:f for f in manifest['families']}))
            ledgers={}
            for i in range(8):
                entry=dict(exposure.identity(manifest['samples'][0]))
                for key in exposure.IDENTITIES:entry[key]=f'old-{i}-{key.replace("_","-")}'
                entry['family_id']={6:'receipt-h03',7:'invoice-h04'}.get(i,f'receipt-f{i:02}')
                for key in exposure.HASHES:entry[key]=hashlib.sha256(f'old-{i}-{key}'.encode()).hexdigest()
                name=f'old-ledger-{i}.json'
                (source/name).write_bytes(encoded(dict(version=exposure.VERSION,classification='exposed_integration',reference=f'fictional ledger{i}',entries=[entry])))
                ledgers[name]=sha(source/name)
            review=dict(sample_ids=[s['sample_id'] for s in manifest['samples']],source_reference='unit fixture only, no final-open approval',ledgers=ledgers)
            (source/'review.json').write_bytes(encoded(review))
            pins=set(ledgers.values())
            with patch.object(holdout_packet,'LEDGER_PINS_R3',pins), \
                 patch.object(holdout_source,'verify',wraps=holdout_source.verify) as replay:
                packed=holdout_packet.pack(source,base/'packet',purpose='holdout')
                self.assertGreaterEqual(replay.call_count,2)
                received=holdout_packet.verify(base/'packet',base/'received',transfer_sha256=packed['transfer_sha256'])
                self.assertTrue(received['verified'])
            review['ledgers'].pop('old-ledger-7.json')
            (source/'review.json').write_bytes(encoded(review))
            with patch.object(holdout_packet,'LEDGER_PINS_R3',pins):
                with self.assertRaisesRegex(ValueError,'eight pinned exposure ledgers'):
                    holdout_packet.pack(source,base/'rejected-packet',purpose='holdout')
            self.assertFalse((base/'rejected-packet').exists())

    def test_revision3_custody_rejects_missing_or_changed_opened_R2_ledger(self):
        schema=read_json(ROOT/holdout_packet.SCHEMA)
        manifest=dict(schema_sha256='a'*64,samples=[],version='vietdoc.holdout-source.v2',plan=dict(layout_revision=3))
        for pins in (holdout_packet.LEDGER_PINS_R2,holdout_packet.LEDGER_PINS_R2|{'f'*64}):
            with self.subTest(pins=len(pins)):
                review=dict(ledgers={f'ledger-{i}.json':value for i,value in enumerate(sorted(pins))})
                with patch.object(holdout_packet,'_read',side_effect=[manifest,review,schema]), \
                     patch.object(holdout_packet,'_file',return_value=Path('unused')), \
                     patch.object(holdout_packet,'_file_sha',return_value='a'*64):
                    with self.assertRaisesRegex(ValueError,'eight pinned exposure ledgers'):
                        holdout_packet._inventory(Path('.'),'holdout')

    def test_revision2_evaluator_uses_manifest_assets_and_semantic_replay(self):
        from vietdoc.evaluation import extended

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            schema = root / holdout_packet.SCHEMA
            schema.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / holdout_packet.SCHEMA, schema)
            manifest = holdout_source.build(ROOT, root / 'dataset', seed=9773,
                bases_per_family=1, dataset_version='v2-evaluator-unit-only',
                purpose='rehearsal', layout_revision=2, recipe_revision=2)
            path = root / 'dataset/manifest.json'
            first = manifest['samples'][0]
            # A misleading file beside the custody root must never win path resolution.
            (root / first['assets']['gold.json']['path']).write_bytes(b'{}\n')
            with patch.object(holdout_source, 'verify', wraps=holdout_source.verify) as replay:
                actual, selected, _, validation = extended.load_bundle(
                    root, path, manifest_sha256=sha(path), dev_only=True)
            self.assertEqual(actual, manifest)
            self.assertEqual(len(selected), 16)
            self.assertEqual(validation['status'], 'validated')
            self.assertEqual(validation['validator_version'], 'vietdoc.holdout-source.v2')
            self.assertTrue(validation['source_replay']['semantic_replay'])
            replay.assert_called_once_with(root, path)
            self.assertEqual(selected[0]['gold'], read_json(
                root / 'dataset' / first['assets']['gold.json']['path']))
            self.assertGreater(selected[0]['canonical_dimensions'][0], 0)
            with self.assertRaisesRegex(ValueError, 'gold mode mismatch'):
                extended.load_bundle(root, path, gold_mode='annotated')
            manifest['samples'][0]['value_seed'] += 1
            path.write_bytes(encoded(manifest))
            with self.assertRaisesRegex(ValueError, 'source plan'):
                extended.load_bundle(root, path, manifest_sha256=sha(path), dev_only=True)

    def test_revision2_custody_replays_producer_and_blocks_unknown_exposed_layouts(self):
        # A fixed 16-frame custody fixture, never candidate/final model input.
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source = base/'source'
            schema = source/holdout_packet.SCHEMA
            schema.parent.mkdir(parents=True)
            shutil.copyfile(ROOT/holdout_packet.SCHEMA, schema)
            manifest = holdout_source.build(ROOT, source/'dataset', seed=11, bases_per_family=1,
                dataset_version='unit-custody-not-a-final-population', purpose='holdout', layout_revision=2)
            (source/'layouts.json').write_bytes(encoded({f['family_id']: f for f in manifest['families']}))
            ledgers = {}
            for i in range(6):
                name = f'fixture-ledger-{i}.json'
                prior = dict(exposure.identity(manifest['samples'][0]))
                for key in exposure.IDENTITIES:
                    prior[key] = f'prior-{i}-{key.replace("_", "-")}'
                prior['family_id'] = f'receipt-f{i:02}'
                for key in exposure.HASHES:
                    prior[key] = hashlib.sha256(f'prior-{i}-{key}'.encode()).hexdigest()
                if i == 0:
                    crop = next(s for s in manifest['samples'] if s['family_id'] == 'receipt-h04'
                                and s['augmentation']['name'] == 'crop')
                    self.assertEqual(crop['label_statuses'].get('present', 0), 0)
                    prior['gold_sha256'] = crop['assets']['gold.json']['sha256']
                (source/name).write_bytes(encoded(dict(version=exposure.VERSION,
                    classification='exposed_integration', reference=f'fictional unit source {i}', entries=[prior])))
                ledgers[name] = sha(source/name)
            review = dict(sample_ids=[s['sample_id'] for s in manifest['samples']],
                source_reference='renderer/custody unit fixture, no model or final acceptance', ledgers=ledgers)
            (source/'review.json').write_bytes(encoded(review))
            with patch.object(holdout_packet, 'LEDGER_PINS_R2', set(ledgers.values())), \
                 patch.object(holdout_source, 'verify', wraps=holdout_source.verify) as replay:
                packed = holdout_packet.pack(source, base/'packet', purpose='holdout')
                aliases = read_json(base/'packet/transfer.json')['leakage']['masked_annotation_hash_aliases']
                self.assertIn(crop['sample_id'], {entry['sample_id'] for entry in aliases})
                packed_calls = list(replay.call_args_list)
                source_manifest = (source/holdout_packet.MANIFEST).resolve()
                replayed_manifests = [Path(call.args[1]).resolve() for call in packed_calls]
                self.assertIn(source_manifest, replayed_manifests)
                self.assertTrue(any(path != source_manifest for path in replayed_manifests))
                checked = holdout_packet.verify(base/'packet', base/'received', transfer_sha256=packed['transfer_sha256'])
                self.assertTrue(checked['verified'])
                self.assertGreater(replay.call_count, len(packed_calls))
            from PIL import Image
            image_path = source/'dataset'/crop['assets']['png']['path']
            original_png = image_path.read_bytes()
            with Image.open(image_path) as image:
                changed = image.convert('RGB')
                changed.putpixel((0, 0), (0, 0, 0))
                changed.save(image_path, format='PNG')
            try:
                with self.assertRaisesRegex(ValueError, 'pixel replay mismatch'):
                    holdout_packet._verify_masked_variants(source, manifest, {crop['sample_id']})
            finally:
                image_path.write_bytes(original_png)
            forged = read_json(source/holdout_packet.MANIFEST)
            visible = next(s for s in forged['samples'] if s['augmentation']['name'] == 'crop'
                           and s['label_statuses'].get('present', 0) > 0)
            visible['label_statuses'] = {'obscured': sum(visible['label_statuses'].values())}
            with self.assertRaisesRegex(ValueError, 'status counts mismatch'):
                holdout_packet._verify_masked_variants(source, forged, {visible['sample_id']})
            unknown = dict(exposure.identity(manifest['samples'][0]), family_id='unknown-physical-layout',
                sample_id='old-id', base_id='old-base', source_group='old-source', assignment_group='old-group',
                source_gold_sha256='1'*64, content_sha256='2'*64, png_sha256='3'*64, gold_sha256='4'*64)
            name = 'fixture-ledger-0.json'
            ledger = read_json(source/name)
            ledger['entries'] = [unknown]
            (source/name).write_bytes(encoded(ledger))
            review['ledgers'][name] = sha(source/name)
            (source/'review.json').write_bytes(encoded(review))
            with patch.object(holdout_packet, 'LEDGER_PINS_R2', set(review['ledgers'].values())):
                with self.assertRaisesRegex(ValueError, 'unknown exposed physical layout'):
                    holdout_packet.pack(source, base/'rejected-packet', purpose='holdout')
            self.assertFalse((base/'rejected-packet').exists())

    def test_explicit_revision2_replays_and_rejects_downgraded_plan(self):
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder)/'source'
            manifest = holdout_source.build(ROOT, destination, seed=9773, bases_per_family=1,
                dataset_version='revision2-renderer-only-unit', purpose='rehearsal', layout_revision=2)
            self.assertEqual(manifest['version'], 'vietdoc.holdout-source.v2')
            self.assertEqual(manifest['plan']['layout_revision'], 2)
            self.assertEqual({s['split'] for s in manifest['samples']}, {'dev'})
            self.assertEqual({f['family_id'] for f in manifest['families']},
                {f'{kind}-h{i:02}' for kind in ('receipt','invoice') for i in (3,4)})
            self.assertTrue(all(s['template_id'].endswith('holdout-layouts-v2') for s in manifest['samples']))
            self.assertTrue(holdout_source.verify(ROOT, destination/'manifest.json')['semantic_replay'])
            manifest['plan']['layout_revision'] = 1
            (destination/'manifest.json').write_bytes(encoded(manifest))
            with self.assertRaisesRegex(ValueError, 'revision'):
                holdout_source.verify(ROOT, destination/'manifest.json')

    def test_new_physical_source_passes_custody_asset_qa_and_repeats_exact_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            schema = root / holdout_packet.SCHEMA
            schema.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / holdout_packet.SCHEMA, schema)
            arguments = dict(seed=7331, bases_per_family=1,
                             dataset_version='rehearsal-layout-unit', purpose='rehearsal')
            manifest = holdout_source.build(ROOT, root / 'dataset', **arguments)
            repeated = holdout_source.build(ROOT, root / 'repeat', **arguments)
            self.assertEqual(manifest, repeated)
            self.assertEqual(len(manifest['samples']), 16)
            self.assertEqual({s['split'] for s in manifest['samples']}, {'dev'})
            for sample in manifest['samples']:
                for asset in sample['assets'].values():
                    self.assertEqual(sha(root / 'dataset' / asset['path']), asset['sha256'])
                    self.assertEqual(sha(root / 'repeat' / asset['path']), asset['sha256'])
            layouts = {f['family_id']: f for f in manifest['families']}
            (root / 'layouts.json').write_bytes(encoded(layouts))
            ledger = root / 'exposed.json'
            shutil.copyfile(ROOT / 'datasets/manifests/d12-exposure-20261123.json', ledger)
            (root / 'review.json').write_bytes(encoded(dict(
                sample_ids=[s['sample_id'] for s in manifest['samples']],
                source_reference='automated fictional rehearsal; no human or final acceptance',
                ledgers={ledger.name: sha(ledger)})))
            # An independently rendered unreadable target can share a historical null annotation.
            known = read_json(ledger)
            unreadable = next(s for s in manifest['samples'] if s['quality'] == 'unreadable')
            entry = dict(exposure.identity(unreadable), sample_id='old-sample', base_id='old-base',
                         family_id='old-family', source_group='old-source', assignment_group='old-group',
                         png_sha256='1'*64, source_gold_sha256='2'*64, content_sha256='3'*64)
            known['entries'].append(entry)
            ledger.write_bytes(encoded(known))
            review = read_json(root/'review.json')
            review['ledgers'][ledger.name] = sha(ledger)
            (root/'review.json').write_bytes(encoded(review))
            with self.assertRaisesRegex(ValueError, 'exposed candidate'):
                exposure.check([known], manifest['samples'])
            with patch('vietdoc.data.generator.augmentation.augment', side_effect=ValueError('source replay failed')):
                with self.assertRaisesRegex(ValueError, 'source replay failed'):
                    holdout_packet.pack(root, root/'rejected', purpose='rehearsal')
            self.assertFalse((root/'rejected').exists())
            result = holdout_packet.pack(root, root / 'packet', purpose='rehearsal')
            transfer = read_json(root/'packet/transfer.json')
            self.assertTrue(transfer['leakage']['masked_annotation_source_replay']['semantic_replay'])
            self.assertIn(unreadable['sample_id'], [r['sample_id'] for r in
                transfer['leakage']['masked_annotation_hash_aliases']])
            checked = holdout_packet.verify(root / 'packet', root / 'received',
                                            transfer_sha256=result['transfer_sha256'])
            self.assertTrue(checked['verified'])
            self.assertEqual(checked['counts']['bases'], 4)
            checked_source = holdout_source.verify(ROOT, root / 'dataset/manifest.json')
            self.assertTrue(checked_source['semantic_replay'])
            _, selected, _, validation = scalar_ocr.load_bundle(
                root, root / 'dataset/manifest.json', manifest_sha256=sha(root / 'dataset/manifest.json'),
                dev_only=True)
            self.assertEqual(len(selected), 16)
            self.assertEqual(validation['status'], 'validated')
            # Coordinating gold and its checksum cannot change the source plan.
            manifest['samples'][0]['value_seed'] += 1
            (root / 'dataset/manifest.json').write_bytes(encoded(manifest))
            with self.assertRaisesRegex(ValueError, 'source plan'):
                holdout_source.verify(ROOT, root / 'dataset/manifest.json')
            with self.assertRaisesRegex(ValueError, 'already exists'):
                holdout_source.build(ROOT, root / 'dataset', **arguments)

    def test_invalid_plan_fails_before_creating_assets(self):
        with tempfile.TemporaryDirectory() as folder:
            for overrides in (dict(purpose='unknown'), dict(bases_per_family=0),
                              dict(seed=True), dict(dataset_version='../escape')):
                output = Path(folder) / 'absent'
                kwargs = dict(seed=1, bases_per_family=1, purpose='rehearsal', dataset_version='unit')
                with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                    holdout_source.build(ROOT, output, **dict(kwargs, **overrides))
                self.assertFalse(output.exists())


class ZeroRowCropRecipeTest(unittest.TestCase):
    def fixture(self, value):
        from PIL import Image, ImageDraw
        image = Image.new('RGB', (220, 260), 'white')
        ImageDraw.Draw(image).text((12, 134), value, fill='black')
        geometry = dict(page=0, width=220, height=260, regions=[
            dict(text=value, pointer='/merchant_name', page=0, bbox_px=[12, 134, 130, 150])])
        payload = dict(merchant_name=value, date=None, time=None, total_amount=None, items=[])
        return image, geometry, payload

    def test_zero_rows_preserve_distinct_source_values_and_geometry(self):
        from vietdoc.data.generator.augmentation import augment
        base = next(p for p in holdout_source.VARIANTS if p['name'] == 'crop')
        old_pixels, new_pixels = [], []
        for value in ('Fictional A', 'Fictional B', 'Fictional C'):
            image, geometry, payload = self.fixture(value)
            old_pixels.append(augment(image, geometry, payload, base, 31)[0].tobytes())
            policy = holdout_source.resolved_policy(base, 0, geometry, recipe_revision=2)
            self.assertEqual(policy['crop'], [0, 132, 0, 0])
            raster, gold, labels, regions, transcript = augment(image, geometry, payload, policy, 31)
            new_pixels.append(raster.tobytes())
            self.assertEqual(gold, payload)
            self.assertEqual(labels['/merchant_name']['status'], 'present')
            self.assertIn(value, transcript)
            self.assertEqual(regions['regions'][0]['bbox_px'], [12, 2, 130, 18])
            self.assertEqual(regions['transform']['canonical_to_source'], [1, 0, 0, 0, 1, 132])
        self.assertEqual(len(set(old_pixels)), 1)  # Repro: fixed crop erases all distinguishing content.
        self.assertEqual(len(set(new_pixels)), 3)
        self.assertEqual(base['crop'], [0, 180, 0, 0])

    def test_legacy_other_variants_and_nonempty_tables_unchanged(self):
        _, geometry, _ = self.fixture('Fictional A')
        for policy in holdout_source.VARIANTS:
            for rows in (0, 1, 3, 12, 30):
                self.assertEqual(holdout_source.resolved_policy(policy, rows, geometry, recipe_revision=1), policy)
                if rows or policy['name'] != 'crop':
                    self.assertEqual(holdout_source.resolved_policy(policy, rows, geometry, recipe_revision=2), policy)

    def test_invalid_recipe_or_source_geometry_rejected(self):
        _, geometry, _ = self.fixture('Fictional A')
        policy = next(p for p in holdout_source.VARIANTS if p['name'] == 'crop')
        for revision in (True, 0, 3):
            with self.subTest(revision=revision), self.assertRaisesRegex(ValueError, 'recipe revision'):
                holdout_source.resolved_policy(policy, 0, geometry, recipe_revision=revision)
        for box in (None, [12, -1, 130, 150], [12, 150, 130, 134], [12, float('nan'), 130, 150]):
            bad = dict(geometry, regions=[dict(geometry['regions'][0], bbox_px=box)])
            with self.subTest(box=box), self.assertRaisesRegex(ValueError, 'scalar geometry'):
                holdout_source.resolved_policy(policy, 0, bad, recipe_revision=2)
        with self.assertRaisesRegex(ValueError, 'scalar geometry'):
            holdout_source.resolved_policy(policy, 0, dict(geometry, regions=[]), recipe_revision=2)


    def test_explicit_recipe2_replays_and_preserves_other_asset_bytes(self):
        import copy
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            common = dict(seed=11, bases_per_family=1, dataset_version='recipe2-fictional-unit',
                          purpose='rehearsal', layout_revision=2)
            old = holdout_source.build(ROOT, root/'old', **common)
            current_root = root/'new-source'
            new = holdout_source.build(ROOT, current_root/'dataset', **common, recipe_revision=2)
            self.assertNotIn('recipe_revision', old['plan'])
            self.assertEqual(new['plan']['recipe_revision'], 2)
            for before, after in zip(old['samples'], new['samples']):
                self.assertEqual(before['sample_id'], after['sample_id'])
                self.assertEqual(before['source_gold_sha256'], after['source_gold_sha256'])
                if before['augmentation']['name'] != 'crop':
                    self.assertEqual(before['assets'], after['assets'])
                else:
                    self.assertGreater(after['label_statuses'].get('present', 0), 0)
                    self.assertEqual(after['label_statuses'].get('obscured', 0), 0)
            self.assertTrue(holdout_source.verify(ROOT, current_root/'dataset/manifest.json')['semantic_replay'])
            ids = {s['sample_id'] for s in new['samples'] if s['augmentation']['name'] == 'crop'}
            self.assertTrue(holdout_packet._verify_masked_variants(current_root, new, ids)['semantic_replay'])
            forged = copy.deepcopy(new)
            crop = next(s for s in forged['samples'] if s['sample_id'] in ids)
            crop['augmentation']['crop'][1] += 1
            with self.assertRaisesRegex(ValueError, 'source plan mismatch'):
                holdout_packet._verify_masked_variants(current_root, forged, ids)
            forged = copy.deepcopy(new)
            forged['plan']['recipe_revision'] = 3
            with self.assertRaisesRegex(ValueError, 'recipe revision'):
                holdout_packet._verify_masked_variants(current_root, forged, ids)
