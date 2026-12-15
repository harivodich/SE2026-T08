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


def verify(payload, page, prepared, *, document_type=None, projection=None):
    source = snapshot_page(page, prepared)
    role = _role
    receipt_layout = None
    if document_type == 'receipt':
        from vietdoc.ml.qwen_receipt_layout import layout_view, receipt_table
        from vietdoc.ml.qwen_receipt_evidence import receipt_role
        role = lambda text: receipt_role(text, _role)
        view = layout_view(source)
        if view is not None:
            receipt_layout = receipt_table(view, role)
            if receipt_layout is not None:
                source = view
    original = deepcopy(payload)
    payload = deepcopy(payload)
    matcher = BoundEvidence(page, prepared) if prepared is not None else None
    layout_failed = False
    layout = None
    stacked = False

    def confirms_first_row(observed):
        return sum(all(item.get(k) is not None and _equal(k, item[k], raw)
                       for k, raw in observed.items()) for item in payload["items"]) == 1

    try:
        mapped = replace(source, blocks=tuple(replace(b, text=HEADER_ALIASES.get(norm(b.text), b.text)) for b in source.blocks))
        layout = receipt_layout or table_layout(mapped, lambda text: _table_scalar(text) or
                              norm(text.partition(":")[0]) in SCALAR_ALIASES, invoice=document_type == 'invoice',
                              confirm_fringe=confirms_first_row if matcher and payload.get("items") else None)
        if document_type == 'receipt' and not layout.located:
            from vietdoc.ml.qwen_receipt_evidence import stacked_receipt_layout
            stacked_layout = stacked_receipt_layout(mapped, _role)
            if stacked_layout is not None:
                layout, stacked = stacked_layout, True
        rows, located = layout.rows, layout.located
    except BaselineError:
        rows, located = [], False
        layout_failed = True
    # Explicit owner-approved policy: infer roles only when no header is observable.
    # Baseline extraction and located/ambiguous tables keep their strict column rules.
    infer_roles = (not located and not layout_failed
                   and not any(norm(b.text) in HEADERS for b in mapped.blocks))
    from vietdoc.ml.qwen_dense_table import ALTERNATE, PROJECTION, dense_grid
    grid = None
    skip_first = False
    projected_grid = projection in (PROJECTION, ALTERNATE)
    if projected_grid and matcher is not None:
        proposal = dense_grid(snapshot_page(page, prepared), matcher, _role, alternate=projection == ALTERNATE)
        if proposal:
            columns_ok, first_ok = proposal.confirmation(payload["items"], _equal)
            if columns_ok:
                grid = proposal
                rows, located, infer_roles, stacked = grid.rows, True, False, bool(grid.anchors)
                skip_first = not first_ok
    table_ids = {b.block_id for row in rows for blocks in row.values() for b in blocks}
    if skip_first:
        # Reserve the original source index and keep its cells out of scalar evidence.
        rows = [{}, *rows[1:]]
    metadata, issues, states, dropped = [], [], {"/items": "present" if located else "unknown"}, []
    recoveries = {}
    timestamps = {}
    merchants = {}
    header_bound = {}
    merchant_method = 'unique-receipt-header-layout.v1'
    ignored_merchant_labels = set()
    if document_type == 'receipt' and matcher is not None:
        from vietdoc.ml.qwen_receipt_evidence import receipt_merchant_header, receipt_timestamp, receipt_model_header, receipt_summary
        timestamps = receipt_timestamp(source, payload, role)
        proposal = receipt_merchant_header(source, role)
        if proposal is None:
            proposal = receipt_model_header(source, payload, receipt_layout, timestamps, role)
            merchant_method = 'model-corroborated-receipt-header.v1'
        if proposal is not None:
            fields, anchors, ignored_labels = proposal
            bound = {}
            for key, blocks in [*fields.items(), ('merchant_name', anchors)]:
                for block in blocks:
                    match = matcher(f'/{key}', block.text, (block.block_id,))
                    if (match['source_regions'] and all(region['ocr_block_ids'] == [block.block_id]
                                                        for region in match['source_regions'])):
                        bound[block.block_id] = match
            if all(b.block_id in bound for blocks in [*fields.values(), anchors] for b in blocks):
                merchants = {key: (blocks, bound) for key, blocks in fields.items()}
                header_bound = bound
                ignored_merchant_labels = ignored_labels

    def issue(code, path):
        if any(existing["id"] == f"{code}:{path}" for existing in issues):
            return
        issues.append(dict(id=f"{code}:{path}", code=code, severity="warning", paths=[path],
                           message=("Vai trò cột do mô hình suy luận; cần đối chiếu chứng từ trước khi duyệt."
                                    if code == 'COLUMN_ROLES_INFERRED' else
                                    "Giá trị được xác minh từ nội dung OCR; cần đối chiếu chứng từ trước khi duyệt."
                                    if code == 'OCR_SCALAR_RECOVERED' else
                                    "Dòng đầu sát tiêu đề chưa được xác nhận. Hãy đối chiếu dòng này với ảnh gốc."
                                    if code == 'TABLE_PROJECTION_UNCONFIRMED' and skip_first else
                                    "Không xác nhận được vai trò cột. Hãy đối chiếu toàn bộ bảng với ảnh gốc."
                                    if code == 'TABLE_PROJECTION_UNCONFIRMED' else
                                    "Các số trên dòng không khớp. Hãy kiểm tra số lượng, đơn giá và thành tiền."
                                    if code == 'OCR_ROW_CONFLICT' else
                                    ("Dòng hàng được khôi phục từ các ô OCR. Cần đối chiếu trước khi duyệt."
                                     if grid else "Dòng hàng được khôi phục từ bảng OCR có tiêu đề; cần đối chiếu trước khi duyệt.")
                                    if code == 'OCR_TABLE_RECOVERED' else
                                    "Ngày–giờ có nguồn OCR nhưng không có nhãn giao dịch; cần xác nhận vai trò trước khi duyệt."
                                    if code == 'TRANSACTION_ROLE_INFERRED' else
                                    "Tên quán/địa chỉ suy ra từ cụm đầu hóa đơn; chữ OCR và vai trò phải được đối chiếu trước khi duyệt."
                                    if code == 'MERCHANT_ROLE_INFERRED' else "OCR evidence requires source review.")))

    if projected_grid and (grid is None or skip_first):
        issue("TABLE_PROJECTION_UNCONFIRMED", "/items")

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
                meta.update(recovered_match, path=path, raw_value=raw,
                            evidence_text=' '.join(b.text for b in blocks))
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
                elif (document_type == "invoice" and require_unique_scope and len(blocks) == 1
                      and role(blocks[0].text) == (key, raw) and blocks[0].quad is not None):
                    # An inline value has no separate rectangle. Bind the complete label/value block.
                    block = blocks[0]
                    full = matcher(path, block.text, (block.block_id,))
                    if full["source_regions"] and all(r["ocr_block_ids"] == [block.block_id]
                                                      for r in full["source_regions"]):
                        meta.update(full, raw_value=raw, evidence_text=block.text)
                        flags.append("SOURCE_REGION_FULL_BLOCK")
                    else:
                        flags.append("SOURCE_MATCH_UNAVAILABLE")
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
            if key in ('merchant_name', 'merchant_address') and block.block_id in ignored_merchant_labels:
                continue
            if (key == 'merchant_address' and document_type == 'receipt'
                    and norm(block.text.partition(':')[0]) == 'đc' and block.block_id not in header_bound):
                continue
            label = role(block.text)
            if not label or label[0] != key:
                continue
            occurrences.append((block, label[1]))
            if label[1]:
                choices.append((label[1], (block,)))
                continue
            for candidate in source.blocks:
                if (candidate.block_id not in table_ids and candidate is not block and role(candidate.text) is None
                        and norm(candidate.text) not in HEADERS and (key not in NUMERIC or NUMBER.fullmatch(candidate.text.strip()))
                        and same_visual_row(block, candidate)
                        and horizontally_separate(block, candidate)):
                    choices.append((candidate.text, (candidate,)))
        recovered_match = None
        if key == 'total_amount' and document_type == 'receipt' and matcher is not None:
            if receipt_layout is not None and not any(raw for _, raw in occurrences):
                # Bare labels in the new layout need semantic footer ownership.
                choices = []
            pairs = receipt_summary(source, receipt_layout or layout, role)
            if pairs:
                bound = {}
                for _, amount, label in pairs:
                    for block in (amount, label):
                        match = matcher('/total_amount', block.text, (block.block_id,))
                        if match['source_regions'] and all(r['ocr_block_ids'] == [block.block_id] for r in match['source_regions']):
                            bound[block.block_id] = match
                if all(b.block_id in bound for _, amount, label in pairs for b in (amount, label)):
                    model_value = payload[key]
                    payload[key] = pairs[0][0]
                    blocks = tuple(amount for _, amount, _ in pairs)
                    choices = [(blocks[0].text, blocks)]
                    recovered_match = dict(bound[blocks[0].block_id],
                        source_regions=[region for b in blocks for region in bound[b.block_id]['source_regions']])
                    recoveries['/total_amount'] = dict(method='receipt-summary-column.v1', model_value=model_value,
                        value=payload[key], ocr_block_ids=[b.block_id for b in blocks],
                        context_block_ids=[label.block_id for _, _, label in pairs])
        if not occurrences and key in merchants:
            blocks, bound = merchants[key]
            raw = ' '.join(b.text for b in blocks)
            value, state, _ = _normalize(key, raw)
            if state == 'present' and value is not None:
                recoveries[f'/{key}'] = dict(method=merchant_method,
                    model_value=payload[key], observed_text=raw, value=value,
                    ocr_block_ids=[b.block_id for b in blocks],
                    context_block_ids=[b.block_id for b in proposal[1]])
                payload[key] = value
                choices = [(raw, blocks)]
                recovered_match = dict(bound[blocks[0].block_id],
                    source_regions=[region for b in blocks for region in bound[b.block_id]['source_regions']])
        if not occurrences and key in timestamps:
            raw, block = timestamps[key]
            match = matcher(f'/{key}', block.text, (block.block_id,))
            if (match['source_regions'] and all(region['ocr_block_ids'] == [block.block_id]
                                                for region in match['source_regions'])):
                choices = [(raw, (block,))]
                recovered_match = match
                recoveries[f'/{key}'] = dict(method='observed-receipt-timestamp.v1',
                    model_value=payload[key], observed_text=block.text, observed_value=raw,
                    value=payload[key], ocr_block_ids=[block.block_id])
        if len(occurrences) == 1 and matcher is not None:
            block, raw = occurrences[0]
            if (recovered_match is None and raw and block.block_id not in table_ids and block.quad is not None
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
        if key in timestamps and recovered_match is not None:
            metadata[-1]['review_flags'].append('TRANSACTION_ROLE_INFERRED')
            issue('TRANSACTION_ROLE_INFERRED', f'/{key}')
        if key in merchants and recovered_match is not None:
            metadata[-1]['review_flags'].append('MERCHANT_ROLE_INFERRED')
            issue('MERCHANT_ROLE_INFERRED', f'/{key}')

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
    recovery_options = dict(columns=('description', 'quantity', 'unit_price', 'line_total')) if receipt_layout is not None else {}
    recoverable = grid.recovered if grid else observed_rows(
        layout, matcher, lambda text: role(text) is not None or norm(text) in HEADERS, **recovery_options)
    method = ("observed-receipt-four-header-ocr.v1" if receipt_layout is not None
              else "observed-five-header-ocr.v1")
    if grid:
        method = "model-confirmed-columns.v1" if grid.anchors else "visible-four-columns.v1"
    recovered_cells, item_recoveries = {}, []
    for idx, (values, matches) in recoverable.items():
        if skip_first and idx == 0:
            continue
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
                method=method, fields=changes))
        accepted_by_row[idx] = (item, row, original_index)
    accepted = []
    order = sorted(accepted_by_row) if recoverable else list(accepted_by_row)
    for idx in order:
        item, row, _ = accepted_by_row[idx]
        if grid and idx in grid.conflicts:
            item["quantity"] = None
            issue("OCR_ROW_CONFLICT", f"/items/{len(accepted)}/quantity")
        if infer_roles or stacked:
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
                  inferred=infer_roles or stacked, recovered_match=recovered_cells.get((idx, key)),
                  table_recovered=(idx, key) in recovered_cells)
            if receipt_layout is not None and len(blocks) > 1:
                metadata[-1]['review_flags'].append('SOURCE_AMBIGUOUS')
                issue('SOURCE_AMBIGUOUS', f'/items/{index}/{key}')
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
