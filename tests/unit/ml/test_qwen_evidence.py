"""Conservative evidence checks use fictional OCR only, never model weights."""
import json
import time
import pytest

from vietdoc.contracts.ocr import ImageInfo, OcrBlock, OcrPage, PreparedPage
from test_compute_extractor import extractor_with_raw, payload


def page(*blocks):
    return OcrPage(0, 100, 100, "fixture.v1", tuple(
        OcrBlock(f"b{i}", text, ((x,y),(x+.08,y),(x+.08,y+.04),(x,y+.04)), None, None)
        for i, (text, x, y) in enumerate(blocks)))


def run(data, source):
    image = ImageInfo(100, 100, "RGB", "uint8")
    prepared = PreparedPage(0, image, image, "fixture.v1", "available", ((1,0,0),(0,1,0),(0,0,1)), None)
    return extractor_with_raw(json.dumps(data)).extract(source, prepared,
        {"document_type": "receipt", "ocr_provenance": {}}, deadline=time.monotonic()+5)


def test_sparse_hallucination_abstains_and_retains_raw_candidate():
    row = dict(description="Phở", quantity="2", unit=None, unit_price="40000", line_total="80000")
    original = dict(payload(), merchant_name="Cửa hàng A", items=[row])
    result = run(original, page(("Chào quý khách", .1, .1)))
    assert result.payload["merchant_name"] is None
    assert result.payload["total_amount"] is None
    assert result.payload["items"] == []
    assert result.raw_candidates["model_output"] == original
    assert any(i["code"] == "ITEM_UNSUPPORTED" for i in result.issues)
    from vietdoc.contracts.compute import BUSINESS_SCHEMA, ComputeContracts
    ComputeContracts().validate(BUSINESS_SCHEMA, result.payload)
    assert "Cửa hàng A" not in json.dumps(result.field_metadata, ensure_ascii=False)
    assert "Cửa hàng A" not in json.dumps(result.issues, ensure_ascii=False)


@pytest.mark.parametrize("key,value,label", [
    ("transaction_date", "2026-02-31", "Ngày"),
    ("transaction_time", "25:99", "Giờ"),
    ("merchant_name", "N/A", "Cửa hàng"),
    ("merchant_name", "???", "Cửa hàng"),
])
def test_exact_ocr_text_does_not_bypass_semantic_validation(key, value, label):
    result = run(dict(payload(), **{key: value}), page((f"{label}: {value}", .05, .1)))
    assert result.payload[key] is None
    assert result.field_states[f"/{key}"] == "unknown"
    metadata = next(m for m in result.field_metadata if m["path"] == f"/{key}")
    assert metadata["source_regions"] == []
    assert "FIELD_NOT_LOCATED" in metadata["review_flags"]
    assert result.raw_candidates["model_output"][key] == value


@pytest.mark.parametrize("key,value,label,raw", [
    ("transaction_date", "2026-02-28", "Ngày", "28/02/2026"),
    ("transaction_time", "23:59", "Giờ", "23:59"),
    ("merchant_name", "Cửa hàng A", "Cửa hàng", "Cửa hàng A"),
])
def test_valid_semantic_values_keep_the_model_canonical_value(key, value, label, raw):
    result = run(dict(payload(), **{key: value}), page((f"{label}: {raw}", .05, .1)))
    assert result.payload[key] == value


def test_real_row_keeps_description_and_supported_cells_with_swapped_or_missing_cells():
    row = dict(description="Phở", quantity="40000", unit=None, unit_price="2", line_total="80000")
    source = page(("Tên hàng", .05, .1), ("SL", .25, .1), ("Đơn giá", .45, .1), ("Thành tiền", .7, .1),
                  ("Phở", .05, .2), ("2", .25, .2), ("40.000", .45, .2))
    result = run(dict(payload(), items=[row]), source)
    assert result.payload["items"] == [dict(description="Phở", quantity=None, unit=None, unit_price=None, line_total=None)]
    field = next(x for x in result.field_metadata if x["path"] == "/items/0/description")
    assert field["source_regions"][0]["ocr_block_ids"] == ["b4"]
    assert field["confidence"] is None


