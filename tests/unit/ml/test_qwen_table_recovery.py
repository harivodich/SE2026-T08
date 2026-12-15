"""Observed-header recovery never invents values or weakens headerless checks."""
from copy import deepcopy

import pytest

from test_qwen_evidence import page, run
from test_compute_extractor import payload

ROLES = ('quantity', 'description', 'unit_price', 'unit', 'line_total')
LABELS = ('SL', 'Tên hàng', 'Đơn giá', 'Đơn vị', 'Thành tiền')
X = (.03, .2, .45, .62, .8)


def source_rows(*rows, omit_header=None, omit_cell=None):
    blocks = [(label, x, .05) for role, label, x in zip(ROLES, LABELS, X) if role != omit_header]
    for i, row in enumerate(rows):
        blocks.extend((str(row[role]), x, .15 + .1*i) for role, x in zip(ROLES, X)
                      if row[role] is not None and (i, role) != omit_cell)
    return page(*blocks)


def row(**changes):
    return dict(description='Phở', quantity='2', unit='ly', unit_price='40000', line_total='80000', **changes)


def test_conflicting_model_columns_recover_observed_rows_with_real_evidence():
    first = row()
    second = dict(first, quantity='3', line_total='120000')
    bad = dict(first, quantity='80000', unit_price='2', line_total='160000')
    original = dict(payload(), items=[bad, dict(bad)])
    frozen = deepcopy(original)
    result = run(original, source_rows(first, second))
    assert result.payload['items'] == [first, second]
    assert original == frozen and result.raw_candidates['model_output'] == frozen
    assert result.raw_candidates['dropped_items']
    assert len(result.raw_candidates['item_recoveries']) == 2
    assert any(i['code'] == 'OCR_TABLE_RECOVERED' and i['severity'] == 'warning' for i in result.issues)
    by_path = {m['path']: m for m in result.field_metadata}
    ids = []
    for i in range(2):
        for key in first:
            field = by_path[f'/items/{i}/{key}']
            assert field['confidence'] is None
            assert 'OCR_TABLE_RECOVERED' in field['review_flags']
            assert len(field['source_regions']) == 1
            ids.extend(field['source_regions'][0]['ocr_block_ids'])
    assert len(ids) == len(set(ids)) == 10


def test_distinct_physical_identical_rows_survive_duplicate_model_claims():
    first = row()
    result = run(dict(payload(), items=[first, first]), source_rows(first, first))
    assert result.payload['items'] == [first, first]
    assert result.raw_candidates['model_output']['items'] == [first, first]
    assert len({m['source_regions'][0]['ocr_block_ids'][0] for m in result.field_metadata
                if m['path'].startswith('/items/')}) == 10


def test_partial_row_and_supported_model_spelling_are_preserved_in_source_order():
    first = row()
    second = dict(first, description='Trà', quantity='1', unit_price='20000', line_total='20000')
    model = dict(first, quantity='2.000', unit=None)
    result = run(dict(payload(), items=[model]), source_rows(first, second, omit_cell=(1, 'unit_price')))
    assert result.payload['items'] == [dict(first, quantity='2.000'), dict(second, unit_price=None)]
    assert result.field_states['/items/1/unit_price'] == 'unknown'
    meta = next(m for m in result.field_metadata if m['path'] == '/items/0/quantity')
    assert 'OCR_TABLE_RECOVERED' not in meta['review_flags']
    assert meta['source_regions']


@pytest.mark.parametrize('role', ROLES)
def test_incomplete_header_does_not_recover_new_rows(role):
    result = run(dict(payload(), items=[]), source_rows(row(), omit_header=role))
    assert result.payload['items'] == []
    assert not result.raw_candidates.get('item_recoveries')


def test_header_only_and_footer_never_create_items_or_calculate_missing_cells():
    first = dict(row(), line_total=None)
    source = source_rows(first)
    from dataclasses import replace
    footer = page(('Tổng tiền: 80000', .2, .7))
    footer_block = replace(footer.blocks[0], block_id='footer')
    result = run(dict(payload(), items=[]), replace(source, blocks=source.blocks+(footer_block,)))
    assert result.payload['items'] == [first]
    assert result.payload['items'][0]['line_total'] is None
    assert result.field_states['/items/0/line_total'] == 'unknown'
    assert run(dict(payload(), items=[]), source_rows()).payload['items'] == []


def test_cross_row_geometry_does_not_authorize_recovery():
    from dataclasses import replace
    source = source_rows(row())
    blocks = list(source.blocks)
    moved = blocks[-1]
    blocks[-1] = replace(moved, quad=tuple((x, y+.06) for x,y in moved.quad))
    result = run(dict(payload(), items=[]), replace(source, blocks=tuple(blocks)))
    assert result.payload['items'] == [dict(row(), line_total=None)]
    assert result.field_states['/items/0/line_total'] == 'unknown'
    assert not next(m for m in result.field_metadata if m['path'] == '/items/0/line_total')['source_regions']


