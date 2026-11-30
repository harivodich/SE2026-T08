"""Conservative source checks for schema-valid Qwen predictions."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal, InvalidOperation

from vietdoc.pipeline.extraction.baseline import _label, _normalize, _table_scalar
from vietdoc.pipeline.extraction.evidence_adapter import BoundEvidence
from vietdoc.pipeline.extraction.ocr_input import BaselineError, norm, same_visual_row, horizontally_separate, snapshot_page
from vietdoc.pipeline.extraction.table import HEADERS, NUMBER, table_rows

SCALAR_ALIASES = {"phải trả": "total_amount", "điểm bán": "merchant_name",
                  "nơi bán": "merchant_address", "lúc": "transaction_time"}
HEADER_ALIASES = {"mặt hàng / dịch vụ": "tên hàng", "giá bán": "đơn giá", "cộng dòng": "thành tiền"}
NUMERIC = {"quantity", "unit_price", "line_total", "subtotal", "total_amount", "tax_amount", "discount_amount"}


def _role(text):
    label = _label(text)
    if label:
        return label
    name, separator, raw = text.partition(":")
    key = SCALAR_ALIASES.get(norm(name))
    return (key, raw.strip() if separator else None) if key else None


def _equal(key, predicted, raw):
    if key not in NUMERIC and norm(predicted) == norm(raw):
        return True
    value, state, _ = _normalize(key, raw)
    if state != "present" or value is None:
        return False
    if key in NUMERIC:
        try:
            return Decimal(predicted) == Decimal(value)
        except InvalidOperation:
            return False
    return norm(predicted) == norm(value)


def verify(payload, page, prepared):
    source = snapshot_page(page, prepared)
    original = deepcopy(payload)
    payload = deepcopy(payload)
    matcher = BoundEvidence(page, prepared) if prepared is not None else None
    try:
        mapped = replace(source, blocks=tuple(replace(b, text=HEADER_ALIASES.get(norm(b.text), b.text)) for b in source.blocks))
        rows, located = table_rows(mapped, lambda text: _table_scalar(text) or
                                   norm(text.partition(":")[0]) in SCALAR_ALIASES)
    except BaselineError:
        rows, located = [], False
    table_ids = {b.block_id for row in rows for blocks in row.values() for b in blocks}
    metadata, issues, states, dropped = [], [], {"/items": "present" if located else "unknown"}, []

    def issue(code, path):
        if any(existing["id"] == f"{code}:{path}" for existing in issues):
            return
        issues.append(dict(id=f"{code}:{path}", code=code, severity="warning", paths=[path],
                           message="OCR evidence requires source review."))

    def field(path, key, target, choices, reason="FIELD_UNSUPPORTED", require_unique_scope=False):
        value = target[key]
        matches = [(raw, blocks) for raw, blocks in choices if value is not None and _equal(key, value, raw)]
        flags = ["CONFIDENCE_UNCALIBRATED", "MODEL_VALUE_UNVERIFIED"]
        ambiguous = len(matches) > 1 or (require_unique_scope and len(choices) > 1)
        selected = matches[0] if len(matches) == 1 and not ambiguous else None
        meta = dict(path=path, raw_value=None, value_origin="prediction", source_regions=[], ocr_score=None,
                    confidence=None, confidence_method=None, review_flags=[])
        if value is not None and selected is None:
            target[key] = None
            flags.append("SOURCE_AMBIGUOUS" if ambiguous else
                         "SOURCE_GEOMETRY_UNAVAILABLE" if any(b.quad is None for b in source.blocks) else reason)
            issue(flags[-1], path)
        elif selected:
            raw, blocks = selected
            if matcher is not None:
                match = matcher(path, raw, tuple(b.block_id for b in blocks))
                if match["source_regions"]:
                    meta.update(match)
                else:
                    flags.append("SOURCE_GEOMETRY_UNAVAILABLE" if any(b.quad is None for b in blocks) else "SOURCE_MATCH_UNAVAILABLE")
            else:
                flags.append("SOURCE_MATCHER_UNAVAILABLE")
        if source.unreadable_regions:
            flags.extend(["OCR_UNREADABLE_REGIONS", "SOURCE_OCR_INCOMPLETE"])
        if target[key] is None:
            flags.append("FIELD_NOT_LOCATED")
            issue("FIELD_NOT_LOCATED", path)
        states[path] = "present" if target[key] is not None else "unknown"
        meta["review_flags"] = list(dict.fromkeys(meta["review_flags"] + flags))
        metadata.append(meta)

    for key in (k for k in payload if k != "items"):
        choices = []
        for block in source.blocks:
            label = _role(block.text)
            if not label or label[0] != key:
                continue
            if label[1]:
                choices.append((label[1], (block,)))
                continue
            for candidate in source.blocks:
                if (candidate.block_id not in table_ids and candidate is not block and _role(candidate.text) is None
                        and norm(candidate.text) not in HEADERS and (key not in NUMERIC or NUMBER.fullmatch(candidate.text.strip()))
                        and same_visual_row(block, candidate)
                        and horizontally_separate(block, candidate)):
                    choices.append((candidate.text, (candidate,)))
        field(f"/{key}", key, payload, choices, require_unique_scope=True)

    candidates_by_item = []
    for item in payload["items"]:
        description = item.get("description")
        candidates = [(i, row) for i, row in enumerate(rows) if description is not None
                      and norm(description) not in HEADERS and row.get("description")
                      and _equal("description", description, " ".join(b.text for b in row["description"]))]
        requires_corroboration = len(candidates) > 1
        matched_rows = set()
        if requires_corroboration:
            def compatible(row):
                matched = False
                for key in ("quantity", "unit_price", "line_total"):
                    blocks = row.get(key, ())
                    if item.get(key) is None or len(blocks) != 1:
                        continue
                    _, state, _ = _normalize(key, blocks[0].text)
                    if state != "present":
                        continue
                    if not _equal(key, item[key], blocks[0].text):
                        return False, False
                    matched = True
                return True, matched
            narrowed = []
            for idx, row in candidates:
                allowed, matched = compatible(row)
                if allowed:
                    narrowed.append((idx, row))
                if matched:
                    matched_rows.add(idx)
            candidates = narrowed
        candidates_by_item.append((candidates, requires_corroboration, matched_rows))

    claims = {}
    for candidates, _, _ in candidates_by_item:
        for idx, _ in candidates:
            claims[idx] = claims.get(idx, 0) + 1
    accepted = []
    for original_index, (item, (candidates, requires_corroboration, matched_rows)) in enumerate(zip(payload["items"], candidates_by_item)):
        if (len(candidates) != 1 or claims[candidates[0][0]] != 1
                or (requires_corroboration and candidates[0][0] not in matched_rows)):
            code = ("ITEM_AMBIGUOUS" if candidates else
                    "ITEM_GEOMETRY_UNAVAILABLE" if not located and any(b.quad is None for b in source.blocks)
                    else "ITEM_UNSUPPORTED")
            dropped.append({"index": original_index, "code": code})
            issue(code, "/items")
            continue
        _, row = candidates[0]
        index = len(accepted)
        accepted.append(item)
        for key in item:
            blocks = row.get(key, ())
            choices = [(" ".join(b.text for b in blocks), tuple(blocks))] if key == "description" and blocks else [(b.text, (b,)) for b in blocks]
            field(f"/items/{index}/{key}", key, item, choices, require_unique_scope=True)
    payload["items"] = accepted
    for code in ["MODEL_OUTPUT_REQUIRES_REVIEW", *source.review_flags]:
        issue(code, "/")
    return payload, {"model_output": original, "dropped_items": dropped}, metadata, issues, states