@pytest.mark.parametrize('sidebar', ['Cửa hàng: Quán A', 'Ghi chú'])
def test_same_geometric_header_band_survives_interleaved_sidebar(sidebar):
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    source = page(('Tên hàng', .4, .1), (sidebar, .05, .1), ('SL', .6, .1),
                  ('Thành tiền', .85, .1), ('Phở', .4, .2), ('2', .6, .2),
                  ('80.000', .85, .2))
    result = run(dict(payload(), items=[row]), source)
    assert result.payload['items'] == [row]
    field = next(m for m in result.field_metadata if m['path'] == '/items/0/description')
    assert field['source_regions'][0]['ocr_block_ids'] == ['b4']


def test_geometric_header_discovery_still_stops_at_footer_with_amount_first():
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    note = dict(description='Khuyến mại', quantity='1', unit=None, unit_price=None, line_total='1000')
    source = page(('Tên hàng', .4, .1), ('Ghi chú', .05, .1), ('SL', .6, .1),
                  ('Thành tiền', .85, .1), ('Phở', .4, .2), ('2', .6, .2),
                  ('80.000', .85, .2), ('80.000', .85, .3), ('Tổng tiền', .4, .3),
                  ('Khuyến mại', .4, .4), ('1', .6, .4), ('1.000', .85, .4))
    result = run(dict(payload(), items=[row, note]), source)
    assert result.payload['items'] == [row]
    assert any(i['code'] == 'ITEM_UNSUPPORTED' for i in result.issues)


@pytest.mark.parametrize('sidebar', ['Cửa hàng: Quán A', 'Tổng tiền: 80.000'])
def test_combined_scalar_in_separate_left_panel_does_not_truncate_table(sidebar):
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    source = page(('Tên hàng', .4, .1), ('SL', .6, .1), ('Thành tiền', .85, .1),
                  (sidebar, .05, .15), ('Phở', .37, .2), ('2', .6, .2), ('80.000', .85, .2),
                  ('Tổng tiền: 80.000', .4, .3), ('Khuyến mại', .4, .4), ('1.000', .85, .4))
    result = run(dict(payload(), items=[row]), source)
    assert result.payload['items'] == [row]


def test_scalar_overlapping_table_left_edge_remains_a_boundary():
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    source = page(('Tên hàng', .4, .1), ('SL', .6, .1), ('Thành tiền', .85, .1),
                  ('Tổng tiền: 80.000', .37, .2), ('Phở', .4, .3), ('2', .6, .3), ('80.000', .85, .3))
    result = run(dict(payload(), items=[row]), source)
    assert result.payload['items'] == []


@pytest.mark.parametrize('split_header', [False, True])
def test_right_metadata_panel_preserves_all_table_rows_and_numeric_evidence(split_header):
    first = dict(description='Phở', quantity='2', unit='ly', unit_price='40000', line_total='80000')
    second = dict(description='Trà', quantity='1', unit='ly', unit_price='20000', line_total='20000')
    headers = [('Tên hàng', .05, .1), ('Số' if split_header else 'SL', .25, .1),
               ('Đơn vị', .4, .1), ('Đơn giá', .55, .1), ('Thành tiền', .7, .1)]
    if split_header:
        headers.append(('lượng', .25, .14))
    source = page(*headers, ('Cửa hàng: Quán A', .85, .1),
                  ('Phở', .05, .24), ('2', .25, .24), ('ly', .4, .24),
                  ('40.000', .55, .24), ('80.000', .7, .24), ('Ngày bán: 12/04/2026', .85, .24),
                  ('Trà', .05, .34), ('1', .25, .34), ('ly', .4, .34),
                  ('20.000', .55, .34), ('20.000', .7, .34),
                  ('Tổng tiền: 100.000', .7, .44))
    result = run(dict(payload(), items=[first, second]), source)
    assert result.payload['items'] == [first, second]
    quantity = next(m for m in result.field_metadata if m['path'] == '/items/0/quantity')
    assert quantity['source_regions']
    assert quantity['confidence'] is None