def test_recovery_requires_bound_prepared_geometry():
    from vietdoc.ml.qwen_evidence import verify
    assert verify(dict(payload(), items=[]), source_rows(row()), None)[0]['items'] == []


def test_raw_invalid_model_output_still_fails_before_recovery():
    from test_compute_extractor import extractor_with_raw
    from vietdoc.pipeline.service import ComputeFailure
    import time
    with pytest.raises(ComputeFailure):
        extractor_with_raw('{"items":[]}').extract(source_rows(row()), None,
            {'document_type':'receipt', 'ocr_provenance':{}}, deadline=time.monotonic()+5)


def test_duplicate_header_and_overlapping_cells_do_not_recover():
    from dataclasses import replace
    source = source_rows(row())
    duplicate = replace(source.blocks[1], block_id='duplicate-header')
    broken = replace(source, blocks=source.blocks[:2]+(duplicate,)+source.blocks[2:])
    assert run(dict(payload(), items=[]), broken).payload['items'] == []
    blocks = list(source.blocks)
    blocks[-1] = replace(blocks[-1], quad=blocks[-2].quad)
    assert run(dict(payload(), items=[]), replace(source, blocks=tuple(blocks))).payload['items'] == []


def test_source_block_shared_between_parser_rows_cannot_be_recovered(monkeypatch):
    from dataclasses import replace
    import vietdoc.ml.qwen_evidence as evidence
    original = evidence.table_layout
    def reused(source, is_scalar, *, invoice=False, confirm_fringe=None):
        assert not invoice  # Receipt processing must keep the original header boundary.
        assert confirm_fringe is None  # No model items can confirm a row at the boundary.
        layout = original(source, is_scalar, invoice=invoice, confirm_fringe=confirm_fringe)
        return replace(layout, rows=[layout.rows[0], layout.rows[0]])
    monkeypatch.setattr(evidence, 'table_layout', reused)
    assert run(dict(payload(), items=[]), source_rows(row())).payload['items'] == []


def test_thirty_rows_recover_without_truncating_or_reusing_sources():
    from dataclasses import replace
    header = source_rows()
    blocks = list(header.blocks)
    for i in range(30):
        y = .15+.025*i
        blocks.extend(replace(b, block_id=f'r{i}-{j}', quad=((x,y),(x+.08,y),(x+.08,y+.01),(x,y+.01)))
                      for j, (b,x) in enumerate(zip(source_rows(row()).blocks[5:], X)))
    result = run(dict(payload(), items=[]), replace(header, blocks=tuple(blocks)))
    assert result.payload['items'] == [row()]*30
    assert len([m for m in result.field_metadata if m['path'].startswith('/items/')]) == 150
    assert len(result.raw_candidates['item_recoveries']) == 30
    final = next(m for m in result.field_metadata if m['path']=='/items/29/line_total')
    assert final['source_regions'][0]['ocr_block_ids'] == ['r29-4']


def test_thirty_one_rows_refuse_recovery_instead_of_silent_truncation():
    from dataclasses import replace
    header = source_rows()
    blocks = list(header.blocks)
    for i in range(31):
        y=.15+.025*i
        blocks.extend(replace(b,block_id=f'r{i}-{j}',quad=((x,y),(x+.08,y),(x+.08,y+.01),(x,y+.01)))
                      for j,(b,x) in enumerate(zip(source_rows(row()).blocks[5:],X)))
    result=run(dict(payload(),items=[]),replace(header,blocks=tuple(blocks)))
    assert result.payload['items']==[]
    assert not result.raw_candidates.get('item_recoveries')


def test_ocr_reading_order_cannot_recover_a_row_physically_above_headers():
    from dataclasses import replace
    source=source_rows(row())
    headers=tuple(replace(b,quad=tuple((x,y+.35) for x,y in b.quad)) for b in source.blocks[:5])
    result=run(dict(payload(),items=[]),replace(source,blocks=headers+source.blocks[5:]))
    assert result.payload['items']==[]
    assert not result.raw_candidates.get('item_recoveries')


def test_overlapping_header_roles_cannot_authorize_recovery():
    from dataclasses import replace
    source=source_rows(row())
    blocks=list(source.blocks)
    blocks[3]=replace(blocks[3],quad=((.62,.05),(.88,.05),(.88,.09),(.62,.09)))
    result=run(dict(payload(),items=[]),replace(source,blocks=tuple(blocks)))
    assert result.payload['items']==[]


def test_unrelated_upper_row_does_not_hide_a_real_lower_row():
    from dataclasses import replace
    lower=dict(row(),description='Trà')
    source=source_rows(row(),lower)
    blocks=list(source.blocks)
    for i in (*range(5),*range(10,15)):
        blocks[i]=replace(blocks[i],quad=tuple((x,y+.35) for x,y in blocks[i].quad))
    result=run(dict(payload(),items=[]),replace(source,blocks=tuple(blocks)))
    assert result.payload['items']==[lower]
    ids={bid for m in result.field_metadata for region in m['source_regions'] for bid in region['ocr_block_ids']}
    assert ids=={f'b{i}' for i in range(10,15)}
