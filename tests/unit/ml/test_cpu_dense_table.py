"""CPU prompt projection must be reversible from evidence on the full OCR page."""
from dataclasses import replace
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts.offline_qwen_server import prompt_projection
from scripts import offline_qwen_server as cpu
from test_compute_extractor import extractor_with_raw, payload
from test_qwen_evidence import page
from vietdoc.contracts.ocr import ImageInfo, PreparedPage
from vietdoc.ml.qwen_evidence import verify


IMAGE = ImageInfo(100, 100, "RGB", "uint8")
PREP = PreparedPage(0, IMAGE, IMAGE, "test", "available", ((1,0,0),(0,1,0),(0,0,1)), None)


def grid(headings=True, count=12):
    blocks = [("Mã hóa đơn: X", .1, .01)]
    if headings:
        blocks.extend((v, .05 + .17*j, .09) for j, v in enumerate(("Đơn giá", "Tên hàng", "Đơn vị", "SL")))
    for i in range(count):
        cells = [f"{100+i} đ", f"Trà {i}", "hộp", "2"]
        if not headings:
            cells.insert(0, f"{200+i*2} đ")
        blocks.extend((v, .05 + .17*j, .16 + i*.06) for j, v in enumerate(cells))
    return page(*blocks, ("Tổng tiền: 9999", .1, .94))


def vote(i):
    return dict(description=f"Trà {i}", unit="hộp", quantity="2",
                unit_price=str(100+i), line_total=str(200+i*2))


def test_four_visible_columns_never_supply_missing_line_total():
    source = grid()
    short, mode = prompt_projection(source, PREP, "invoice")
    assert len(short.blocks) < len(source.blocks)
    assert short.blocks[0] == source.blocks[0] and short.blocks[-1] == source.blocks[-1]
    original = {"items": [vote(0)]}
    payload, raw, meta, issues, _ = verify(original, source, PREP, document_type="invoice", projection=mode)
    assert len(payload["items"]) == 12
    assert raw["model_output"] == original
    assert all(x["line_total"] is None for x in payload["items"])
    assert all(not x["source_regions"] for x in meta if x["path"].endswith("/line_total"))
    assert any(x["code"] == "OCR_TABLE_RECOVERED" for x in issues)


def test_headerless_needs_consistent_model_votes_and_keeps_original_boxes():
    source = grid(False)
    short, mode = prompt_projection(source, PREP, "receipt")
    assert len(short.blocks) < len(source.blocks)
    votes = [vote(i) for i in range(12) if any(b.text == f"Trà {i}" for b in short.blocks)]
    assert 2 <= len(votes) < 12
    def extract(items):
        return verify({"items": items}, source, PREP, document_type="receipt", projection=mode)
    incomplete = extract(votes[:1])
    assert len(incomplete[0]["items"]) <= 1
    assert any(i["code"] == "TABLE_PROJECTION_UNCONFIRMED" for i in incomplete[3])
    assert len(extract([votes[0], votes[0]])[0]["items"]) <= 1
    payload, _, fields, issues, _ = extract(votes)
    assert payload["items"] == [vote(i) for i in range(12)]
    assert any(i["code"] == "COLUMN_ROLES_INFERRED" for i in issues)
    assert all("COLUMN_ROLE_INFERRED" in f["review_flags"] and f["confidence"] is None for f in fields)
    assert len({b for f in fields for r in f["source_regions"] for b in r["ocr_block_ids"]}) == 60
    assert len(verify({"items": votes}, source, PREP, document_type="receipt")[0]["items"]) < 12


def test_inconsistent_row_preserves_printed_amounts_without_inventing_quantity():
    source = grid(False)
    blocks = list(source.blocks)
    blocks[5] = replace(blocks[5], text="7")
    source = replace(source, blocks=tuple(blocks))
    short, mode = prompt_projection(source, PREP, "invoice")
    assert blocks[5] in short.blocks
    votes = [vote(i) for i in range(1, 12) if any(b.text == f"Trà {i}" for b in short.blocks)]
    votes.append(dict(vote(0), quantity="7", line_total="700"))
    out, raw, fields, issues, _ = verify({"items": votes}, source, PREP,
                                         document_type="invoice", projection=mode)
    assert out["items"][0] == dict(vote(0), quantity=None)
    assert raw["model_output"]["items"][-1]["line_total"] == "700"
    assert any(x["code"] == "OCR_ROW_CONFLICT" for x in issues)
    f = {x["path"]: x for x in fields}
    assert f["/items/0/line_total"]["source_regions"][0]["ocr_block_ids"] == ["b1"]
    assert not f["/items/0/quantity"]["source_regions"]


@pytest.mark.parametrize("defect", ["overlap", "competing", "missing", "mixed", "small"])
def test_irregular_grid_falls_back_to_original(defect):
    source = grid(False, count=4 if defect == "small" else 12)
    blocks = list(source.blocks)
    if defect == "overlap":
        blocks[6] = replace(blocks[6], quad=blocks[7].quad)
    if defect == "competing":
        blocks.insert(6, replace(blocks[6], block_id="extra"))
    if defect == "missing":
        blocks.pop(6)
    if defect == "mixed":
        blocks[6] = replace(blocks[6], text="Tổng tiền: 123")
    source = replace(source, blocks=tuple(blocks))
    assert prompt_projection(source, PREP, "invoice")[0] is source


