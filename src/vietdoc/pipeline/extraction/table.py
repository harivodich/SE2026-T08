"""Header-driven table grouping; never infer amounts or zip incomplete rows."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import re
from statistics import median
from typing import Callable

from .ocr_input import BaselineError, Block, Page, horizontally_separate, norm, same_visual_row

HEADERS = {"tên hàng": "description", "hàng hóa": "description", "mô tả": "description",
           "sl": "quantity", "số lượng": "quantity", "đvt": "unit", "đơn vị": "unit",
           "đơn vị tính": "unit", "đơn giá": "unit_price", "thành tiền": "line_total"}
HEADER_ALIASES = {"mặt hàng / dịch vụ": "tên hàng", "giá bán": "đơn giá", "cộng dòng": "thành tiền"}
UNITS = {"kg", "g", "mét", "m", "hộp", "ly", "cái", "bộ", "chai", "gói", "tập", "quyển", "chiếc", "suất"}
NUMBER = re.compile(r"^-?\d[\d., ]*(?:\s*(?:đ|₫|vnd|vnđ))?$", re.IGNORECASE)


@dataclass(frozen=True)
class Header:
    role: str
    parts: tuple[tuple[int, Block], ...]

    @property
    def first(self) -> Block:
        return self.parts[0][1]


@dataclass(frozen=True)
class TableLayout:
    rows: list[dict]
    headers: tuple[Header, ...]
    geometric: bool
    @property
    def located(self) -> bool:
        return bool(self.headers)


def _compose_headers(headers: list[Header], blocks: tuple[Block, ...]) -> list[Header]:
    if not all(h.first.quad is not None for h in headers):
        return headers
    fragments = [(i, b) for i, b in enumerate(blocks) if b.quad is not None
                 and any(label.startswith(norm(b.text) + ' ') for label in HEADERS)
                 and all(same_visual_row(b, h.first) for h in headers)]
    # Five semantic columns cannot justify an unbounded set of competing headers.
    if len(fragments) > len(HEADERS):
        raise BaselineError('TABLE_LAYOUT_UNSUPPORTED')
    result = list(headers)
    claimed = set()
    for i, first in fragments:
        matches = []
        for j, second in enumerate(blocks):
            role = HEADERS.get(norm(first.text + ' ' + second.text))
            if (not role or second.quad is None or second.y <= first.y
                    or same_visual_row(first, second)):
                continue
            overlap = min(max(p[0] for p in first.quad), max(p[0] for p in second.quad)) - max(first.x, second.x)
            width = min(max(p[0] for p in b.quad) - b.x for b in (first, second))
            gap = min(p[1] for p in second.quad) - max(p[1] for p in first.quad)
            if overlap >= width * .5 and gap <= median((first.height, second.height)):
                matches.append((j, second, role))
        if len(matches) > 1:
            raise BaselineError('TABLE_LAYOUT_UNSUPPORTED')
        if matches:
            j, second, role = matches[0]
            if {i, j} & claimed:
                raise BaselineError('TABLE_LAYOUT_UNSUPPORTED')
            claimed.update((i, j))
            result = [h for h in result if h.parts != ((i, first),)]
            result.append(Header(role, ((i, first), (j, second))))
    if any(len(h.parts) > 1 for h in result):
        top = min(p[1] for h in result for _, b in h.parts for p in b.quad)
        bottom = max(p[1] for h in result for _, b in h.parts for p in b.quad)
        used = {i for h in result for i, _ in h.parts}
        for i, block in enumerate(blocks):
            role = HEADERS.get(norm(block.text))
            if (role and i not in used and block.quad is not None
                    and min(p[1] for p in block.quad) >= top
                    and max(p[1] for p in block.quad) <= bottom):
                result.append(Header(role, ((i, block),)))
    return sorted(result, key=lambda h: min(i for i, _ in h.parts))


def _geometry_rows(headers: list[Header], cells: list[Block]) -> list[dict]:
    anchors = sorted((header.role, min(b.x for _, b in header.parts)) for header in headers)
    numeric = []
    role_cells = []
    for block in cells:
        distances = sorted((abs(block.x - x), role) for role, x in anchors)
        if len(distances) > 1 and abs(distances[0][0] - distances[1][0]) < 1e-12:
            raise BaselineError("TABLE_LAYOUT_UNSUPPORTED")
        role = distances[0][1]
        role_cells.append((role, block))
        if role != "description":
            numeric.append(block)
    if not cells:
        return []
    if not numeric:
        raise BaselineError("TABLE_LAYOUT_UNSUPPORTED")
    height = median(block.height for block in cells)
    groups: list[list[Block]] = []
    for block in sorted(numeric, key=lambda b: b.y):
        if not groups or abs(block.y - median(b.y for b in groups[-1])) > height * .75:
            groups.append([block])
        else:
            groups[-1].append(block)
    centers = [median(block.y for block in group) for group in groups]
    rows = [defaultdict(list) for _ in centers]
    for role, block in role_cells:
        choices = sorted((abs(block.y - y), i) for i, y in enumerate(centers))
        if (choices[0][0] > height * 3
                or len(choices) > 1 and abs(choices[0][0] - choices[1][0]) < 1e-12):
            raise BaselineError("TABLE_LAYOUT_UNSUPPORTED")
        rows[choices[0][1]][role].append(block)
    # Group spatially, then retain the declared reading order across and within rows.
    order = {block.block_id: index for index, block in enumerate(cells)}
    return sorted(rows, key=lambda row: min(order[block.block_id] for blocks in row.values() for block in blocks))


def _ordered_rows(headers: list[Header], cells: list[Block]) -> list[dict]:
    roles = [header.role for header in headers]
    if roles[0] != "description" or len(roles) < 2:
        raise BaselineError("TABLE_LAYOUT_UNSUPPORTED")
    def starts_values(block):
        return norm(block.text) in UNITS if roles[1] == "unit" else bool(NUMBER.fullmatch(block.text.strip()))
    rows, cursor = [], 0
    while cursor < len(cells):
        row = defaultdict(list)
        while cursor < len(cells) and not starts_values(cells[cursor]):
            row["description"].append(cells[cursor])
            cursor += 1
        if not row["description"]:
            raise BaselineError("TABLE_LAYOUT_UNSUPPORTED")
        for role in roles[1:]:
            if cursor >= len(cells):
                raise BaselineError("TABLE_LAYOUT_UNSUPPORTED")
            block = cells[cursor]
            valid = norm(block.text) in UNITS if role == "unit" else bool(NUMBER.fullmatch(block.text.strip()))
            if not valid:
                raise BaselineError("TABLE_LAYOUT_UNSUPPORTED")
            row[role].append(block)
            cursor += 1
        rows.append(row)
        if len(rows) > 30:
            raise BaselineError("PROFILE_EXCEEDED")
    return rows


def _invoice_fringe(headers, blocks, bottom, is_scalar, *, confirm=None):
    """Accept a detection edge only when an entire five-column row corroborates it."""
    if len(headers) != 5:
        return set()
    if confirm is None and any(len(h.parts) != 1 for h in headers):
        return set()
    anchors = [b for h in headers for _, b in h.parts]
    if any(not horizontally_separate(a, b) for i, h in enumerate(headers)
           for other in headers[i+1:] for _, a in h.parts for _, b in other.parts):
        return set()
    height = min(b.height for b in anchors)
    near = [b for b in blocks if b.quad is not None and b.y > bottom
            and min(p[1] for p in b.quad) < bottom + height]
    if confirm is not None:
        # A tall second row may start within one header height. Only use
        # the first visual band, without discarding competitors in that band.
        touching = [b for b in near if min(y for _, y in b.quad) < bottom]
        if not touching:
            return set()
        first = min(touching, key=lambda b: b.y)
        near = [b for b in blocks if b.quad is not None and b.y > bottom
                and same_visual_row(first, b)]
        if any(b not in near for b in touching):
            return set()
    if len(near) != 5 or any(is_scalar(b.text) or norm(b.text) in HEADERS for b in near):
        return set()
    if any(not same_visual_row(a, b) or not horizontally_separate(a, b)
           for i, a in enumerate(near) for b in near[i+1:]):
        return set()
    observed = {}
    for header, cell in zip(sorted(headers, key=lambda h: h.first.x), sorted(near, key=lambda b: b.x)):
        if any(horizontally_separate(part, cell) for _, part in header.parts):
            return set()
        # A taller heading in another column should not determine this
        # cell's overlap. Retain the legacy boundary without model evidence.
        lowest = max((b for _, b in header.parts), key=lambda b: max(y for _, y in b.quad))
        edge = max(y for _, y in lowest.quad) if confirm is not None else bottom
        limit = lowest.height if confirm is not None else height
        if edge - min(y for _, y in cell.quad) > .15 * min(limit, cell.height):
            return set()
        if header.role in ("quantity", "unit_price", "line_total") and not NUMBER.fullmatch(cell.text.strip()):
            return set()
        observed[header.role] = cell.text
    if confirm is not None and not confirm(observed):
        return set()
    return {b.block_id for b in near}


def table_layout(page: Page, is_scalar: Callable[[str], bool], *, invoice=False,
                 confirm_fringe: Callable[[dict[str, str]], bool] | None = None) -> TableLayout:
    blocks = page.blocks
    candidates = [(i, block) for i, block in enumerate(blocks) if norm(block.text) in HEADERS]
    bands: list[list[tuple[int, Block]]] = []
    if all(block.quad is not None for _, block in candidates):
        # OCR reading order may interleave a sidebar within the physical header row.
        for item in sorted(candidates, key=lambda item: item[1].y):
            if bands and all(same_visual_row(item[1], other) for _, other in bands[-1]):
                bands[-1].append(item)
            else:
                bands.append([item])
    else:
        for item in candidates:
            if bands and item[0] == bands[-1][-1][0] + 1:
                bands[-1].append(item)
            else:
                bands.append([item])
    runs = []
    for band in bands:
        ordered = sorted(band, key=lambda item: item[0])
        headers = [Header(HEADERS[norm(block.text)], ((i, block),)) for i, block in ordered]
        roles = [header.role for header in headers]
        if "description" in roles and "line_total" in roles:
            headers = _compose_headers(headers, blocks)
            runs.append((max(i for h in headers for i, _ in h.parts) + 1, headers))
    if len(runs) > 1:
        raise BaselineError("TABLE_LAYOUT_UNSUPPORTED")
    for end, headers in runs:
        roles = [header.role for header in headers]
        if len(set(roles)) != len(roles):
            raise BaselineError("TABLE_LAYOUT_UNSUPPORTED")
        header_blocks = [b for h in headers for _, b in h.parts]
        header_left = min(b.x for b in header_blocks) if all(b.quad is not None for b in header_blocks) else None
        header_right = max(p[0] for b in header_blocks for p in b.quad) if header_left is not None else None
        right_panel = [b for b in blocks if header_right is not None and b.quad is not None
                       and b.x > header_right and b.text.partition(':')[2].strip() and is_scalar(b.text)]
        anchored = any(same_visual_row(b, h) for b in right_panel for h in header_blocks)
        body = list(blocks[end:])
        if all(b.quad is not None for b in header_blocks):
            # Physical header bounds outrank OCR reading order for every layout.
            bottom = max(p[1] for b in header_blocks for p in b.quad)
            fringe = _invoice_fringe(headers, blocks, bottom, is_scalar) if invoice else set()
            if not fringe and confirm_fringe is not None:
                # Only exclude known label:value blocks in a header-anchored sidebar.
                candidates = blocks
                if anchored and any(len(h.parts) > 1 for h in headers):
                    panel_ids = {b.block_id for b in right_panel}
                    candidates = [b for b in blocks if b.block_id not in panel_ids]
                fringe = _invoice_fringe(headers, candidates, bottom, is_scalar, confirm=confirm_fringe)
            body = [b for i, b in enumerate(blocks) if
                    (b.quad is not None and min(p[1] for p in b.quad) >= bottom)
                    or b.block_id in fringe
                    or (b.quad is None and i >= end)]
        first_cell = min((b for b in body if header_left is not None and b.quad is not None
                          and header_left <= b.x <= header_right and not is_scalar(b.text)),
                         key=lambda b: b.y, default=None)
        # Bound the new right panel to the header/first body band; later scalars
        # remain footer boundaries even when their text lies beyond the columns.
        panel_bottom = (max(p[1] for b in body if b.quad is not None and same_visual_row(b, first_cell)
                            and header_left <= b.x <= header_right for p in b.quad)
                        + median(b.height for b in header_blocks)) if first_cell is not None else None
        # Only a complete label:value block wholly outside the columns is a sidebar.
        sidebars = {b.block_id for b in body
                    if header_left is not None and b.quad is not None
                    and (max(p[0] for p in b.quad) < header_left
                         or (anchored and panel_bottom is not None and b.x > header_right
                             and min(p[1] for p in b.quad) < panel_bottom))
                    and b.text.partition(':')[2].strip() and is_scalar(b.text)}
        # The caller distinguishes scalar labels from label-like descriptions.
        # Extra numeric cells cannot turn a summary/footer into a product row.
        stop = next((i for i, b in enumerate(body)
                     if b.block_id not in sidebars and is_scalar(b.text)), len(body))
        cells = [b for b in body[:stop] if b.block_id not in sidebars]
        if stop < len(body):
            footer = body[stop]
            # A scalar footer's same-line amount may precede its label in OCR
            # order. Exclude only that semantic row, preserving numeric-only
            # table continuations elsewhere and declining unsupported geometry.
            cells = [block for block in cells if not (
                NUMBER.fullmatch(block.text.strip()) and same_visual_row(block, footer)
                and horizontally_separate(block, footer))]
        geometric = all(b.quad is not None for b in header_blocks + cells)
        rows = _geometry_rows(headers, cells) if geometric else _ordered_rows(headers, cells)
        if len(rows) > 30:
            raise BaselineError("PROFILE_EXCEEDED")
        return TableLayout(rows, tuple(headers), geometric)
    return TableLayout([], (), False)


def table_rows(page: Page, is_scalar: Callable[[str], bool]) -> tuple[list[dict], bool]:
    layout = table_layout(page, is_scalar)
    return layout.rows, layout.located
