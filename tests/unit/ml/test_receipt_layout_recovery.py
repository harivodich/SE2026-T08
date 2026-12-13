"""Fictional receipt layouts; no real merchant strings or image-specific rules."""
from dataclasses import replace
from math import cos, sin, radians

import pytest

from test_compute_extractor import payload
from test_qwen_evidence import page, run


def receipt(*, angle=0, time='Thời gian: 09.12.34 - 17/06/2025', extra=()):
    source = page(
        ('CỬA TIỆM THỬ', .12, .04), ('Đc: 42 Đường Giả Lập', .10, .10),
        ('ĐT 0900000000 - Fax 0900000000', .10, .16), (time, .10, .22),
        ('Tên hàng', .10, .32), ('SL', .40, .32), ('Giá', .54, .32),
        ('CK', .70, .32), ('Thành tiên', .82, .32),
        ('Bút mẫu', .10, .42), ('2', .40, .42), ('7.000', .54, .42),
        ('0', .70, .42), ('14.000', .82, .42),
        ('Vở mẫu', .10, .52), ('r', .40, .52), ('9.000', .54, .52),
        ('0', .70, .52), ('18.000', .82, .52),
        ('Tổng cộng:', .10, .66), ('4', .40, .66), ('32.000', .82, .66),
        ('Chiết khấu bán hàng:', .10, .74), ('0', .82, .74),
        ('Tổng số thanh toán:', .10, .82), ('32.000', .82, .82), *extra)
    # Make long header lines realistic; semantic columns stay disjoint.
    widths = {'b0': .28, 'b1': .55, 'b2': .65, 'b3': .65}
    blocks = []
    theta = radians(angle)
    for b in source.blocks:
        x, y = b.quad[0]
        width = widths.get(b.block_id, .08)
        pts = [(x, y), (x+width, y), (x+width, y+.025), (x, y+.025)]
        pts = [(.5+(x-.5)*cos(theta)-(y-.5)*sin(theta),
                .5+(x-.5)*sin(theta)+(y-.5)*cos(theta)) for x, y in pts]
        start = min(range(4), key=lambda i: (pts[i][1], pts[i][0]))
        blocks.append(replace(b, quad=tuple(pts[start:]+pts[:start])))
    return replace(source, blocks=tuple(reversed(blocks)))


def model():
    return dict(payload(), merchant_name='CỬA TIỆM THỬ', merchant_address=None,
                transaction_date='2025-06-17', transaction_time='09:12:34',
                total_amount='0', items=[])


@pytest.mark.parametrize('angle', [0, -6, 6])
def test_receipt_recovers_only_observed_fields_and_partial_four_column_rows(angle):
    source = receipt(angle=angle)
    data = model()
    result = run(data, source)
    assert result.payload == dict(data, merchant_address='42 Đường Giả Lập', total_amount='32000', items=[
        dict(description='Bút mẫu', quantity='2', unit=None, unit_price='7000', line_total='14000'),
        dict(description='Vở mẫu', quantity=None, unit=None, unit_price='9000', line_total='18000')])
    assert result.raw_candidates['model_output'] == data
    original = {b.block_id: b for b in source.blocks}
    for field in result.field_metadata:
        assert field['confidence'] is None
        for region in field['source_regions']:
            assert region['quad'] == [list(p) for p in original[region['ocr_block_ids'][0]].quad]
    assert any(i['code'] == 'MODEL_OUTPUT_REQUIRES_REVIEW' for i in result.issues)


@pytest.mark.parametrize('time', ['Thời gian: 29.10.34 - 17/06/2025',
                                 'Thời gian: 09.12.34 - 31/02/2025',
                                 'Giao hàng: 09.12.34 - 17/06/2025'])
def test_invalid_or_nontransaction_reversed_timestamps_abstain(time):
    result = run(model(), receipt(time=time))
    assert result.payload['transaction_date'] is None
    assert result.payload['transaction_time'] is None


@pytest.mark.parametrize('text', ['Khách hàng: CỬA TIỆM THỬ', 'Chi nhánh: CỬA TIỆM THỬ',
                                'Khách mua: CỬA TIỆM THỬ'])
def test_other_party_header_cannot_authorize_merchant(text):
    source = receipt(extra=((text, .1, .01),))
    result = run(model(), source)
    assert result.payload['merchant_name'] is None
    assert result.payload['merchant_address'] is None


def test_model_merchant_must_equal_unique_observed_title():
    data = model(); data['merchant_name'] = 'TÊN KHÔNG CÓ NGUỒN'
    assert run(data, receipt()).payload['merchant_name'] is None


def test_conflicting_explicit_totals_are_not_replaced_by_one_selected_total():
    source = receipt()
    source = replace(source, blocks=tuple(replace(b, text='31.000') if b.block_id=='b21' else b
                                          for b in source.blocks))
    assert run(model(), source).payload['total_amount'] is None


def test_duplicate_header_prevents_new_row_recovery():
    assert run(model(), receipt(extra=(('Giá', .60, .32),))).payload['items'] == []


def test_ambiguous_same_column_cells_never_choose_one_amount():
    source = receipt(extra=(('19.000', .82, .52),))
    result = run(model(), source)
    assert next(r for r in result.payload['items'] if r['description']=='Vở mẫu') == dict(
        description='Vở mẫu', quantity=None, unit=None, unit_price='9000', line_total=None)
    assert any(i['code']=='SOURCE_AMBIGUOUS' and i['paths']==['/items/1/line_total'] for i in result.issues)