@pytest.mark.parametrize("case", ["confirmed", "ambiguous", "retry", "invalid", "short_budget"])
def test_model_can_retry_only_one_independent_subset_within_shared_deadline(monkeypatch, case):
    loader = object.__new__(cpu.CpuLoader)
    loader.config = extractor_with_raw("{}").loader.config
    source = grid(False)
    def generation(indices):
        data = dict(payload(), items=[vote(i) for i in indices])
        return cpu.Generation(json.dumps(data), "stop", 100, 80, 5, {"prompt_sha256": "abc"})

    first = generation([0, 1] if case == "confirmed" else [0])
    if case == "invalid":
        first = replace(first, raw="{}")
    second = generation([7] if case == "ambiguous" else [7, 8])
    loader._generate = Mock(side_effect=[first, second])
    monkeypatch.setattr(cpu, "time", SimpleNamespace(monotonic=Mock(side_effect=[0, 5, 10])))
    deadline = 6 if case == "short_budget" else 20
    result = loader.generate(source, PREP, {}, "receipt", deadline=deadline)
    assert loader._generate.call_count == (2 if case in ("retry", "ambiguous") else 1)
    assert all(c.args[-1] == deadline for c in loader._generate.call_args_list)
    if case == "retry":
        assert result.raw == second.raw and result.provenance["first_input_tokens"] == 100
        assert result.seconds == 10
        assert loader._generate.call_args.args[-2] == cpu.ALTERNATE
    else:
        assert result is first


def test_identical_lines_cannot_confirm_missing_headers():
    source = grid(False)
    blocks = list(source.blocks)
    for index in range(1, 61):
        blocks[index] = replace(blocks[index], text=blocks[1 + (index - 1) % 5].text)
    duplicate = replace(source, blocks=tuple(blocks))
    assert prompt_projection(duplicate, PREP, "receipt")[0] is duplicate


def joined_heading(case):
    body = grid(False)
    labels = ["Cộng dòng", "Giá bán", "Tên hàng", "Đơn vị", "Số lượng"]
    if case == "swapped":
        labels[0], labels[1] = labels[1], labels[0]
    if case == "duplicate":
        labels[1] = labels[0]
    if case == "unknown":
        labels[1] = "Chỉ số"
    merged = case not in ("overlap", "collision")
    header = page(*[(v, .05 + .17*i, .09) for i, v in enumerate(labels)])
    if case == "missing":
        labels[1] = ""
    cells = list(header.blocks)
    x = .30 if merged else .26 if case == "collision" else .225
    if case == "short":
        x = .16
    first = replace(cells[0], text=" ".join(labels[:2]) if merged else labels[0],
                    quad=((.05,.09),(x,.09),(x,.13),(.05,.13)))
    cells = [first, *cells[2 if merged else 1:]]
    return replace(body, blocks=(body.blocks[0], *(replace(b, block_id="head"+b.block_id)
                                                  for b in cells), *body.blocks[1:]))


@pytest.mark.parametrize("case", ["timeout", "expired", "failure", "invalid_stop", "duplicate",
                                  "literal", "valid", "late_valid", "late_invalid"])
def test_secondary_attempt_cannot_erase_grounded_rows(monkeypatch, case):
    loader = object.__new__(cpu.CpuLoader)
    loader.config = extractor_with_raw("{}").loader.config
    source = joined_heading("merged")
    def generation(indices, mode):
        data = dict(payload(), items=[vote(i) for i in indices])
        return cpu.Generation(json.dumps(data), "stop", 100, 80, 5,
                              {"prompt_sha256": "abc", "ocr": {"projection": mode}})
    first = generation([1, 2], cpu.PROJECTION)
    second = generation([0, 8, 9], cpu.ALTERNATE)
    if case in ("timeout", "expired", "failure"):
        second = cpu.MLFailure("OOM" if case == "failure" else "TIMEOUT", "generation")
    elif case == "invalid_stop":
        second = cpu.MLFailure("MODEL_OUTPUT_INVALID", "generation")
    elif case in ("duplicate", "late_invalid"):
        second = replace(second, raw='{"items":[],' + second.raw[1:])
    elif case == "literal":
        second = replace(second, raw=second.raw.replace('null', '"null"', 1))
    loader._generate = Mock(side_effect=[first, second])
    clock = iter([0, 5])
    late = case in ("expired", "late_valid", "late_invalid")
    monkeypatch.setattr(cpu, "time", SimpleNamespace(monotonic=lambda: next(clock, 20 if late else 12)))
    if late or case == "failure":
        with pytest.raises(cpu.MLFailure, match="OOM" if case == "failure" else "TIMEOUT"):
            loader.generate(source, PREP, {}, "receipt", deadline=20)
        return
    result = loader.generate(source, PREP, {}, "receipt", deadline=20)
    assert loader._generate.call_count == 2
    assert loader._generate.call_args.args[-1] == 18
    assert result.raw == (second.raw if case == "valid" else first.raw)
    mode = result.provenance["ocr"]["projection"]
    out, _, _, issues, _ = verify(json.loads(result.raw), source, PREP, document_type="receipt", projection=mode)
    assert len(out["items"]) == (12 if case == "valid" else 11)
    assert any(w["code"] == "TABLE_PROJECTION_UNCONFIRMED" for w in issues) == (case != "valid")
    if case in ("timeout", "invalid_stop"):
        assert result.provenance["retry_error"] == second.code and result.seconds == 12
    elif case in ("literal", "duplicate"):
        assert result.seconds == 12 and result.provenance["retry_error"] == "MODEL_OUTPUT_INVALID"


