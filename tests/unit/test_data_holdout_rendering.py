"""New physical layouts; fixtures here are not untouched final assets."""
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from vietdoc.data.generator import holdout_rendering as renderer
from vietdoc.data.generator.integration import resolve_font
from vietdoc.data.generator.templates.families import catalog as legacy_catalog
from vietdoc.data.generator.values import CONFIG, integration_samples
from vietdoc.data.manifest import read_json


class HoldoutRenderingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.font = resolve_font()
        cls.payloads = {kind: payload for sid, kind, _, payload in
                        integration_samples(8121, read_json(CONFIG)) if sid.endswith('03')}

    def test_catalog_has_two_new_physical_families_per_type(self):
        families = renderer.catalog()
        self.assertEqual(len(families), 4)
        self.assertEqual({f['document_type'] for f in families}, {'receipt', 'invoice'})
        self.assertEqual(len({f['family_id'] for f in families}), 4)
        self.assertFalse({f['family_id'] for f in families} & {f['family_id'] for f in legacy_catalog()})
        for family in families:
            self.assertEqual(family['split'], 'final')
            self.assertEqual(set(family['columns']), {'description', 'quantity', 'unit', 'unit_price', 'line_total'})

    def test_revision5_uses_new_families_and_excludes_opened_r5(self):
        from vietdoc.data import holdout_packet
        from vietdoc.data.manifest import sha
        ledger = Path(__file__).resolve().parents[2] / 'datasets/manifests/v1-final-r5-exposure-20261203.json'
        self.assertEqual(holdout_packet.LEDGER_PINS_R5 - holdout_packet.LEDGER_PINS_R4, {sha(ledger)})
        families = renderer.catalog(layout_revision=5)
        self.assertEqual({f['family_id'] for f in families},
                         {f'{kind}-h{i:02}' for kind in ('receipt','invoice') for i in (9,10)})
        self.assertEqual(renderer.layout_version(5), 'holdout-layouts-v5')
        old = {tuple(f['columns']) for r in range(1, 5) for f in renderer.catalog(layout_revision=r)}
        self.assertFalse({tuple(f['columns']) for f in families} & old)
        self.check_long_rows(families, 5)

    def test_revision4_catalog_and_long_rows_have_independent_physical_flow(self):
        families=renderer.catalog(layout_revision=4)
        self.assertEqual({f['family_id'] for f in families},
                         {f'{kind}-h{i:02}' for kind in ('receipt','invoice') for i in (7,8)})
        self.assertEqual(renderer.layout_version(4),'holdout-layouts-v4')
        prior=renderer.catalog()+renderer.catalog(layout_revision=2)+renderer.catalog(layout_revision=3)
        self.assertFalse({tuple(f['columns']) for f in families}&{tuple(f['columns']) for f in prior})
        self.check_long_rows(families, 4)

    def check_long_rows(self, families, revision):
        for family in families:
            for count in (0,1,3,12,30):
                with self.subTest(family=family['family_id'],rows=count):
                    payload=dict(self.payloads[family['document_type']])
                    row=dict(description='Bộ giấy nhiều màu dùng cho trang trí hư cấu',quantity='0.5',
                             unit='quyển',unit_price='12345678',line_total='6172839')
                    payload['items']=[dict(row) for _ in range(count)]
                    image,geometry=renderer.render_family(payload,family,self.font,layout_revision=revision)
                    try:
                        items=[r for r in geometry['regions'] if (r['pointer'] or '').startswith('/items/')]
                        metadata=[r for r in geometry['regions'] if r['pointer'] and not r['pointer'].startswith('/items/')]
                        self.assertTrue({f'/items/{i}/{key}' for i in range(count) for key in row}<={r['pointer'] for r in items})
                        for a in geometry['regions']:
                            x1,y1,x2,y2=a['bbox_px']
                            self.assertTrue(0<=x1<x2<image.width and 0<=y1<y2<image.height)
                        for a in items:
                            for b in metadata:
                                x1,y1,x2,y2=a['bbox_px'];u1,v1,u2,v2=b['bbox_px']
                                self.assertFalse(max(x1,u1)<min(x2,u2) and max(y1,v1)<min(y2,v2))
                    finally:image.close()

    def test_revision2_selects_four_different_physical_families_explicitly(self):
        families = renderer.catalog(layout_revision=2)
        self.assertEqual({f['family_id'] for f in families},
                         {f'{kind}-h{i:02}' for kind in ('receipt', 'invoice') for i in (3,4)})
        self.assertEqual(len({tuple(f['columns']) for f in families}), 2)
        for revision in (0, 6, True, 1.0, '2'):
            with self.subTest(revision=revision), self.assertRaises(ValueError):
                renderer.catalog(layout_revision=revision)
        with self.assertRaises(ValueError):
            renderer.render_family(self.payloads['receipt'], families[0], self.font)
        with self.assertRaises(ValueError):
            renderer.render_family(self.payloads['receipt'], renderer.catalog()[0], self.font, layout_revision=2)

    def test_revision4_h08_keeps_declared_units_inside_disjoint_columns(self):
        units = {row['unit'] for row in read_json(CONFIG)['products']}
        for family in renderer.catalog(layout_revision=4):
            if family['index'] != 8:
                continue
            for unit in units | {'quyển'}:
                with self.subTest(family=family['family_id'], unit=unit):
                    payload = dict(self.payloads[family['document_type']])
                    payload['items'] = [dict(description='Giấy màu hư cấu', quantity='0.5',
                                             unit=unit, unit_price='12345678', line_total='6172839')]
                    image, geometry = renderer.render_family(payload, family, self.font, layout_revision=4)
                    try:
                        cells = [r for r in geometry['regions'] if (r['pointer'] or '').startswith('/items/0/')]
                        self.assertTrue(any(r['pointer'] == '/items/0/unit' and r['text'] == unit for r in cells))
                        for a in cells:
                            self.assertLess(a['bbox_px'][2], 1450)
                            for b in cells:
                                if a['pointer'] == b['pointer']:
                                    continue
                                x1, y1, x2, y2 = a['bbox_px']
                                u1, v1, u2, v2 = b['bbox_px']
                                self.assertFalse(max(x1, u1) < min(x2, u2) and max(y1, v1) < min(y2, v2))
                    finally:
                        image.close()

    def test_revision4_h08_refuses_insufficient_donor_capacity(self):
        family = next(f for f in renderer.catalog(layout_revision=4) if f['family_id'] == 'receipt-h08')
        payload = dict(self.payloads['receipt'])
        payload['items'] = [dict(payload['items'][0], unit='quyển' * 50)]
        with self.assertRaisesRegex(ValueError, 'insufficient holdout column capacity'):
            renderer.render_family(payload, family, self.font, layout_revision=4)

    def test_revision2_wrapping_stays_in_disjoint_panels_for_all_row_strata(self):
        for family in renderer.catalog(layout_revision=2):
            for count in (0,1,3,12,30):
                with self.subTest(family=family['family_id'], rows=count):
                    payload = dict(self.payloads[family['document_type']])
                    row = dict(description='Bộ giấy nhiều màu dùng cho trang trí hư cấu', quantity='0.5',
                               unit='quyển', unit_price='12345678', line_total='6172839')
                    payload['items'] = [dict(row) for _ in range(count)]
                    image, geometry = renderer.render_family(payload, family, self.font, layout_revision=2)
                    try:
                        items = [r for r in geometry['regions'] if (r['pointer'] or '').startswith('/items/')]
                        metadata = [r for r in geometry['regions'] if r['pointer'] and not r['pointer'].startswith('/items/')]
                        seen = {r['pointer'] for r in items}
                        self.assertTrue({f'/items/{i}/{key}' for i in range(count) for key in row} <= seen)
                        for region in geometry['regions']:
                            x1,y1,x2,y2 = region['bbox_px']
                            self.assertTrue(0 <= x1 < x2 < image.width and 0 <= y1 < y2 < image.height)
                        for a in items:
                            for b in metadata:
                                x1,y1,x2,y2 = a['bbox_px'];u1,v1,u2,v2 = b['bbox_px']
                                self.assertFalse(max(x1,u1) < min(x2,u2) and max(y1,v1) < min(y2,v2))
                    finally:
                        image.close()

    def test_revision3_selects_new_layout_flows_and_keeps_prior_catalogs(self):
        prior = renderer.catalog() + renderer.catalog(layout_revision=2)
        families = renderer.catalog(layout_revision=3)
        self.assertEqual({f['family_id'] for f in families},
                         {f'{kind}-h{i:02}' for kind in ('receipt','invoice') for i in (5,6)})
        self.assertFalse({f['family_id'] for f in prior} & {f['family_id'] for f in families})
        self.assertEqual(renderer.layout_version(3), 'holdout-layouts-v3')
        for family in families:
            kind = family['document_type']
            image, geometry = renderer.render_family(self.payloads[kind], family, self.font, layout_revision=3)
            image.close()
            signature = [(r['pointer'],r['bbox_px']) for r in geometry['regions'] if r['pointer']]
            for old in (f for f in prior if f['document_type']==kind):
                old_revision = 1 if old['index']<=2 else 2
                old_image, old_geometry = renderer.render_family(self.payloads[kind],old,self.font,layout_revision=old_revision)
                old_image.close()
                self.assertNotEqual(signature,[(r['pointer'],r['bbox_px']) for r in old_geometry['regions'] if r['pointer']])
            with self.assertRaises(ValueError):
                renderer.render_family(self.payloads[kind],family,self.font,layout_revision=2)

    def test_revision3_capacity_and_metadata_flow_for_all_row_strata(self):
        for family in renderer.catalog(layout_revision=3):
            for count in (0,1,3,12,30):
                with self.subTest(family=family['family_id'],rows=count):
                    payload = dict(self.payloads[family['document_type']])
                    row = dict(description='Bộ giấy nhiều màu dùng cho trang trí hư cấu',quantity='0.5',unit='quyển',unit_price='12345678',line_total='6172839')
                    payload['items'] = [dict(row) for _ in range(count)]
                    image, geometry = renderer.render_family(payload,family,self.font,layout_revision=3)
                    try:
                        items = [r for r in geometry['regions'] if (r['pointer'] or '').startswith('/items/')]
                        metadata = [r for r in geometry['regions'] if r['pointer'] and not r['pointer'].startswith('/items/')]
                        self.assertTrue({f'/items/{i}/{key}' for i in range(count) for key in row}
                                        <= {r['pointer'] for r in items})
                        for region in geometry['regions']:
                            x1,y1,x2,y2 = region['bbox_px']
                            self.assertTrue(0<=x1<x2<image.width and 0<=y1<y2<image.height)
                        for a in items:
                            for b in metadata:
                                x1,y1,x2,y2=a['bbox_px'];u1,v1,u2,v2=b['bbox_px']
                                self.assertFalse(max(x1,u1)<min(x2,u2) and max(y1,v1)<min(y2,v2))
                        if items:
                            totals = [r for r in metadata if r['pointer']=='/total_amount']
                            self.assertTrue(totals)
                            if family['index']==5:
                                self.assertGreater(min(r['bbox_px'][1] for r in totals),max(r['bbox_px'][3] for r in items))
                            else:
                                self.assertLess(max(r['bbox_px'][2] for r in totals),min(r['bbox_px'][0] for r in items))
                    finally:image.close()

    def test_revision2_table_rules_do_not_cross_the_right_metadata_rail(self):
        original = renderer.ImageDraw.Draw
        rules = []
        def observed_draw(image):
            drawing = original(image)
            drawing.line = Mock(wraps=drawing.line)
            rules.append(drawing.line)
            return drawing
        family = renderer.catalog(layout_revision=2)[0]
        with patch.object(renderer.ImageDraw, 'Draw', side_effect=observed_draw):
            image, _ = renderer.render_family(self.payloads[family['document_type']], family, self.font, layout_revision=2)
            image.close()
        horizontal = [call.args[0] for spy in rules for call in spy.call_args_list if call.args[0][1] == call.args[0][3]]
        self.assertTrue(horizontal)
        self.assertTrue(all(points[2] <= 1000 for points in horizontal))

    def test_zero_one_and_thirty_rows_have_exact_value_geometry_and_bounded_pixels(self):
        for family in renderer.catalog():
            for count in (0, 1, 30):
                with self.subTest(family=family['family_id'], rows=count):
                    payload = dict(self.payloads[family['document_type']])
                    row = dict(description='Trà hư cấu', quantity='0.5', unit='kg',
                               unit_price='10000', line_total='5000')
                    payload['items'] = [dict(row) for _ in range(count)]
                    image, geometry = renderer.render_family(payload, family, self.font)
                    self.assertEqual(image.mode, 'RGB')
                    self.assertEqual(image.size, (geometry['width'], geometry['height']))
                    seen = {r['pointer'] for r in geometry['regions'] if r['pointer'] is not None}
                    self.assertIn('/total_amount', seen)
                    for index in range(count):
                        self.assertTrue({f'/items/{index}/{key}' for key in row} <= seen)
                    for region in geometry['regions']:
                        left, top, right, bottom = region['bbox_px']
                        self.assertTrue(0 <= left < right < image.width)
                        self.assertTrue(0 <= top < bottom < image.height)
                        self.assertTrue(region['text'])

    def test_sidebar_and_footer_metadata_are_physically_distinct(self):
        boxes = {}
        for family in renderer.catalog():
            kind = family['document_type']
            _, geometry = renderer.render_family(self.payloads[kind], family, self.font)
            pointer = '/merchant_name' if kind == 'receipt' else '/seller_name'
            box = next(r['bbox_px'] for r in geometry['regions'] if r['pointer'] == pointer)
            boxes.setdefault(kind, []).append(box)
        for kind, variants in boxes.items():
            self.assertGreater(abs(variants[0][1] - variants[1][1]), 500, kind)

    def test_missing_font_and_unrepresentable_text_fail_explicitly(self):
        family = renderer.catalog()[0]
        payload = dict(self.payloads[family['document_type']])
        with self.assertRaises((OSError, ValueError)):
            renderer.render_family(payload, family, Path('missing-authorized-font.ttf'))
        payload['items'] = [dict(description='X' * 2000, quantity='1', unit=None,
                                 unit_price='1', line_total='1')]
        with self.assertRaises(ValueError):
            renderer.render_family(payload, family, self.font)


if __name__ == '__main__':
    unittest.main()