def test_missing_geometry_prevents_layout_recovery():
    source = receipt()
    source = replace(source, blocks=tuple(replace(b, quad=None, geometry_reason='unavailable')
                                          if b.block_id=='b8' else b for b in source.blocks))
    assert run(model(), source).payload['items'] == []


@pytest.mark.parametrize('angle', [-6, 6])
def test_layout_uses_pixel_aspect_ratio_but_exports_original_quads(angle):
    import json
    import time
    from test_compute_extractor import extractor_with_raw
    from vietdoc.contracts.ocr import ImageInfo, PreparedPage
    source = receipt()
    theta = radians(angle)
    blocks = []
    for b in source.blocks:
        pts = [(.5+(x-.5)*cos(theta)-2*(y-.5)*sin(theta),
                .5+.5*(x-.5)*sin(theta)+(y-.5)*cos(theta)) for x, y in b.quad]
        start = min(range(4), key=lambda i: (pts[i][1], pts[i][0]))
        blocks.append(replace(b, quad=tuple(pts[start:]+pts[:start])))
    source = replace(source, height=200, blocks=tuple(blocks))
    image = ImageInfo(100, 200, 'RGB', 'uint8')
    prepared = PreparedPage(0, image, image, 'fixture.v1', 'available', ((1,0,0),(0,1,0),(0,0,1)), None)
    result = extractor_with_raw(json.dumps(model())).extract(source, prepared,
        {'document_type': 'receipt', 'ocr_provenance': {}}, deadline=time.monotonic()+5)
    assert result.payload['total_amount'] == '32000'
    assert len(result.payload['items']) == 2
    original = {b.block_id: b.quad for b in source.blocks}
    for field in result.field_metadata:
        for region in field['source_regions']:
            assert region['quad'] == [list(p) for p in original[region['ocr_block_ids'][0]]]


@pytest.mark.parametrize('blocked', ['b1', 'b25'])
def test_failed_context_or_total_binding_does_not_fall_back_to_wrong_model_value(monkeypatch, blocked):
    from vietdoc.ml import qwen_evidence as module
    original = module.BoundEvidence.__call__
    def missing(self, path, raw, ids):
        result = original(self, path, raw, ids)
        if blocked in ids:
            result['source_regions'] = []
        return result
    monkeypatch.setattr(module.BoundEvidence, '__call__', missing)
    result = run(model(), receipt())
    if blocked == 'b1':
        assert result.payload['merchant_name'] is None
        assert result.payload['merchant_address'] is None
    else:
        assert result.payload['total_amount'] is None


def test_inline_total_does_not_require_the_bare_label_adapter():
    source = receipt()
    source = replace(source, blocks=tuple(replace(b, text='Tổng cộng: 32.000') if b.block_id=='b19' else b
                                          for b in source.blocks if b.block_id not in {'b24', 'b25'}))
    data = model(); data['total_amount'] = '32000'
    assert run(data, source).payload['total_amount'] == '32000'


def test_duplicate_title_cannot_select_one_merchant_box():
    result = run(model(), receipt(extra=(('CỬA TIỆM THỬ', .1, .01),)))
    assert result.payload['merchant_name'] is None
    assert result.payload['merchant_address'] is None


def test_conflicting_orientations_do_not_authorize_new_layout():
    first, second = receipt(angle=-6), receipt(angle=6)
    source = replace(first, blocks=first.blocks[:len(first.blocks)//2]+second.blocks[len(second.blocks)//2:])
    assert run(model(), source).payload['items'] == []


@pytest.mark.parametrize('x', [.70, .92])
def test_summary_amount_must_stay_in_line_total_column_not_discount_or_outside(x):
    source = receipt()
    source = replace(source, blocks=tuple(replace(b, text='1.000', quad=tuple((px+x-.82, py) for px,py in b.quad))
        if b.block_id in {'b21','b25'} else b for b in source.blocks))
    assert run(model(), source).payload['total_amount'] is None


def test_discount_exclusion_also_applies_when_discount_column_is_to_the_right():
    source = receipt()
    def move(b):
        shift = .12 if b.block_id in {'b7','b12','b17'} else -.12 if b.block_id in {'b8','b13','b18','b21','b23','b25'} else 0
        return replace(b, quad=tuple((x+shift,y) for x,y in b.quad))
    result = run(model(), replace(source, blocks=tuple(move(b) for b in source.blocks)))
    assert result.payload['total_amount'] == '32000'
    assert [row['line_total'] for row in result.payload['items']] == ['14000','18000']


def test_context_crop_footprints_can_overlap_edges_without_dropping_the_row():
    source = receipt()
    source = replace(source, blocks=tuple(replace(b,quad=((.38,.42),(.56,.42),(.56,.445),(.38,.445)))
                                          if b.block_id=='b10' else b for b in source.blocks))
    result = run(model(), source)
    assert len(result.payload['items']) == 2
    assert result.payload['items'][0] == dict(description='Bút mẫu',quantity='2',unit=None,
                                            unit_price='7000',line_total='14000')
    meta=next(m for m in result.field_metadata if m['path']=='/items/0/quantity')
    assert meta['source_regions'][0]['quad']==[[.38,.42],[.56,.42],[.56,.445],[.38,.445]]


def test_footprint_covering_the_neighbor_center_cannot_claim_its_quantity():
    source=receipt();price=next(b for b in source.blocks if b.block_id=='b11')
    source=replace(source,blocks=tuple(replace(b,quad=price.quad) if b.block_id=='b10' else b
                                      for b in source.blocks))
    row=next(row for row in run(model(),source).payload['items'] if row['description']=='Bút mẫu')
    assert row['quantity'] is None and row['unit_price'] is None