def test_no_fallback_on_first_timeout_or_unconfirmed_columns(monkeypatch):
    loader = object.__new__(cpu.CpuLoader)
    loader.config = extractor_with_raw("{}").loader.config
    source = joined_heading("merged")
    first = cpu.Generation(json.dumps(dict(payload(), items=[vote(1)])), "stop", 10, 10, 1, {})
    failure = cpu.MLFailure("TIMEOUT", "generation")
    monkeypatch.setattr(cpu, "time", SimpleNamespace(monotonic=lambda: 1))
    for attempts in ([failure], [first, failure]):
        loader._generate = Mock(side_effect=attempts)
        with pytest.raises(cpu.MLFailure, match="TIMEOUT"):
            loader.generate(source, PREP, {}, "receipt", deadline=20)


@pytest.mark.parametrize("case", ["merged", "overlap"])
def test_compact_heading_requires_complete_labels_and_independent_votes(case):
    source = joined_heading(case)
    short, mode = prompt_projection(source, PREP, "receipt")
    assert mode == cpu.PROJECTION and len(short.blocks) < len(source.blocks)
    assert all(b in short.blocks for b in source.blocks if b.block_id.startswith("head"))
    def run(items):
        return verify({"items": items}, source, PREP, document_type="receipt", projection=mode)
    assert any(i["code"] == "TABLE_PROJECTION_UNCONFIRMED" for i in run([vote(0)] * 2)[3])
    result, raw, fields, issues, _ = run([vote(0), vote(1)])
    assert result["items"] == [vote(i) for i in range(12)]
    assert len(raw["model_output"]["items"]) == 2
    assert any(i["code"] == "COLUMN_ROLES_INFERRED" for i in issues)
    assert {bid for f in fields for region in f["source_regions"] for bid in region["ocr_block_ids"]} == {
        f"b{i}" for i in range(1, 61)}


@pytest.mark.parametrize("case", ["swapped", "duplicate", "unknown", "missing", "short", "collision"])
def test_uncertain_heading_must_not_shorten_the_prompt(case):
    source = joined_heading(case)
    assert prompt_projection(source, PREP, "receipt") == (source, None)


@pytest.mark.parametrize("alternate", [False, True])
def test_heading_edge_needs_first_row_once_even_if_amounts_are_equal(alternate):
    source = joined_heading("merged")
    equal = {"b1": "100 đ", "b5": "1"}
    source = replace(source, blocks=tuple(replace(b, text=equal[b.block_id]) if b.block_id in equal else b
                                          for b in source.blocks))

    def shifted(block, dy):
        return replace(block, quad=tuple((x, y + dy) for x, y in block.quad))

    def shift_header(dy):
        return replace(source, blocks=tuple(shifted(b, dy) if b.block_id.startswith("head") else b
                                            for b in source.blocks))

    crowded = shift_header(.034)
    short, mode = prompt_projection(crowded, PREP, "receipt", alternate=alternate)
    assert mode == (cpu.ALTERNATE if alternate else cpu.PROJECTION)
    assert {f"b{i}" for i in range(1, 6)} <= {b.block_id for b in short.blocks}

    def confirmed(indices):
        items = [vote(i) if i else dict(vote(i), quantity="1", line_total="100") for i in indices]
        result = verify({"items": items}, crowded, PREP,
                        document_type="receipt", projection=mode)
        return not any(i["code"] == "TABLE_PROJECTION_UNCONFIRMED" for i in result[3])

    a, b = (9, 10) if alternate else (1, 2)
    assert confirmed([0, a])
    assert not confirmed([a, b])
    assert not confirmed([0, 0, a])
    assert prompt_projection(shift_header(.043), PREP, "receipt", alternate=alternate)[1] is None

    bad = dict(vote(0), line_total="12345")
    for items in ([bad, vote(a), vote(b)], [vote(a), vote(b)]):
        result, raw, fields, issues, _ = verify({"items": items}, crowded, PREP,
                                                document_type="receipt", projection=mode)
        assert raw["model_output"]["items"] == items
        assert result["items"] == [vote(i) for i in range(1, 12)]
        assert any(i["code"] == "TABLE_PROJECTION_UNCONFIRMED" for i in issues)
        assert {bid for f in fields for reg in f["source_regions"] for bid in reg["ocr_block_ids"]} == {
            f"b{i}" for i in range(6, 61)}
