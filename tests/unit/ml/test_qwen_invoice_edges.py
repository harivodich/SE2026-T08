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


@pytest.mark.parametrize("kind", ["receipt", "invoice"])
@pytest.mark.parametrize("defect", [None, "missing", "duplicate", "overlap", "invalid"])
def test_touching_header_cannot_supply_a_model_omission_in_dense_tables(kind, defect):
    xs = (.05, .2, .45, .63, .8)
    first = [("2", .05, .236), ("Bút", .2, .236), ("5000", .45, .236),
             ("cái", .63, .236), ("10000", .8, .236)]
    if defect == "missing":
        first.pop(3)
    if defect == "duplicate":
        first.append(("3", .05, .236))
    if defect == "overlap":
        first = [(v, x, .226) for v, x, _ in first]
    if defect == "invalid":
        first[0] = ("SL?", .05, .236)
    headings = ("SL", "Tên hàng", "Đơn giá", "Đơn vị", "Thành tiền")
    other = ("3", "Vở", "2000", "tập", "6000")
    source = page(*((v, x, .2) for v, x in zip(headings, xs)), *first,
                  *((v, x, .279) for v, x in zip(other, xs)))
    info = ImageInfo(100, 100, "RGB", "uint8")
    prep = PreparedPage(0, info, info, "test", "available", ((1,0,0),(0,1,0),(0,0,1)), None)
    # v10 never synthesizes a missing model row from a touching header band.
    payload, raw, fields, warnings, _ = verify({"items": []}, source, prep, document_type=kind)
    assert [i["description"] for i in payload["items"]] == ["Vở"]
    assert raw["model_output"]["items"] == []
    assert any(w["code"] == "OCR_TABLE_RECOVERED" for w in warnings)
    region = next(f for f in fields if f["path"] == "/items/0/description")["source_regions"][0]
    assert region["ocr_block_ids"] == [source.blocks[-4].block_id]


@pytest.mark.parametrize("kind", ["invoice", "receipt"])
@pytest.mark.parametrize("case", ["touch", "partial", "uneven", "duplicate-cell", "duplicate-model",
                                  "bad-model", "missing-cell", "too-deep", "absent-model", "clear"])
def test_adjacent_second_row_cannot_hide_or_fabricate_the_first_row(kind, case):
    xs = (.04, .22, .4, .58, .77)
    headings = ("SL", "Tên hàng", "Đơn giá", "Đơn vị", "Thành tiền")
    first = ["2", "Sổ lò xo", "12500", "cái", "25000"]
    next_row = ["1", "Bút", "3000", "cái", "3000"]
    y = {"too-deep": .229, "clear": .242}.get(case, .236)
    cells = [(v, x, .241 if ((case == "partial" and i in (0, 2, 4)) or (case == "uneven" and i == 4)) else y)
             for i, (v, x) in enumerate(zip(first, xs)) if case != "missing-cell" or i != 3]
    if case == "duplicate-cell":
        cells.append(("3", xs[0], y))
    source = page(*((v, x, .204 if case == "uneven" and i == 4 else .2)
                    for i, (v, x) in enumerate(zip(headings, xs))), *cells,
                  *((v, x, .274) for v, x in zip(next_row, xs)))
    info = ImageInfo(100, 100, "RGB", "uint8")
    prep = PreparedPage(0, info, info, "test", "available", ((1,0,0),(0,1,0),(0,0,1)), None)
    item = dict(quantity="2", description=first[1], unit_price="12500.0", unit="cái", line_total="25000")
    if case == "bad-model":
        item["unit_price"] = "1250"
    items = [item] * (2 if case == "duplicate-model" else 0 if case == "absent-model" else 1)
    out, raw, fields, _, _ = verify({"items": items}, source, prep, document_type=kind)
    assert raw["model_output"]["items"] == items
    assert out["items"][-1]["description"] == "Bút"
    if case in ("touch", "partial", "clear", "uneven"):
        assert len(out["items"]) == 2
        by_path = {field["path"]: field for field in fields}
        for i, key in enumerate(item):
            field = by_path[f"/items/0/{key}"]
            assert field["source_regions"][0]["ocr_block_ids"] == [f"b{5+i}"]
            assert field["confidence"] is None
    else:
        assert len(out["items"]) == 1


@pytest.mark.parametrize("case", ["sidebar", "plain", "no-anchor", "extra", "wrong", "deep", "missing"])
def test_split_heading_and_first_row_require_independent_model_confirmation(case):
    columns = (.03, .18, .34, .50, .65)
    headers = list(zip(("Số", "Tên hàng", "Đơn giá", "Thành tiền", "Đơn vị"), columns, [.2]*5))
    if case != "no-anchor":
        headers.append(("Cửa hàng: A", .83, .2))
    headers.append(("lượng", .03, .235))
    y = .26 if case == "deep" else .271
    cells = [(v, x, y) for v, x in zip(("3", "Vở", "4000", "12000", "cái"), columns)]
    if case != "plain":
        cells.append(("Ngày bán: 01/02/2026", .83, .277))
    if case == "extra":
        cells.append(("7", .77, .276))
    source = page(*headers, *cells)
    item = dict(quantity="4" if case == "wrong" else "3", description="Vở",
                unit_price="4000", line_total="12000", unit="cái")
    info = ImageInfo(100, 100, "RGB", "uint8")
    prep = PreparedPage(0, info, info, "test", "available", ((1,0,0),(0,1,0),(0,0,1)), None)
    out, _, fields, _, _ = verify({"items": [] if case == "missing" else [item]},
                                  source, prep, document_type="receipt")
    if case in ("sidebar", "plain"):
        assert out["items"] == [item]
        evidence = {f["path"]: f["source_regions"] for f in fields}
        for i, key in enumerate(item):
            assert evidence["/items/0/" + key][0]["ocr_block_ids"] == [f"b{len(headers)+i}"]
    else:
        assert out["items"] == []
