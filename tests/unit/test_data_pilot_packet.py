"""Fresh-root receiver, provenance and fail-closed negative controls."""

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from vietdoc.data import pilot_packet as packet
from vietdoc.data.adapters.records import training_packet
from vietdoc.data.generator import d22, integration
from vietdoc.data.generator.pdf import pdf_bytes
from vietdoc.data.generator.templates.families import catalog, render_family
from vietdoc.data.generator.values import CONFIG
from vietdoc.data.manifest import encoded, read_json, sha
from vietdoc.data.splits import assert_disjoint, digest

ROOT = Path(__file__).resolve().parents[2]


class FamilySelectionTest(unittest.TestCase):
    def test_renderer_overflow_raises_instead_of_dropping_text(self):
        record = dict(d22.plan(read_json(d22.DEFAULT_CONFIG), 1)[0], row_count=1)
        payload = d22.payload_for(record, read_json(CONFIG))
        payload["items"][0]["description"] = "hàng hóa " * 1000
        with self.assertRaisesRegex(ValueError, "overflow/clipping"):
            render_family(payload, catalog()[0], integration.resolve_font())

    def test_default_unchanged_and_explicit_pilot_support(self):
        config = read_json(d22.DEFAULT_CONFIG)
        self.assertEqual(len(d22.plan(config, 1)), 20)
        config.update(
            bases_per_family=5,
            family_ids=[
                f"{k}-f{i:02}" for k in ("receipt", "invoice") for i in (0, 1, 6, 7)
            ],
        )
        rows = d22.plan(d22.validate_config(config), 20261126)
        self.assertEqual(len(rows), 40)
        self.assertEqual({r["split"] for r in rows}, {"train", "dev"})
        self.assertEqual({r["row_count"] for r in rows}, {0, 1, 3, 12, 30})
        assert_disjoint(rows)

    def test_invalid_families(self):
        for ids in ([], ["unknown"], ["receipt-f00"] * 2, [1]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                d22.validate_config(dict(read_json(d22.DEFAULT_CONFIG), family_ids=ids))

    def test_final_and_capacity_rejected_before_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = base / "config.json"
            config.write_bytes(encoded(read_json(d22.DEFAULT_CONFIG)))
            with self.assertRaisesRegex(ValueError, "final family"):
                packet.build(ROOT, base / "out", config, integration.resolve_font())
            self.assertFalse((base / "out").exists())
            config.write_bytes(
                encoded(
                    dict(
                        read_json(d22.DEFAULT_CONFIG),
                        bases_per_family=41,
                        family_ids=["receipt-f00"],
                    )
                )
            )
            with self.assertRaisesRegex(ValueError, "population bound"):
                packet.build(ROOT, base / "out", config, integration.resolve_font())
            self.assertFalse((base / "out").exists())

    def test_redundant_variants_remain_accounted_for(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            font = integration.resolve_font()
            config = dict(
                read_json(d22.DEFAULT_CONFIG),
                rows=[0],
                augmentations=[dict(d22.CLEAN, name="redundant")],
                family_ids=["receipt-f00", "invoice-f06"],
                font_sha256=sha(font),
            )
            path = base / "config.json"
            path.write_bytes(encoded(config))
            packet.build(ROOT, base / "built", path, font)
            output = base / "received"
            result = packet.verify(base / "built/packet", output)
            self.assertEqual(result["counts"]["samples"], 2)
            exclusions = read_json(output / "dataset/report.json")["exclusions"]
            self.assertEqual(len(exclusions), 2)
            self.assertTrue(all(e["reason"] == "redundant exact image variant" for e in exclusions))


class ReceiverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.base = Path(cls.tmp.name)
        font = integration.resolve_font()
        config = dict(
            read_json(d22.DEFAULT_CONFIG),
            rows=[0],
            augmentations=[],
            dataset_version="packet-unit-v1",
            font_sha256=sha(font),
            family_ids=["receipt-f00", "receipt-f06", "invoice-f00", "invoice-f06"],
        )
        path = cls.base / "config.json"
        path.write_bytes(encoded(config))
        packet.build(ROOT, cls.base / "built", path, font)

    def setUp(self):
        self.case = tempfile.TemporaryDirectory(dir=self.base)
        self.addCleanup(self.case.cleanup)
        self.work = Path(self.case.name)
        self.bundle = self.work / "bundle"
        shutil.copytree(self.base / "built/packet", self.bundle)

    def rewrite(self, change):
        archive = self.bundle / packet.ARCHIVE
        with zipfile.ZipFile(archive) as zf:
            members = [(i, zf.read(i)) for i in zf.infolist()]
        members = change(members)
        with zipfile.ZipFile(archive, "w") as zf:
            for info, content in members:
                zf.writestr(info, content)
        transfer = read_json(self.bundle / "transfer.json")
        transfer["archive_sha256"] = sha(archive)
        (self.bundle / "transfer.json").write_bytes(encoded(transfer))

    def assert_rejected(self, error, **kwargs):
        with self.assertRaisesRegex(ValueError, error):
            packet.verify(self.bundle, self.work / "received", **kwargs)
        self.assertFalse((self.work / "received").exists())
        self.assertFalse(list(self.work.glob("pilot-receiver-*")))

    def test_cli_json_and_external_transfer_pin(self):
        output = self.work / "received"
        command = [
            sys.executable, "-B", "-m", "vietdoc.data.pilot_packet", "verify",
            "--bundle", str(self.bundle), "--output", str(output), "--transfer-sha256",
        ]
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        # Use a valid bundle with a different pin, so internal hashes cannot
        # accidentally satisfy the external check.
        failed = subprocess.run(
            command + ["0" * 64], cwd=ROOT, env=env, capture_output=True, text=True,
        )
        self.assertEqual(failed.returncode, 1, failed.stderr)
        self.assertEqual(json.loads(failed.stdout), {"verified": False, "error": "transfer SHA-256 pin mismatch"})
        self.assertFalse(output.exists())
        passed = subprocess.run(
            command + [sha(self.bundle / "transfer.json")],
            cwd=ROOT, env=env, capture_output=True, text=True,
        )
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertEqual(json.loads(passed.stdout)["members"], 32)
        self.assertTrue(output.is_dir())

    def test_members_and_bytes_caps_before_extraction(self):
        for limit, message in (
            ("MAX_MEMBERS", "member count bound"),
            ("MAX_MEMBER_BYTES", "invalid member inventory"),
            ("MAX_BYTES", "packet byte bound"),
            ("MAX_ARCHIVE_BYTES", "archive byte bound"),
        ):
            with self.subTest(limit=limit), patch.object(packet, limit, 1):
                self.assert_rejected(message)

    def test_unsafe_file_types_in_zip_are_rejected(self):
        for external_attr in (
            (stat.S_IFLNK | 0o777) << 16,
            ((stat.S_IFREG | 0o644) << 16) | stat.FILE_ATTRIBUTE_REPARSE_POINT,
        ):
            with self.subTest(external_attr=external_attr):
                def change(rows):
                    rows[-1][0].external_attr = external_attr
                    return rows

                self.rewrite(change)
                self.assert_rejected("nonregular/encrypted/size mismatch member")

    def test_archive_symlink_inside_bundle_is_rejected(self):
        archive = self.bundle / packet.ARCHIVE
        if sys.platform == "win32":
            # Windows CI may lack native symlink privileges. Exercise the
            # reparse attribute on the actual archive path without elevation.
            lstat = Path.lstat

            def reparse_archive(path):
                if path == archive:
                    return SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
                return lstat(path)

            with patch.object(Path, "lstat", reparse_archive):
                self.assert_rejected("linked packet path")
            return

        target = archive.rename(self.bundle / "copy.zip")
        archive.symlink_to(target.name)
        self.assert_rejected("linked packet path")

    def test_existing_empty_root_is_not_replaced(self):
        output = self.work / "received"
        output.mkdir()
        before = output.stat()
        with self.assertRaisesRegex(ValueError, "output already exists"):
            packet.verify(self.bundle, output)
        self.assertEqual(list(output.iterdir()), [])
        self.assertEqual(output.stat().st_ino, before.st_ino)

    def test_duplicate_archive_member_is_rejected(self):
        with self.assertWarnsRegex(UserWarning, "Duplicate name"):
            self.rewrite(lambda rows: rows[:-1] + [rows[0]])
        self.assert_rejected("duplicate/casefold bundle path")

    def test_relocated_semantic_records_and_pixels(self):
        result = packet.verify(self.bundle, self.work / "received")
        self.assertTrue(result["verified"])
        self.assertEqual(result["counts"]["samples"], 4)
        self.assertFalse(result["training_clearance"])
        self.assertEqual(result["approval"], "not_granted")
        with self.assertRaisesRegex(ValueError, "already exists"):
            packet.verify(self.bundle, self.work / "received")

    def test_corrupt_member_with_rebound_archive_hash(self):
        self.rewrite(
            lambda rows: [
                (i, b"x" * len(b) if i.filename.endswith(".png") else b)
                for i, b in rows
            ]
        )
        self.assert_rejected("member checksum mismatch")

    def test_traversal_and_casefold_archive_members(self):
        for name in ("../escape", "records.JSON"):
            with self.subTest(name=name):
                for member in (packet.ARCHIVE, "transfer.json"):
                    shutil.copyfile(
                        self.base / "built/packet" / member, self.bundle / member
                    )
                info = zipfile.ZipInfo(name)
                self.rewrite(lambda rows, extra=info: rows + [(extra, b"bad")])
                with self.assertRaises(ValueError):
                    packet.verify(self.bundle, self.work / "received")
        self.assertFalse((self.work / "escape").exists())

    def test_inventory_traversal_casefold_windows_alias(self):
        for names in (
            ["../x"],
            ["a", "A"],
            ["NUL.txt"],
            ["x."],
            ["C:/x"],
            ["a\\b"],
            ["a?b"],
            ["x\x7f"],
            ["NUL .txt"],
            ["COM¹.txt"],
            ["conout$"],
            ["a/b", "A/c"],
            ["a", "A/b"],
            ["A/b", "a"],
        ):
            with self.subTest(names=names), self.assertRaises(ValueError):
                packet._safe_names(names)

    def test_records_status_join_rejects_drift(self):
        source = self.work / "source"
        shutil.copytree(self.base / "built/snapshot", source)
        records = read_json(source / "records.json")
        records["records"][0]["labels"]["fields"][0]["status"] = "unlabeled"
        (source / "records.json").write_bytes(encoded(records))
        with self.assertRaisesRegex(ValueError, "records join"):
            packet.pack(source, self.work / "bad")

    def test_unknown_label_status_rejected_after_hash_rebinding(self):
        source = self.work / "source"
        shutil.copytree(self.base / "built/snapshot", source)
        manifest = read_json(source / "dataset/manifest.json")
        sample = manifest["samples"][0]
        label_path = source / "dataset" / sample["assets"]["labels.json"]["path"]
        labels = read_json(label_path)
        labels[next(iter(labels))]["status"] = "invented"
        label_path.write_bytes(encoded(labels))
        sample["assets"]["labels.json"]["sha256"] = sha(label_path)
        (source / "dataset/manifest.json").write_bytes(encoded(manifest))
        with self.assertRaisesRegex(ValueError, "label status mismatch"):
            packet.pack(source, self.work / "bad")

    def test_group_leakage_and_final_member_rejected(self):
        for mutation in ("group", "final"):
            source = self.work / mutation
            shutil.copytree(self.base / "built/snapshot", source)
            manifest = read_json(source / "dataset/manifest.json")
            if mutation == "group":
                manifest["samples"][1]["source_group"] = manifest["samples"][0][
                    "source_group"
                ]
            else:
                manifest["samples"][0]["split"] = "final"
            (source / "dataset/manifest.json").write_bytes(encoded(manifest))
            with self.assertRaisesRegex(ValueError, "cross-split|final family"):
                packet.pack(source, self.work / ("bad-" + mutation))

    def test_pixel_and_unexpected_file_rejected(self):
        source = self.work / "source"
        shutil.copytree(self.base / "built/snapshot", source)
        qa = read_json(source / "qa.json")
        qa["pixels"][0]["pixel_sha256"] = hashlib.sha256(b"wrong").hexdigest()
        (source / "qa.json").write_bytes(encoded(qa))
        with self.assertRaisesRegex(ValueError, "pixel drift"):
            packet.pack(source, self.work / "bad")
        (source / "qa.json").write_bytes(
            (self.base / "built/snapshot/qa.json").read_bytes()
        )
        (source / "unknown-final.png").write_bytes(b"forbidden extra")
        with self.assertRaisesRegex(ValueError, "unexpected/missing"):
            packet.pack(source, self.work / "bad")

    def mutate_asset(self, source, kind, change, *, rejoin=True):
        manifest_path = source / "dataset/manifest.json"
        manifest = read_json(manifest_path)
        asset = manifest["samples"][0]["assets"][kind]
        path = manifest_path.parent / asset["path"]
        change(path)
        asset["sha256"] = sha(path)
        manifest_path.write_bytes(encoded(manifest))
        (manifest_path.parent / "manifest.sha256").write_text(
            f"{sha(manifest_path)}  manifest.json\n", encoding="utf-8", newline="\n",
        )
        if rejoin:
            (source / "records.json").write_bytes(encoded(training_packet(source, manifest_path)))

    def test_pdf_from_different_sample_rejected_with_rebound_pins(self):
        source = self.work / "source"
        shutil.copytree(self.base / "built/snapshot", source)
        # Same dimensions and legal raster-PDF encoding, with different pixels.
        manifest = read_json(source / "dataset/manifest.json")
        png = source / "dataset" / manifest["samples"][0]["assets"]["png"]["path"]
        with Image.open(png) as image:
            foreign_pdf = pdf_bytes(Image.new("RGB", image.size, "black"))
        self.mutate_asset(source, "pdf", lambda path: path.write_bytes(foreign_pdf))
        with self.assertRaisesRegex(ValueError, "PDF/PNG pixel mismatch"):
            packet.pack(source, self.work / "bad")

    def test_renderer_quad_must_match_bbox_and_winding(self):
        def change(path, mutation):
            geometry = read_json(path)
            region = geometry["regions"][0]
            quad = region["quad_px"]
            if mutation == "bounds":
                quad[0][0] = -1
            elif mutation == "winding":
                quad[1], quad[2] = quad[2], quad[1]
            else:
                del region["quad_px"]
            path.write_bytes(encoded(geometry))

        for case, error in (
            ("bounds", "quad bounds/bbox mismatch"),
            ("winding", "invalid renderer quad winding"),
            ("missing", "invalid renderer quad"),
        ):
            with self.subTest(case=case):
                source = self.work / case
                shutil.copytree(self.base / "built/snapshot", source)
                self.mutate_asset(source, "regions.json", lambda path: change(path, case))
                with self.assertRaisesRegex(ValueError, error):
                    packet.pack(source, self.work / "bad")

    def test_transcript_order_rejected_when_hashes_rebound(self):
        source = self.work / "source"
        shutil.copytree(self.base / "built/snapshot", source)

        def reverse_transcript(path):
            lines = path.read_bytes().splitlines(keepends=True)
            path.write_bytes(b"".join(reversed(lines)))

        self.mutate_asset(source, "txt", reverse_transcript, rejoin=False)
        with self.assertRaisesRegex(ValueError, "transcript drift"):
            packet.pack(source, self.work / "bad")

    def test_missing_variant_requires_producer_exclusion(self):
        source = self.work / "source"
        shutil.copytree(self.base / "built/snapshot", source)
        manifest_path = source / "dataset/manifest.json"
        manifest = read_json(manifest_path)
        manifest["config"]["augmentations"] = [dict(d22.CLEAN, name="mild", shear=0.01)]
        manifest["config_sha256"] = digest(manifest["config"])
        manifest_path.write_bytes(encoded(manifest))
        with self.assertRaisesRegex(ValueError, "missing variant without exclusion"):
            packet.pack(source, self.work / "bad")

    def test_exact_png_collision_within_split_is_rejected(self):
        source = self.work / "source"
        shutil.copytree(self.base / "built/snapshot", source)
        manifest_path = source / "dataset/manifest.json"
        manifest = read_json(manifest_path)
        sample = manifest["samples"][0]
        other = next(s for s in manifest["samples"] if s is not sample and s["split"] == sample["split"])
        identical_png = (manifest_path.parent / sample["assets"]["png"]["path"]).read_bytes()
        other_png = manifest_path.parent / other["assets"]["png"]["path"]
        other_png.write_bytes(identical_png)
        other["assets"]["png"]["sha256"] = sha(other_png)
        manifest_path.write_bytes(encoded(manifest))
        # Even a report recomputed to include the duplicate cannot retain it.
        (manifest_path.parent / "report.json").write_bytes(encoded(d22.report_for(manifest["samples"], manifest["config"])))
        with self.assertRaisesRegex(ValueError, "exact PNG duplicate in retained members"):
            packet.pack(source, self.work / "bad")


if __name__ == "__main__":
    unittest.main()
