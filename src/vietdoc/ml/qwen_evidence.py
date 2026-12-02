"""Conservative source checks for schema-valid Qwen predictions."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal, InvalidOperation

from vietdoc.pipeline.extraction.baseline import _label, _normalize, _table_scalar
from vietdoc.pipeline.extraction.evidence_adapter import BoundEvidence
from vietdoc.pipeline.extraction.ocr_input import BaselineError, norm, same_visual_row, horizontally_separate, snapshot_page
from vietdoc.pipeline.extraction.table import HEADERS, HEADER_ALIASES, NUMBER, table_layout

SCALAR_ALIASES = {"phải trả": "total_amount", "điểm bán": "merchant_name",
                  "nơi bán": "merchant_address", "lúc": "transaction_time",
                  "mã chứng từ": "invoice_number", "ngày phát hành": "issue_date",
                  "bên cung cấp": "seller_name", "khách hàng": "buyer_name",
                  "khách mua": "buyer_name"}
NUMERIC = {"quantity", "unit_price", "line_total", "subtotal", "total_amount", "tax_amount", "discount_amount"}


def _role(text):
    label = _label(text)
    if label:
        return label
    name, separator, raw = text.partition(":")
    key = SCALAR_ALIASES.get(norm(name))
    return (key, raw.strip() if separator else None) if key else None


def _equal(key, predicted, raw):
    value, state, _ = _normalize(key, raw)
    if state != "present" or value is None:
        return False
    if key in NUMERIC:
        try:
            return Decimal(predicted) == Decimal(value)
        except InvalidOperation:
            return False
    return norm(predicted) == norm(value)


def _distinct_cells(choices):
    owners = {}

    def place(role, seen):
        for block in choices[role]:
            if block.block_id in seen:
                continue
            seen.add(block.block_id)
            owner = owners.get(block.block_id)
            if owner is None or place(owner, seen):
                owners[block.block_id] = role
                return True
        return False

    return all(place(role, set()) for role in sorted(choices, key=lambda role: len(choices[role])))


def _inferred_rows(item, source):
    description = item.get('description')
    if description is None:
        return []
    anchors = [b for b in source.blocks if b.quad is not None and not _role(b.text)
               and not NUMBER.fullmatch(b.text.strip()) and _equal('description', description, b.text)]
    if len(anchors) > 30:
        return []
    rows = []
    for anchor in anchors:
        cells = [b for b in source.blocks if b.block_id != anchor.block_id and b.quad is not None
                 and not _role(b.text) and same_visual_row(anchor, b) and horizontally_separate(anchor, b)]
        # A five-column row cannot justify searching an unbounded crowded region.
        if len(cells) > 20 or any(not same_visual_row(a, b) for a in cells for b in cells):
            continue
        row = {'description': [anchor]}
        for key in ('quantity', 'unit', 'unit_price', 'line_total'):
            if item.get(key) is not None:
                matches = [b for b in cells if _equal(key, item[key], b.text)]
                if matches:
                    row[key] = matches
        roles = {key: value for key, value in row.items() if key != 'description'}
        if sum(key in roles for key in ('quantity', 'unit_price', 'line_total')) < 2:
            continue
        if _distinct_cells(roles):
            rows.append((anchor.block_id, row))
    return rows


def verify(payload, page, prepared):
    source = snapshot_page(page, prepared)
    original = deepcopy(payload)
    payload = deepcopy(payload)
    matcher = BoundEvidence(page, prepared) if prepared is not None else None
    layout_failed = False
    layout = None
    try:
        mapped = replace(source, blocks=tuple(replace(b, text=HEADER_ALIASES.get(norm(b.text), b.text)) for b in source.blocks))
        layout = table_layout(mapped, lambda text: _table_scalar(text) or
                              norm(text.partition(":")[0]) in SCALAR_ALIASES)
        rows, located = layout.rows, layout.located
    except BaselineError:
        rows, located = [], False
        layout_failed = True
    # Explicit owner-approved policy: infer roles only when no header is observable.
    # Baseline extraction and located/ambiguous tables keep their strict column rules.
    infer_roles = (not located and not layout_failed
                   and not any(norm(b.text) in HEADERS for b in mapped.blocks))
    table_ids = {b.block_id for row in rows for blocks in row.values() for b in blocks}
    metadata, issues, states, dropped = [], [], {"/items": "present" if located else "unknown"}, []
    recoveries = {}

    def issue(code, path):
        if any(existing["id"] == f"{code}:{path}" for existing in issues):
            return
        issues.append(dict(id=f"{code}:{path}", code=code, severity="warning", paths=[path],
                           message=("Vai trò cột do mô hình suy luận; cần đối chiếu chứng từ trước khi duyệt."
                                    if code == 'COLUMN_ROLES_INFERRED' else
                                    "Giá trị được khôi phục từ nhãn OCR; cần đối chiếu chứng từ trước khi duyệt."
                                    if code == 'OCR_SCALAR_RECOVERED' else
                                    "Dòng hàng được khôi phục từ bảng OCR có tiêu đề; cần đối chiếu trước khi duyệt."
                                    if code == 'OCR_TABLE_RECOVERED' else "OCR evidence requires source review.")))

    def field(path, key, target, choices, reason="FIELD_UNSUPPORTED", require_unique_scope=False,
              inferred=False, recovered_match=None, table_recovered=False):
        value = target[key]
        matches = [(raw, blocks) for raw, blocks in choices if value is not None and _equal(key, value, raw)]
        flags = ["CONFIDENCE_UNCALIBRATED", "MODEL_VALUE_UNVERIFIED"]
        if inferred:
            flags.append('COLUMN_ROLE_INFERRED')
        ambiguous = len(matches) > 1 or (require_unique_scope and len(choices) > 1)
        selected = matches[0] if len(matches) == 1 and not ambiguous else None
        meta = dict(path=path, raw_value=None, value_origin="prediction", source_regions=[], ocr_score=None,
                    confidence=None, confidence_method=None, review_flags=[])
        if inferred and ambiguous and matches:
            # Exact value is observed, but no unique source box can be attributed.
            flags.append('SOURCE_AMBIGUOUS')
            issue('SOURCE_AMBIGUOUS', path)
        elif value is not None and selected is None:
            target[key] = None
            flags.append("SOURCE_AMBIGUOUS" if ambiguous else
                         "SOURCE_GEOMETRY_UNAVAILABLE" if any(b.quad is None for b in source.blocks) else reason)
            issue(flags[-1], path)
        elif selected:
            raw, blocks = selected
            if recovered_match is not None:
                # Bind the actual full block, never invent a substring rectangle.
                meta.update(recovered_match, path=path, raw_value=raw, evidence_text=blocks[0].text)
                if table_recovered:
                    flags.append('OCR_TABLE_RECOVERED')
                    issue('OCR_TABLE_RECOVERED', '/items')
                else:
                    flags.extend(('OCR_SCALAR_RECOVERED', 'SOURCE_REGION_FULL_BLOCK'))
                    issue('OCR_SCALAR_RECOVERED', path)
            elif matcher is not None:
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
        occurrences = []
        for block in source.blocks:
            label = _role(block.text)
            if not label or label[0] != key:
                continue
            occurrences.append((block, label[1]))
            if label[1]:
                choices.append((label[1], (block,)))
                continue
            for candidate in source.blocks:
                if (candidate.block_id not in table_ids and candidate is not block and _role(candidate.text) is None
                        and norm(candidate.text) not in HEADERS and (key not in NUMERIC or NUMBER.fullmatch(candidate.text.strip()))
                        and same_visual_row(block, candidate)
                        and horizontally_separate(block, candidate)):
                    choices.append((candidate.text, (candidate,)))
        recovered_match = None
        if len(occurrences) == 1 and matcher is not None:
            block, raw = occurrences[0]
            if (raw and block.block_id not in table_ids and block.quad is not None
                    and (payload[key] is None or not _equal(key, payload[key], raw))):
                value, state, _ = _normalize(key, raw)
                if state == 'present' and value is not None:
                    match = matcher(f'/{key}', block.text, (block.block_id,))
                    if (match['source_regions'] and all(region['ocr_block_ids'] == [block.block_id]
                                                        for region in match['source_regions'])):
                        recoveries[f'/{key}'] = dict(method='unique-inline-ocr.v1', model_value=payload[key],
                            observed_text=block.text, observed_value=raw, value=value,
                            ocr_block_ids=[block.block_id])
                        payload[key], recovered_match = value, match
        field(f"/{key}", key, payload, choices, require_unique_scope=True, recovered_match=recovered_match)

    candidates_by_item = []
    for item in payload["items"]:
        description = item.get("description")
        candidates = _inferred_rows(item, source) if infer_roles else [(i, row) for i, row in enumerate(rows) if description is not None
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
    source_claims = {}
    for candidates, _, _ in candidates_by_item:
        for idx, row in candidates:
            claims[idx] = claims.get(idx, 0) + 1
            if infer_roles:
                for blocks in row.values():
                    for block in blocks:
                        source_claims.setdefault(block.block_id, set()).add(idx)
    accepted_by_row = {}
    for original_index, (item, (candidates, requires_corroboration, matched_rows)) in enumerate(zip(payload["items"], candidates_by_item)):
        if (len(candidates) != 1 or claims[candidates[0][0]] != 1
                or (requires_corroboration and candidates[0][0] not in matched_rows)
                or (infer_roles and any(len(source_claims[b.block_id]) != 1
                    for blocks in candidates[0][1].values() for b in blocks))):
            code = ("ITEM_AMBIGUOUS" if candidates else
                    "ITEM_GEOMETRY_UNAVAILABLE" if not located and any(b.quad is None for b in source.blocks)
                    else "ITEM_UNSUPPORTED")
            dropped.append({"index": original_index, "code": code})
            issue(code, "/items")
            continue
        idx, row = candidates[0]
        accepted_by_row[idx] = (item, row, original_index)
    from vietdoc.ml.qwen_table_recovery import COLUMNS, observed_rows
    recoverable = observed_rows(layout, matcher, lambda text: _role(text) is not None or norm(text) in HEADERS)
    recovered_cells, item_recoveries = {}, []
    for idx, (values, matches) in recoverable.items():
        item, row, original_index = accepted_by_row.get(idx, (dict.fromkeys(COLUMNS), rows[idx], None))
        changes = {}
        for key, value in values.items():
            block = row[key][0]
            if item.get(key) is None or not _equal(key, item[key], block.text):
                changes[key] = dict(model_value=item.get(key), observed_text=block.text,
                                    value=value, ocr_block_ids=[block.block_id])
                item[key] = value
                recovered_cells[idx, key] = matches[key]
        if changes:
            item_recoveries.append(dict(source_row=idx, model_index=original_index,
                method='observed-five-header-ocr.v1', fields=changes))
        accepted_by_row[idx] = (item, row, original_index)
    accepted = []
    order = sorted(accepted_by_row) if recoverable else list(accepted_by_row)
    for idx in order:
        item, row, _ = accepted_by_row[idx]
        if infer_roles:
            issue('COLUMN_ROLES_INFERRED', '/items')
        index = len(accepted)
        accepted.append(item)
        for recovery in item_recoveries:
            if recovery['source_row'] == idx:
                recovery['path'] = f'/items/{index}'
        for key in item:
            blocks = row.get(key, ())
            choices = [(" ".join(b.text for b in blocks), tuple(blocks))] if key == "description" and blocks else [(b.text, (b,)) for b in blocks]
            field(f"/items/{index}/{key}", key, item, choices, require_unique_scope=True,
                  inferred=infer_roles, recovered_match=recovered_cells.get((idx, key)),
                  table_recovered=(idx, key) in recovered_cells)
    payload["items"] = accepted
    if infer_roles and accepted:
        states['/items'] = 'present'
    for code in ["MODEL_OUTPUT_REQUIRES_REVIEW", *source.review_flags]:
        issue(code, "/")
    raw_candidates = {"model_output": original, "dropped_items": dropped}
    if item_recoveries:
        raw_candidates['item_recoveries'] = item_recoveries
    if recoveries:
        raw_candidates['scalar_recoveries'] = recoveries
    return payload, raw_candidates, metadata, issues, states
