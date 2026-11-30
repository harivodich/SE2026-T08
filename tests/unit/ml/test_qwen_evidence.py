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
