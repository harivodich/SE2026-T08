"""Custody packet rehearsal with tiny renderer fixtures and no final assets."""
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from vietdoc.data import holdout_packet as packet
from vietdoc.data.generator import d22, integration
from vietdoc.data.manifest import encoded, read_json, sha

ROOT = Path(__file__).resolve().parents[2]


class HoldoutPacketTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.fixture = Path(temporary.name)
        schema = cls.fixture / packet.SCHEMA
        schema.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / packet.SCHEMA, schema)
        font = integration.resolve_font()
        config = dict(read_json(d22.DEFAULT_CONFIG), rows=[0], augmentations=[],
                      family_ids=['receipt-f06', 'invoice-f06'], dataset_version='holdout-rehearsal',
                      font_sha256=sha(font))
        config_path = cls.fixture / 'generator-config.json'
        config_path.write_bytes(encoded(config))
        manifest = d22.build(cls.fixture, cls.fixture / 'dataset', config_path, font=font)
        families = {f['family_id']: f for f in manifest['families']}
        layouts = {s['family_id']: dict(families[s['family_id']], source_group=s['source_group'])
                   for s in manifest['samples']}
        (cls.fixture / 'layouts.json').write_bytes(encoded(layouts))
        ledger = cls.fixture / 'd12-exposure.json'
        shutil.copyfile(ROOT / 'datasets/manifests/d12-exposure-20261123.json', ledger)
        (cls.fixture / 'review.json').write_bytes(encoded(dict(
            sample_ids=[s['sample_id'] for s in manifest['samples']],
            source_reference='fictional rehearsal fixture',
            ledgers={ledger.name: sha(ledger)},
        )))

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / 'source'
        shutil.copytree(self.fixture, self.root)
        self.packet = self.base / 'packet'

    def test_pack_and_fresh_root_verify(self):
        produced = packet.pack(self.root, self.packet, purpose='rehearsal')
        for destination in ('received', 'received-again'):
            output = self.base / destination
            result = packet.verify(self.packet, output, transfer_sha256=produced['transfer_sha256'])
            self.assertEqual(result['purpose'], 'rehearsal')
            self.assertEqual(result['counts']['bases_by_type'], {'receipt': 1, 'invoice': 1})
            self.assertEqual(result['counts']['rows'], {'0': 2})
            self.assertEqual(sha(output / packet.MANIFEST), sha(self.root / packet.MANIFEST))
            self.assertFalse((output / 'generator-config.json').exists())
        self.assertFalse((self.base / 'holdout').exists())

    def test_verify_keeps_manifest_names_when_staging_root_resolves_differently(self):
        produced = packet.pack(self.root, self.packet, purpose='rehearsal')
        canonical = self.base / 'canonical-stage'
        resolve = Path.resolve

        def resolve_stage(path, *args, **kwargs):
            # Emulate Windows expanding the temporary root's short name while
            # asset_path resolves both the asset and its containment root.
            stage = next((p for p in (path, *path.parents)
                          if p.parent == self.base and p.name.startswith('holdout-receive-')), None)
            if stage is not None:
                if not canonical.exists():
                    shutil.copytree(stage, canonical)
                path = canonical / path.relative_to(stage)
            return resolve(path, *args, **kwargs)

        output = self.base / 'received-under-alias'
        with patch.object(Path, 'resolve', resolve_stage):
            result = packet.verify(self.packet, output, transfer_sha256=produced['transfer_sha256'])
        self.assertTrue(result['verified'])
        self.assertEqual(sha(output / packet.MANIFEST), sha(self.root / packet.MANIFEST))

    def test_holdout_requires_original_ledger_set_before_packaging(self):
        with self.assertRaisesRegex(ValueError, 'four pinned exposure ledgers'):
            packet.pack(self.root, self.packet, purpose='holdout')
        self.assertFalse(self.packet.exists())

    def test_revision2_holdout_requires_opened_final_and_rehearsal_exposure_pins(self):
        manifest = read_json(self.root / packet.MANIFEST)
        manifest['version'] = 'vietdoc.holdout-source.v2'
        manifest['plan'] = dict(manifest.get('plan', {}), layout_revision=2)
        (self.root / packet.MANIFEST).write_bytes(encoded(manifest))
        with self.assertRaisesRegex(ValueError, 'six pinned exposure ledgers'):
            packet.pack(self.root, self.packet, purpose='holdout')
        self.assertFalse(self.packet.exists())

    def test_rebound_asset_hash_does_not_hide_bad_label(self):
        path = self.root / packet.MANIFEST
        manifest = read_json(path)
        sample = manifest['samples'][0]
        label_file = self.root / 'dataset' / sample['assets']['labels.json']['path']
        labels = read_json(label_file)
        labels[next(iter(labels))]['status'] = 'invalid'
        label_file.write_bytes(encoded(labels))
        sample['assets']['labels.json']['sha256'] = sha(label_file)
        path.write_bytes(encoded(manifest))
        with self.assertRaisesRegex(ValueError, 'label status/raw mismatch'):
            packet.pack(self.root, self.packet, purpose='rehearsal')
        self.assertFalse(self.packet.exists())

    def test_missing_reviewed_membership_and_zero_type_support(self):
        path = self.root / packet.MANIFEST
        manifest = read_json(path)
        manifest['samples'].pop()
        path.write_bytes(encoded(manifest))
        with self.assertRaisesRegex(ValueError, 'reviewed membership mismatch'):
            packet.pack(self.root, self.packet, purpose='rehearsal')
        path = self.root / 'review.json'
        review = read_json(path)
        review['sample_ids'] = [manifest['samples'][0]['sample_id']]
        path.write_bytes(encoded(review))
        with self.assertRaisesRegex(ValueError, 'zero support'):
            packet.pack(self.root, self.packet, purpose='rehearsal')
        self.assertFalse(self.packet.exists())

    def test_verify_rejects_wrong_transfer_and_changed_archive(self):
        produced = packet.pack(self.root, self.packet, purpose='rehearsal')
        output = self.base / 'receive'
        with self.assertRaisesRegex(ValueError, 'transfer SHA-256 pin mismatch'):
            packet.verify(self.packet, output, transfer_sha256='0' * 64)
        archive = self.packet / packet.ARCHIVE
        original = archive.read_bytes()
        archive.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        with self.assertRaisesRegex(ValueError, 'archive checksum mismatch'):
            packet.verify(self.packet, output, transfer_sha256=produced['transfer_sha256'])
        with archive.open('ab') as stream:
            stream.write(b'changed')
        with self.assertRaisesRegex(ValueError, 'archive size mismatch'):
            packet.verify(self.packet, output, transfer_sha256=produced['transfer_sha256'])
        self.assertFalse(output.exists())

    def test_wrong_schema_rebound_to_manifest_is_rejected(self):
        schema_path = self.root / packet.SCHEMA
        schema = read_json(schema_path)
        schema['$id'] = 'urn:fictional:wrong-schema:v1'
        schema_path.write_bytes(encoded(schema))
        path = self.root / packet.MANIFEST
        manifest = read_json(path)
        manifest['schema_sha256'] = sha(schema_path)
        path.write_bytes(encoded(manifest))
        with self.assertRaisesRegex(ValueError, 'business schema pin mismatch'):
            packet.pack(self.root, self.packet, purpose='rehearsal')
        self.assertFalse(self.packet.exists())

    def test_exposure_alias_and_base_lineage_mismatch(self):
        path = self.root / packet.MANIFEST
        manifest = read_json(path)
        first, second = manifest['samples']
        ledger = read_json(self.root / 'd12-exposure.json')
        original = first['assets']['png']['sha256']
        first['assets']['png']['sha256'] = ledger['entries'][0]['png_sha256']
        path.write_bytes(encoded(manifest))
        with self.assertRaisesRegex(ValueError, 'sample asset hash mismatch'):
            packet.pack(self.root, self.packet, purpose='rehearsal')
        first['assets']['png']['sha256'] = original
        second.update(base_id=first['base_id'], quality='bounded')
        path.write_bytes(encoded(manifest))
        with self.assertRaisesRegex(ValueError, 'base lineage mismatch'):
            packet.pack(self.root, self.packet, purpose='rehearsal')
        self.assertFalse(self.packet.exists())


if __name__ == '__main__':
    unittest.main()
