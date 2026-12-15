"""Conservative CPU projection for a single regular grid."""
from dataclasses import dataclass
from decimal import Decimal
from itertools import combinations
from statistics import median

from vietdoc.pipeline.extraction.baseline import _normalize
from vietdoc.pipeline.extraction.ocr_input import horizontally_separate, norm, same_visual_row
from vietdoc.pipeline.extraction.table import HEADERS, HEADER_ALIASES, NUMBER, UNITS

PROJECTION = "cpu-aligned-ocr-rows.v1"
ALTERNATE = "cpu-aligned-ocr-rows-tail.v1"
MIN_ROWS = 10
_LABELS = {**HEADERS, **{alias: HEADERS[name] for alias, name in HEADER_ALIASES.items()}}


def _header(block):
    return _LABELS.get(norm(block.text))


def _compact_roles(heading, columns):
    """Require all five labels, including a possible pair in one OCR block."""
    if any(not same_visual_row(a, b) for a, b in combinations(heading, 2)):
        return
    roles = []
    compact = len(heading) == 4
    for i, block in enumerate(heading):
        text = norm(block.text)
        right = max(x for x, _ in block.quad)
        if i:
            previous = heading[i - 1]
            edge = max(x for x, _ in previous.quad)
            if edge - block.x > .15 * min(edge - previous.x, right - block.x):
                return
            compact |= edge > block.x
        labels = (_LABELS.get(text),)
        if labels[0] is None and len(heading) == 4:
            matches = [(role, _LABELS[text[len(label)+1:]]) for label, role in _LABELS.items()
                       if text.startswith(label + " ") and text[len(label)+1:] in _LABELS]
            if len(matches) != 1:
                return
            labels = matches[0]
        if None in labels or len(roles) + len(labels) > len(columns):
            return
        for label in labels:
            column = columns[len(roles)]
            if any(b.x >= right or max(x for x, _ in b.quad) <= block.x for b in column):
                return
            first = column[0]
            overlap = max(y for _, y in block.quad) - min(y for _, y in first.quad)
            if overlap > .15 * min(block.height, first.height):
                return
            roles.append(label)
    if compact and len(set(roles)) == 5:
        return roles


def _visible_rows(source, scalar):
    """Keep scalar sidebars outside the grid. Never zip independent columns."""
    if len(source.blocks) > 256 or any(b.quad is None for b in source.blocks):
        return
    bands = []
    for block in sorted(source.blocks, key=lambda b: b.y):
        if scalar(block.text):
            continue
        if not bands or not same_visual_row(bands[-1][0], block):
            bands.append([])
        bands[-1].append(block)
    grid = [sorted(band, key=lambda b: b.x) for band in bands if len(band) >= 4]
    if not MIN_ROWS <= len(grid) <= 31 or len(grid[0]) not in (4, 5):
        return
    heading = []
    if len(grid) > MIN_ROWS and len(grid[1]) == 5 and any(_header(b) for b in grid[0]):
        heading = grid.pop(0)
    if any(len(row) != len(grid[0]) or any(
            not same_visual_row(a, b) or not horizontally_separate(a, b)
            for a, b in combinations(row, 2)) for row in grid):
        return
    columns = list(zip(*grid))
    # Every column must have a common horizontal interval across the page.
    if any(max(b.x for b in col) >= min(max(x for x, _ in b.quad) for b in col)
           for col in columns):
        return
    def center(cell):
        return sum(x for x, _ in cell.quad) / 4

    if any(max(center(b) for b in left) >= min(center(b) for b in right)
           for left, right in zip(columns, columns[1:])):
        return
    ids = {b.block_id for row in grid for b in row} | {b.block_id for b in heading}
    left = min(b.x for b in columns[0])
    right = max(x for b in columns[-1] for x, _ in b.quad)
    top, bottom = min(b.y for b in grid[0]), max(b.y for b in grid[-1])
    if heading:
        top = min(b.y for b in heading)
    for b in source.blocks:
        if b.block_id in ids:
            continue
        if _header(b) or (min(y for _, y in b.quad) <= bottom and max(y for _, y in b.quad) >= top
                          and b.x < right and max(x for x, _ in b.quad) > left):
            return
    gaps = [b[0].y - a[0].y for a, b in zip(grid, grid[1:])]
    if min(gaps) <= 0 or max(gaps) > 1.8 * median(gaps):
        return
    declared = _compact_roles(heading, columns) if heading else None
    if heading and not declared:
        return
    return grid, declared