def test_unanchored_right_scalar_is_not_assumed_to_be_a_metadata_panel():
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    source = page(('Tên hàng', .05, .1), ('SL', .25, .1), ('Thành tiền', .7, .1),
                  ('Tổng tiền: 80.000', .85, .2),
                  ('Phở', .05, .3), ('2', .25, .3), ('80.000', .7, .3))
    assert run(dict(payload(), items=[row]), source).payload['items'] == []


@pytest.mark.parametrize('detached', [False, True])
def test_right_scalar_footer_below_table_still_stops_later_rows(detached):
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    note = dict(description='Khuyến mại', quantity='1', unit=None, unit_price=None, line_total='1000')
    source = page(('Tên hàng', .05, .1), ('SL', .25, .1), ('Thành tiền', .7, .1),
                  ('Cửa hàng: Quán A', .85, .1),
                  ('Phở', .05, .2), ('2', .25, .2), ('80.000', .7, .2),
                  ('Tổng tiền:' if detached else 'Tổng tiền: 80.000', .85, .3),
                  ('Khuyến mại', .05, .4), ('1', .25, .4), ('1.000', .7, .4))
    assert run(dict(payload(), items=[row, note]), source).payload['items'] == [row]


def test_anchored_right_panel_does_not_hide_later_footer_amounts_before_label():
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    note = dict(description='Khuyến mại', quantity='1', unit=None, unit_price=None, line_total='1000')
    source = page(('Tên hàng', .05, .1), ('SL', .25, .1), ('Thành tiền', .7, .1),
                  ('Cửa hàng: Quán A', .85, .1),
                  ('Phở', .05, .2), ('2', .25, .2), ('80.000', .7, .2),
                  ('80.000', .7, .3), ('Tổng tiền:', .85, .3),
                  ('Khuyến mại', .05, .4), ('1', .25, .4), ('1.000', .7, .4))
    assert run(dict(payload(), items=[row, note]), source).payload['items'] == [row]


def test_right_aligned_body_cell_can_extend_beyond_the_header_text_envelope():
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    source = page(('Tên hàng', .05, .1), ('SL', .25, .1), ('Thành tiền', .7, .1),
                  ('Cửa hàng: Quán A', .9, .1),
                  ('Phở', .05, .2), ('2', .25, .2), ('80.000', .8, .2),
                  ('Ngày bán: 12/04/2026', .9, .2))
    assert run(dict(payload(), items=[row]), source).payload['items'] == [row]


def test_right_panel_without_body_does_not_invent_a_table_row():
    source = page(('Tên hàng', .05, .1), ('SL', .25, .1), ('Thành tiền', .7, .1),
                  ('Cửa hàng: Quán A', .85, .1), ('Tổng tiền: 0', .85, .2))
    assert run(dict(payload(), items=[]), source).payload['items'] == []


def test_detached_scalar_label_is_not_assumed_to_be_a_complete_sidebar():
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    source = page(('Tên hàng', .4, .1), ('SL', .6, .1), ('Thành tiền', .85, .1),
                  ('Tổng tiền:', .05, .2), ('Phở', .4, .3), ('2', .6, .3), ('80.000', .85, .3))
    assert run(dict(payload(), items=[row]), source).payload['items'] == []


@pytest.mark.parametrize('interleaved_body', [False, True])
def test_vertical_quantity_header_uses_observed_fragments_and_physical_body_boundary(interleaved_body):
    row = dict(description='Phở', quantity='2', unit='ly', unit_price='40000', line_total='80000')
    blocks = [('Tên hàng', .05, .1), ('Số', .25, .1), ('Đơn vị', .4, .1),
              ('Đơn giá', .55, .1), ('Thành tiền', .8, .1), ('lượng', .25, .14),
              ('Phở', .05, .24), ('2', .25, .24), ('ly', .4, .24),
              ('40.000', .55, .24), ('80.000', .8, .24)]
    if interleaved_body:
        blocks[5], blocks[6] = blocks[6], blocks[5]
    result = run(dict(payload(), items=[row]), page(*blocks))
    assert result.payload['items'] == [row]
    metadata = next(m for m in result.field_metadata if m['path'] == '/items/0/quantity')
    assert metadata['source_regions'][0]['ocr_block_ids'] == ['b7']


