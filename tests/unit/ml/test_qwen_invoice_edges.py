"""Invoice headers with a small detection fringe, not shared text."""
import pytest
from test_qwen_evidence import page
from vietdoc.contracts.ocr import PreparedPage, ImageInfo
from vietdoc.ml.qwen_evidence import verify


def invoice(y, *, omit_unit=False, duplicate=False):
    item = dict(quantity="2", description="Bút mẫu", unit_price="5000", unit="cái", line_total="10000")
    xs = (.05, .2, .45, .63, .8)
    headings = ("SL", "Tên hàng", "Đơn giá", "Đơn vị", "Thành tiền")
    cells = [(v, x, y) for v, x in zip(item.values(), xs) if not (omit_unit and v == "cái")]
    if duplicate:
        cells.append(("3", .05, y))
    source = page(("Số hóa đơn: AB-123", .10, .04),
                  *((label, x, .2) for label, x in zip(headings, xs)), *cells,
                  ("Tổng tiền: 10000", .45, .34))
    info = ImageInfo(100, 100, "RGB", "uint8")
    prep = PreparedPage(0, info, info, "fixture.v1", "available", ((1,0,0),(0,1,0),(0,0,1)), None)
    payload = dict(invoice_number="AB-123", issue_date=None, seller_name=None, buyer_name=None,
                   subtotal=None, tax_amount=None, discount_amount=None, total_amount="10000", items=[item])
    return verify(payload, source, prep, document_type="invoice")


def test_complete_invoice_row_and_inline_evidence_keep_the_original_boxes():
    result = invoice(.236)
    assert result[0]["items"] == result[1]["model_output"]["items"]
    by_path = {m["path"]: m for m in result[2]}
    for key in result[0]["items"][0]:
        assert by_path["/items/0/" + key]["source_regions"]
    assert by_path["/invoice_number"]["source_regions"][0]["ocr_block_ids"] == ["b0"]
    assert by_path["/invoice_number"]["raw_value"] == "AB-123"
    assert by_path["/invoice_number"]["confidence"] is None


@pytest.mark.parametrize("y,options", [(.20, {}), (.226, {}), (.1, {}),
                                       (.236, {"omit_unit": True}), (.236, {"duplicate": True})])
def test_partial_ambiguous_or_overlapping_header_band_is_not_a_row(y, options):
    assert invoice(y, **options)[0]["items"] == []