@dataclass(frozen=True)
class DenseGrid:
    rows: list
    recovered: dict
    anchors: tuple
    conflicts: frozenset
    require_first: bool = False

    @property
    def omit(self):
        return {cells[0].block_id for i, row in enumerate(self.rows) if i not in self.conflicts and i not in self.anchors
                for cells in row.values()}

    def confirmation(self, items, equal):
        """Return column consensus and the stricter first-row check separately."""
        if not self.anchors:
            return True, True
        # Only independent, unambiguous model observations can confirm roles.
        votes = set()
        first_votes = 0
        for item in items:
            matches = [i for i in self.anchors if all(
                item.get(k) is not None and equal(k, item[k], cells[0].text)
                for k, cells in self.rows[i].items())]
            if len(matches) == 1:
                votes.add(matches[0])
                if matches[0] == 0:
                    first_votes += 1
        return len(votes) >= 2, not self.require_first or first_votes == 1

    def confirmed(self, items, equal):
        return all(self.confirmation(items, equal))


def dense_grid(source, matcher, scalar, *, alternate=False):
    """Bind every value to one full OCR block before excluding any row."""
    visible = _visible_rows(source, scalar)
    if not visible:
        return
    grid, declared = visible
    roles = [_header(b) for b in grid[0]]
    inferred = not any(roles)
    anchors = []
    unresolved = set()
    if inferred:
        if len(roles) != 5:
            return
        # With no headers, require one unit, one quantity and two explicit
        # currency columns. Arithmetic rejects contradictions, never fills cells.
        def column(text):
            if norm(text) in UNITS:
                return "unit"
            if NUMBER.fullmatch(text.strip()):
                return "money" if norm(text).endswith(("đ", "₫", "vnd")) else "quantity"
            return "description"

        roles = [column(b.text) for b in grid[0]]
        if sorted(roles) != ["description", "money", "money", "quantity", "unit"]:
            return
        if any([column(b.text) for b in row] != roles for row in grid):
            return
        a, b = (i for i, role in enumerate(roles) if role == "money")
        qty = roles.index("quantity")
        order = None
        for i, row in enumerate(grid):
            numbers = [_normalize(key, row[j].text)[0] for key, j in (
                ("quantity", qty), ("unit_price", a), ("line_total", b))]
            if None in numbers:
                return
            n, x, y = map(Decimal, numbers)
            if min(n, x, y) <= 0:
                return
            if n*x != y and n*y != x:
                unresolved.add(i)
                continue
            if x != y:
                current = (a, b) if n*x == y else (b, a)
                if order and current != order:
                    return
                order = current
                anchors.append(i)
        if len(anchors) < 2 or len(grid) - len(unresolved) < MIN_ROWS:
            return
        if alternate and len(anchors) <= 5:
            return
        anchors = anchors[-5:] if alternate else anchors[:5]
        roles[order[0]], roles[order[1]] = "unit_price", "line_total"
        if declared:
            if roles != declared or 0 in unresolved:
                return
            # Keep row zero in both prompts. Equal money amounts can confirm
            # this row but cannot establish price vs total on their own.
            anchors = [0, *(i for i in anchors if i != 0)]
    else:
        if (alternate or len(roles) != 4 or None in roles or len(set(roles)) != 4
                or not {"description", "unit", "unit_price"} <= set(roles)):
            return
        grid = grid[1:]
    if not MIN_ROWS <= len(grid) <= 30:
        return
    rows, recovered = [], {}
    for i, band in enumerate(grid):
        rows.append({key: [cell] for key, cell in zip(roles, band)})
        values, matches = {}, {}
        for role, block in zip(roles, band):
            if i in unresolved and role == "quantity":
                # Preserve printed currency observations, never derive the
                # unlabelled number by dividing the two amounts.
                continue
            if (_header(block) or (role == "unit" and norm(block.text) not in UNITS)
                    or (role == "description" and NUMBER.fullmatch(block.text.strip()))):
                return
            value, state, _ = _normalize(role, block.text)
            if state != "present" or value is None:
                return
            match = matcher(f"/items/{i}/{role}", block.text, (block.block_id,))
            regions = match["source_regions"]
            if len(regions) != 1 or regions[0]["ocr_block_ids"] != [block.block_id]:
                return
            values[role], matches[role] = value, match
        recovered[i] = values, matches
    if anchors:
        # Identical reference rows cannot cast independent votes.
        signatures = [tuple(recovered[i][0][role] for role in roles) for i in anchors]
        if sum(signatures.count(s) == 1 for s in signatures) < 2:
            return
    return DenseGrid(rows, recovered, tuple(anchors), frozenset(unresolved), require_first=bool(declared))