def test_competing_vertical_header_fragments_are_not_arbitrarily_selected():
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    source = page(('Tên hàng', .05, .1), ('Số', .25, .1), ('Thành tiền', .8, .1),
                  ('lượng', .25, .14), ('lượng', .25, .15),
                  ('Phở', .05, .24), ('2', .25, .24), ('80.000', .8, .24))
    assert run(dict(payload(), items=[row]), source).payload['items'] == []


def test_overlapping_same_line_words_are_not_treated_as_a_vertical_header():
    row = dict(description='Phở', quantity='2', unit='ly', unit_price='40000', line_total='80000')
    source = page(('Tên hàng', .05, .1), ('Số', .25, .1), ('Đơn vị', .4, .1),
                  ('Đơn giá', .55, .1), ('Thành tiền', .8, .1), ('lượng', .25, .11),
                  ('Phở', .05, .24), ('2', .25, .24), ('ly', .4, .24),
                  ('40.000', .55, .24), ('80.000', .8, .24))
    result = run(dict(payload(), items=[row]), source)
    assert result.payload['items'] != [row]


def test_known_label_on_second_header_line_keeps_its_role():
    row = dict(description='Phở', quantity='2', unit='ly', unit_price='40000', line_total='80000')
    source = page(('Tên hàng', .05, .1), ('Số', .25, .1), ('Đơn vị', .4, .14),
                  ('Đơn giá', .55, .1), ('Thành tiền', .8, .1), ('lượng', .25, .14),
                  ('Phở', .05, .24), ('2', .25, .24), ('ly', .4, .24),
                  ('40.000', .55, .24), ('80.000', .8, .24))
    assert run(dict(payload(), items=[row]), source).payload['items'] == [row]


def test_body_words_do_not_complete_an_unresolved_header():
    row = dict(description='lượng', quantity='2', unit=None, unit_price=None, line_total='80000')
    source = page(('Tên hàng', .05, .1), ('Số', .25, .1), ('Thành tiền', .8, .1),
                  ('lượng', .25, .3), ('2', .4, .3), ('80.000', .8, .3))
    assert run(dict(payload(), items=[row]), source).payload['items'] == []


def test_headerless_model_roles_keep_only_same_row_observed_values_with_warning():
    row = dict(description='Phở', quantity='2', unit='ly', unit_price='40000', line_total='80000')
    source = page(('Phở', .05, .2), ('2', .25, .2), ('ly', .4, .2), ('40.000', .55, .2), ('80.000', .8, .2))
    result = run(dict(payload(), items=[row]), source)
    assert result.payload['items'] == [row]
    assert any(i['code'] == 'COLUMN_ROLES_INFERRED' and i['severity'] == 'warning' for i in result.issues)
    assert result.field_states['/items'] == 'present'
    fields = [m for m in result.field_metadata if m['path'].startswith('/items/0/')]
    assert all('COLUMN_ROLE_INFERRED' in m['review_flags'] and m['confidence'] is None for m in fields)
    quantity = next(m for m in fields if m['path'].endswith('/quantity'))
    assert quantity['source_regions'][0]['ocr_block_ids'] == ['b1']


def test_headerless_unobserved_value_is_removed_and_adjacent_row_cannot_support_it():
    row = dict(description='Phở', quantity='2', unit='ly', unit_price='50000', line_total='80000')
    source = page(('Phở', .05, .2), ('2', .25, .2), ('ly', .4, .2), ('80.000', .8, .2),
                  ('Cà phê', .05, .3), ('50.000', .55, .3))
    result = run(dict(payload(), items=[row]), source)
    assert result.payload['items'] == [dict(row, unit_price=None)]
    field = next(m for m in result.field_metadata if m['path'].endswith('/unit_price'))
    assert field['source_regions'] == [] and 'FIELD_NOT_LOCATED' in field['review_flags']


