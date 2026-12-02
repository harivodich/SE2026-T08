"""Prospective value-domain fixtures; no final membership or model execution."""
from copy import deepcopy
from datetime import date
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from vietdoc.data.generator import holdout_source
from vietdoc.data.generator.d22 import payload_for
from vietdoc.data.generator.values import CONFIG
from vietdoc.data.manifest import read_json


class HoldoutValuesTest(unittest.TestCase):
    def test_unknown_value_revisions_fail_before_creating_source(self):
        root = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'must-not-exist'
            for revision in (0, 3, True, '2', 2.0):
                with self.subTest(revision=revision), self.assertRaisesRegex(ValueError, 'source value revision'):
                    holdout_source.build(root, target, seed=8121, bases_per_family=1,
                                         dataset_version='rejected-unit-only', purpose='rehearsal', value_revision=revision)
                self.assertFalse(target.exists())

    def test_new_domain_preserves_rows_missingness_and_exact_arithmetic(self):
        vocabulary = read_json(CONFIG)
        for kind in ('receipt', 'invoice'):
            for count in (0, 1, 3, 12, 30):
                with self.subTest(kind=kind, rows=count):
                    record = dict(document_type=kind, row_count=count, value_seed=8121)
                    old = payload_for(record, vocabulary)
                    before = deepcopy(old)
                    new = holdout_source._payload_for(record, vocabulary, day=date(2027, 12, 31))
                    self.assertEqual(old, before)
                    self.assertEqual(new, holdout_source._payload_for(record, vocabulary, day=date(2027, 12, 31)))
                    key = 'transaction_date' if kind == 'receipt' else 'issue_date'
                    self.assertEqual(new[key], '2027-12-31')
                    for name in old.keys() - {'items', key, 'subtotal', 'total_amount'}:
                        self.assertEqual(new[name], old[name])
                    self.assertEqual(len(new['items']), count)
                    for original, row in zip(old['items'], new['items']):
                        for name in ('description', 'unit', 'quantity'):
                            self.assertEqual(row[name], original[name])
                        self.assertEqual(Decimal(row['unit_price']), Decimal(original['unit_price']) + 500)
                        self.assertEqual(Decimal(row['line_total']), Decimal(row['quantity']) * Decimal(row['unit_price']))
                    subtotal = sum((Decimal(row['line_total']) for row in new['items']), Decimal(0))
                    expected = subtotal
                    if kind == 'invoice':
                        self.assertEqual(Decimal(new['subtotal']), subtotal)
                        expected += Decimal(new['tax_amount']) - Decimal(new['discount_amount'])
                    self.assertEqual(Decimal(new['total_amount']), expected)

    def test_default_payload_is_legacy_exact(self):
        vocabulary = read_json(CONFIG)
        for kind in ('receipt', 'invoice'):
            record = dict(document_type=kind, row_count=3, value_seed=8121)
            self.assertEqual(holdout_source._payload_for(record, vocabulary), payload_for(record, vocabulary))


if __name__ == '__main__':
    unittest.main()
