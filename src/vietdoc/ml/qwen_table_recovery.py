"""Recover only observed cells under five unique, geometrically bound headers."""
from collections import Counter

from vietdoc.pipeline.extraction.baseline import _normalize
from vietdoc.pipeline.extraction.ocr_input import horizontally_separate, same_visual_row

COLUMNS = ('description', 'quantity', 'unit', 'unit_price', 'line_total')


def observed_rows(layout, matcher, is_scalar, *, columns=COLUMNS):
    if (layout is None or not layout.geometric or matcher is None
            or {h.role for h in layout.headers} != set(columns) or len(layout.headers) != len(columns)):
        return {}
    header_cells = [(h.role, b) for h in layout.headers for _, b in h.parts]
    headers = {b.block_id for _, b in header_cells}
    if (len(headers) != len(header_cells)
            or (columns == COLUMNS and any(not horizontally_separate(a, b) for i, (role, a) in enumerate(header_cells)
                   for other_role, b in header_cells[i+1:] if role != other_role))):
        return {}
    header_bottom = max(p[1] for _, b in header_cells for p in b.quad)
    uses = Counter(b.block_id for row in layout.rows for cells in row.values() for b in cells)
    def separate_columns(left, right):
        if columns == COLUMNS:
            return horizontally_separate(left, right)
        # Context footprints may share background edges, but never another cell's center.
        lx,rx = sum(p[0] for p in left.quad)/4, sum(p[0] for p in right.quad)/4
        return not (left.x <= rx <= max(p[0] for p in left.quad)
                    or right.x <= lx <= max(p[0] for p in right.quad))
    recovered = {}
    for index, row in enumerate(layout.rows):
        if columns != COLUMNS:
            # A competing value invalidates that cell, not independent row evidence.
            row = {key: cells for key, cells in row.items() if len(cells) == 1}
        if (any(len(cells) != 1 for cells in row.values()) or not row.get('description')
                or set(row) - set(COLUMNS)):
            continue
        blocks = [cells[0] for cells in row.values()]
        if (any(b.quad is None or (min(p[1] for p in b.quad) < header_bottom if columns == COLUMNS
                                  else b.y <= header_bottom)
                or b.block_id in headers or uses[b.block_id] != 1 or is_scalar(b.text)
                for b in blocks)
                or any(not same_visual_row(a, b) or not separate_columns(a, b)
                       for i, a in enumerate(blocks) for b in blocks[i+1:])):
            continue
        values, matches = {}, {}
        for key, cells in row.items():
            block = cells[0]
            value, state, _ = _normalize(key, block.text)
            if state != 'present' or value is None:
                continue
            match = matcher(f'/items/{index}/{key}', block.text, (block.block_id,))
            if (match['source_regions'] and all(region['ocr_block_ids'] == [block.block_id]
                                                for region in match['source_regions'])):
                values[key], matches[key] = value, match
        if 'description' in values and any(key in values for key in ('quantity', 'unit_price', 'line_total')):
            recovered[index] = (values, matches)
    return recovered