def test_headerless_identical_values_preserve_value_without_inventing_source_assignment():
    row = dict(description='Phở', quantity='1', unit=None, unit_price='80000', line_total='80000')
    source = page(('Phở', .05, .2), ('1', .25, .2), ('80.000', .55, .2), ('80.000', .8, .2))
    result = run(dict(payload(), items=[row]), source)
    assert result.payload['items'] == [row]
    ambiguous = [m for m in result.field_metadata if m['path'].endswith(('/unit_price', '/line_total'))]
    assert all(m['source_regions'] == [] and 'SOURCE_AMBIGUOUS' in m['review_flags'] for m in ambiguous)


def test_headerless_same_source_cell_cannot_support_price_and_total_twice():
    row = dict(description='Phở', quantity='1', unit=None, unit_price='80000', line_total='80000')
    source = page(('Phở', .05, .2), ('1', .25, .2), ('80.000', .8, .2))
    assert run(dict(payload(), items=[row]), source).payload['items'] == []


def test_headerless_duplicate_claims_and_scalar_footers_are_rejected():
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    source = page(('Phở', .05, .2), ('2', .25, .2), ('80.000', .8, .2),
                  ('Tổng tiền', .05, .3), ('1', .25, .3), ('80.000', .8, .3))
    assert run(dict(payload(), items=[row, row]), source).payload['items'] == []
    assert run(dict(payload(), items=[dict(row, description='Tổng tiền', quantity='1')]), source).payload['items'] == []


def test_headerless_two_descriptions_cannot_share_the_same_numeric_source_cells():
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    other = dict(row, description='Cà phê')
    source = page(('Phở', .05, .2), ('Cà phê', .2, .2), ('2', .4, .2), ('80.000', .8, .2))
    assert run(dict(payload(), items=[row, other]), source).payload['items'] == []


def test_headerless_more_than_profile_rows_never_selects_an_arbitrary_anchor():
    row = dict(description='Phở', quantity='2', unit=None, unit_price=None, line_total='80000')
    blocks = [(text, x, .02 + i*.028) for i in range(31)
              for text, x in [('Phở', .05), ('2', .4), ('80.000', .8)]]
    assert run(dict(payload(), items=[row]), page(*blocks)).payload['items'] == []


def test_repeated_rows_and_header_are_never_arbitrarily_selected():
    row = dict(description="Phở", quantity="2", unit=None, unit_price=None, line_total="80000")
    header = dict(row, description="Tên hàng")
    source = page(("Tên hàng", .05, .1), ("SL", .25, .1), ("Thành tiền", .7, .1),
                  ("Phở", .05, .2), ("2", .25, .2), ("80.000", .7, .2),
                  ("Phở", .05, .3), ("2", .25, .3), ("80.000", .7, .3))
    result = run(dict(payload(), items=[row, header]), source)
    assert result.payload["items"] == []
    assert any(i["code"] == "ITEM_AMBIGUOUS" for i in result.issues)


def test_unique_row_cannot_be_consumed_twice_and_total_needs_label():
    row = dict(description="Phở", quantity="2", unit=None, unit_price=None, line_total="80000")
    source = page(("Tên hàng", .05, .1), ("SL", .25, .1), ("Thành tiền", .7, .1),
                  ("Phở", .05, .2), ("2", .25, .2), ("80.000", .7, .2))
    result = run(dict(payload(), items=[row, row]), source)
    assert result.payload["items"] == []
    assert len(result.raw_candidates["dropped_items"]) == 2
    assert result.payload["total_amount"] is None


def test_repeated_descriptions_use_corresponding_numeric_columns():
    source = page(("Tên hàng", .05, .1), ("SL", .25, .1), ("Đơn giá", .45, .1), ("Thành tiền", .7, .1),
                  ("Phở", .05, .2), ("2", .25, .2), ("40.000", .45, .2), ("80.000", .7, .2),
                  ("Phở", .05, .3), ("1", .25, .3), ("30.000", .45, .3), ("30.000", .7, .3))
    first = dict(description="Phở", quantity="2.000", unit=None, unit_price="40000", line_total="80000")
    second = dict(description="Phở", quantity="1", unit=None, unit_price="30000", line_total="30000")
    result = run(dict(payload(), items=[second, first]), source)
    assert result.payload["items"] == [second, first]
    assert next(m for m in result.field_metadata if m["path"] == "/items/1/quantity")["source_regions"][0]["ocr_block_ids"] == ["b5"]


def test_repeated_descriptions_abstain_when_columns_conflict_or_do_not_corroborate():
    source = page(("Tên hàng", .05, .1), ("SL", .25, .1), ("Đơn giá", .45, .1),
                  ("Phở", .05, .2), ("2", .25, .2), ("40.000", .45, .2),
                  ("Phở", .05, .3), ("1", .25, .3), ("30.000", .45, .3))
    conflict = dict(description="Phở", quantity="2", unit=None, unit_price="30000", line_total=None)
    no_numbers = dict(description="Phở", quantity=None, unit=None, unit_price=None, line_total=None)
    result = run(dict(payload(), items=[conflict, no_numbers]), source)
    assert result.payload["items"] == []
    assert len(result.raw_candidates["dropped_items"]) == 2


def test_repeated_description_missing_numeric_cell_remains_a_possible_match():
    source = page(("Tên hàng", .05, .1), ("SL", .25, .1), ("Thành tiền", .7, .1),
                  ("Phở", .05, .2), ("2", .25, .2), ("80.000", .7, .2),
                  ("Phở", .05, .3), ("1", .25, .3))
    row = dict(description="Phở", quantity=None, unit=None, unit_price=None, line_total="80000")
    result = run(dict(payload(), items=[row]), source)
    assert result.payload["items"] == []
    assert result.raw_candidates["dropped_items"] == [{"index": 0, "code": "ITEM_AMBIGUOUS"}]


def test_inline_alias_support_has_no_fabricated_bbox_and_keeps_canonical_decimal():
    result = run(dict(payload(), total_amount="80000.00"), page(("Phải trả: 80.000", .05, .1)))
    assert result.payload["total_amount"] == "80000.00"
    meta = next(m for m in result.field_metadata if m["path"] == "/total_amount")
    assert meta["source_regions"] == []
    assert "SOURCE_MATCH_UNAVAILABLE" in meta["review_flags"]


def test_decimal_ocr_is_interpreted_as_vietnamese_source_not_model_decimal():
    result = run(dict(payload(), total_amount="1.234"), page(("Tổng tiền", .05, .1), ("1.234", .4, .1)))
    assert result.payload["total_amount"] is None


def test_invoice_alias_headers_preserve_row_and_missing_cell():
    from vietdoc.contracts.compute import ComputeContracts
    fields, _ = ComputeContracts().business_fields("invoice")
    data = {key: None for key in fields}
    data["items"] = [dict(description="Trà", quantity=None, unit=None, unit_price="13000", line_total="26000")]
    source = page(("Mặt hàng / dịch vụ", .05, .1), ("Giá bán", .45, .1), ("Cộng dòng", .7, .1),
                  ("Trà", .05, .2), ("13.000", .45, .2))
    image = ImageInfo(100, 100, "RGB", "uint8")
    prepared = PreparedPage(0, image, image, "fixture.v1", "available", ((1,0,0),(0,1,0),(0,0,1)), None)
    result = extractor_with_raw(json.dumps(data)).extract(source, prepared,
        {"document_type": "invoice", "ocr_provenance": {}}, deadline=time.monotonic()+5)
    assert result.payload["items"][0]["description"] == "Trà"
    assert result.payload["items"][0]["unit_price"] == "13000"
    assert result.payload["items"][0]["line_total"] is None


def test_total_does_not_use_model_value_to_choose_between_same_line_amounts():
    source = page(("Tổng tiền", .05, .1), ("80.000", .4, .1), ("100.000", .7, .1))
    result = run(dict(payload(), total_amount="80000"), source)
    assert result.payload["total_amount"] is None
    assert any(i["code"] == "SOURCE_AMBIGUOUS" and i["paths"] == ["/total_amount"] for i in result.issues)


@pytest.mark.parametrize("key,value,label,raw", [
    ("invoice_number", "HD-123", "Mã chứng từ", "HD-123"),
    ("issue_date", "2026-08-03", "Ngày phát hành", "03/08/2026"),
    ("seller_name", "Công ty A", "Bên cung cấp", "Công ty A"),
    ("buyer_name", "Công ty B", "Khách hàng", "Công ty B"),
    ("buyer_name", "Công ty B", "Khách mua", "Công ty B"),
])
def test_invoice_observed_semantic_labels_are_supported(key, value, label, raw):
    from vietdoc.contracts.compute import ComputeContracts
    from vietdoc.ml.qwen_evidence import verify
    fields, _ = ComputeContracts().business_fields("invoice")
    data = {field: None for field in fields}
    data.update(items=[], **{key: value})
    checked, _, _, _, _ = verify(data, page((f"{label}: {raw}", .05, .1)), None)
    assert checked[key] == value


def test_invoice_conflicting_semantic_labels_still_abstain():
    from vietdoc.contracts.compute import ComputeContracts
    from vietdoc.ml.qwen_evidence import verify
    fields, _ = ComputeContracts().business_fields("invoice")
    data = {field: None for field in fields}
    data.update(items=[], seller_name="Công ty A")
    checked, _, _, _, _ = verify(data, page(
        ("Bên cung cấp: Công ty A", .05, .1),
        ("Bên bán: Công ty B", .05, .2),
    ), None)
    assert checked["seller_name"] is None


@pytest.mark.parametrize("key,label,raw,expected", [
    ("total_amount", "Tổng tiền", "80.000 đ", "80000"),
    # Existing vi-VND.v2/test_money_canonical removes trailing fractional zeros.
    ("total_amount", "Phải trả", "1.234,50 đ", "1234.5"),
    ("transaction_date", "Ngày", "03/08/2026", "2026-08-03"),
    ("transaction_time", "Giờ", "23:59", "23:59"),
    ("merchant_name", "Cửa hàng", "Cửa hàng A", "Cửa hàng A"),
])
@pytest.mark.parametrize("model_value", [None, "unsupported"])
def test_inline_scalar_recovery_is_observed_bound_reviewed_and_raw_preserved(key, label, raw, expected, model_value):
    # Money/date model values must remain schema-valid before evidence verification.
    if key == "total_amount" and model_value is not None:
        model_value = "99999"
    if key == "transaction_date" and model_value is not None:
        model_value = "2020-01-01"
    if key == "transaction_time" and model_value is not None:
        model_value = "01:01"
    data = dict(payload(), **{key: model_value})
    source = page((f"{label}: {raw}", .05, .1))
    result = run(data, source)
    assert result.payload[key] == expected
    assert result.raw_candidates["model_output"] == data
    assert result.field_states[f"/{key}"] == "present"
    meta = next(m for m in result.field_metadata if m["path"] == f"/{key}")
    assert meta["raw_value"] == raw
    assert meta["evidence_text"] == source.blocks[0].text
    assert meta["value_origin"] == "prediction"
    assert meta["source_regions"][0]["ocr_block_ids"] == ["b0"]
    assert meta["source_regions"][0]["quad"] == [list(point) for point in source.blocks[0].quad]
    assert meta["confidence"] is meta["confidence_method"] is None
    assert {"OCR_SCALAR_RECOVERED", "SOURCE_REGION_FULL_BLOCK", "CONFIDENCE_UNCALIBRATED"} <= set(meta["review_flags"])
    assert any(i["code"] == "OCR_SCALAR_RECOVERED" and i["severity"] == "warning" for i in result.issues)
    assert result.raw_candidates["scalar_recoveries"][f"/{key}"]["ocr_block_ids"] == ["b0"]


@pytest.mark.parametrize("other", ["Tổng tiền: 80.000 đ", "Tổng tiền: 90.000 đ", "Tổng tiền", "Tổng tiền: ???"])
def test_inline_scalar_recovery_rejects_all_competing_role_occurrences(other):
    result = run(dict(payload(), total_amount=None), page(("Tổng tiền: 80.000 đ", .05, .1), (other, .05, .3)))
    assert result.payload["total_amount"] is None
    assert "scalar_recoveries" not in result.raw_candidates


@pytest.mark.parametrize("raw", ["???", "N/A", "không đọc được", "80.000 đ hoặc 90.000 đ"])
def test_inline_scalar_recovery_never_replaces_with_invalid_or_unreadable_value(raw):
    result = run(dict(payload(), total_amount=None), page((f"Tổng tiền: {raw}", .05, .1)))
    assert result.payload["total_amount"] is None
    assert "scalar_recoveries" not in result.raw_candidates


def test_inline_scalar_recovery_never_uses_detached_or_unlabeled_amount():
    result = run(dict(payload(), total_amount=None), page(("Tổng tiền", .05, .1), ("80.000 đ", .4, .1)))
    assert result.payload["total_amount"] is None
    result = run(dict(payload(), total_amount=None), page(("80.000 đ", .4, .1)))
    assert result.payload["total_amount"] is None


def test_inline_scalar_recovery_requires_prepared_geometry_and_successful_binding(monkeypatch):
    from vietdoc.ml import qwen_evidence
    data = dict(payload(), total_amount=None)
    source = page(("Tổng tiền: 80.000 đ", .05, .1))
    assert qwen_evidence.verify(data, source, None)[0]["total_amount"] is None
    monkeypatch.setattr(qwen_evidence.BoundEvidence, "__call__", lambda *a, **k: {"source_regions": []})
    result = run(data, source)
    assert result.payload["total_amount"] is None
    assert "scalar_recoveries" not in result.raw_candidates


def test_inline_scalar_recovery_leaves_supported_canonical_model_spelling_unchanged():
    result = run(dict(payload(), total_amount="80000.00"), page(("Tổng tiền: 80.000 đ", .05, .1)))
    assert result.payload["total_amount"] == "80000.00"
    assert "scalar_recoveries" not in result.raw_candidates


@pytest.mark.parametrize("raw", ["not JSON", "{}"])
def test_inline_scalar_recovery_does_not_hide_raw_schema_failure(raw):
    from vietdoc.pipeline.service import ComputeFailure
    image = ImageInfo(100, 100, "RGB", "uint8")
    prepared = PreparedPage(0, image, image, "fixture.v1", "available", ((1,0,0),(0,1,0),(0,0,1)), None)
    with pytest.raises(ComputeFailure) as error:
        extractor_with_raw(raw).extract(page(("Tổng tiền: 80.000 đ", .05, .1)), prepared,
            {"document_type": "receipt", "ocr_provenance": {}}, deadline=time.monotonic()+5)
    assert error.value.code == "OUTPUT_INVALID"


def test_inline_scalar_recovery_preserves_partial_ocr_warning():
    from dataclasses import replace
    from vietdoc.contracts.ocr import UnreadableRegion
    source = page(("Tổng tiền: 80.000 đ", .05, .1))
    source = replace(source, artifact_version=2, unreadable_regions=(
        UnreadableRegion("u0", ((.5,.5),(.6,.5),(.6,.6),(.5,.6)), None, None),))
    result = run(dict(payload(), total_amount=None), source)
    assert result.payload["total_amount"] == "80000"
    meta = next(m for m in result.field_metadata if m["path"] == "/total_amount")
    assert {"OCR_SCALAR_RECOVERED", "OCR_UNREADABLE_REGIONS", "SOURCE_OCR_INCOMPLETE"} <= set(meta["review_flags"])


def test_inline_scalar_recovery_invoice_uses_same_policy_and_preserves_raw_model():
    from vietdoc.contracts.compute import ComputeContracts
    from vietdoc.ml.qwen_evidence import verify
    fields, _ = ComputeContracts().business_fields("invoice")
    data = {key: None for key in fields}
    data.update(items=[], total_amount="99999")
    image = ImageInfo(100, 100, "RGB", "uint8")
    prepared = PreparedPage(0, image, image, "fixture.v1", "available", ((1,0,0),(0,1,0),(0,0,1)), None)
    checked, raw, metadata, issues, states = verify(data, page(("Tổng thanh toán: 80.000 đ", .05, .1)), prepared)
    assert checked["total_amount"] == "80000"
    assert raw["model_output"] == data and data["total_amount"] == "99999"
    assert states["/total_amount"] == "present"
    assert next(m for m in metadata if m["path"] == "/total_amount")["source_regions"]
    assert any(i["code"] == "OCR_SCALAR_RECOVERED" for i in issues)
