"""Receipt-only layout view; evidence always binds the untouched OCR page."""
from dataclasses import replace
from math import atan2, cos, degrees, hypot, radians, sin
from statistics import median
import unicodedata

from vietdoc.pipeline.extraction.ocr_input import norm, same_visual_row
from vietdoc.pipeline.extraction.table import Header, TableLayout
from vietdoc.pipeline.extraction.baseline import _normalize


def layout_view(source):
    angles = []
    for block in source.blocks:
        if block.quad is None:
            continue
        edges = [( (b[0]-a[0])*source.width, (b[1]-a[1])*source.height)
                 for a, b in zip(block.quad, block.quad[1:]+block.quad[:1])]
        dx, dy = max(edges, key=lambda e: abs(e[0]))
        lengths = sorted(hypot(x, y) for x, y in edges)
        if lengths[-1] < 3*lengths[0] or dx == 0:
            continue
        if dx < 0:
            dx, dy = -dx, -dy
        angles.append(atan2(dy, dx))
    if len(angles) < 3:
        return None
    angle = median(angles)
    if abs(degrees(angle)) > 15 or sum(abs(a-angle) <= radians(3) for a in angles) < .75*len(angles):
        return None
    if abs(degrees(angle)) < 1:
        return source

    def project(block):
        if block.quad is None:
            return block
        points = [((x*source.width*cos(angle)+y*source.height*sin(angle))/source.width,
                   (-x*source.width*sin(angle)+y*source.height*cos(angle))/source.height)
                  for x, y in block.quad]
        left, right = min(x for x, _ in points), max(x for x, _ in points)
        top, bottom = min(y for _, y in points), max(y for _, y in points)
        return replace(block, quad=((left, top), (right, top), (right, bottom), (left, bottom)))

    # Internal grouping only: BoundEvidence still holds canonical OcrPage/PreparedPage.
    return replace(source, blocks=tuple(project(b) for b in source.blocks),
                   unreadable_regions=tuple(project(b) for b in source.unreadable_regions))


def header_role(text):
    folded = ''.join(c for c in unicodedata.normalize('NFD', norm(text)) if not unicodedata.combining(c))
    return {'ten hang': 'description', 'sl': 'quantity', 'so luong': 'quantity',
            'gia': 'unit_price', 'đon gia': 'unit_price', 'don gia': 'unit_price',
            'thanh tien': 'line_total', 'ck': 'discount', 'chiet khau': 'discount',
            'đon vi': 'unit', 'don vi': 'unit', 'đvt': 'unit', 'don vi tinh': 'unit'}.get(folded)


def receipt_table(source, role):
    """Require one complete four-role band; a CK column is an explicit exclusion."""
    if any(b.quad is None for b in source.blocks):
        return None
    candidates = [(i, b, header_role(b.text)) for i, b in enumerate(source.blocks) if header_role(b.text)]
    bands = []
    for item in sorted(candidates, key=lambda item: item[1].y):
        if bands and all(same_visual_row(item[1], other[1]) for other in bands[-1]):
            bands[-1].append(item)
        else:
            bands.append([item])
    required = {'description', 'quantity', 'unit_price', 'line_total'}
    complete = [band for band in bands if required <= {r for _, _, r in band}]
    if len(complete) != 1:
        return None
    band = sorted(complete[0], key=lambda item: sum(p[0] for p in item[1].quad)/4)
    if (len(band) != len({r for _, _, r in band})
            or {r for _, _, r in band} not in (required, required | {'discount'})):
        return None
    centers = [sum(p[0] for p in b.quad)/4 for _, b, _ in band]
    if any(b-a < .02 for a, b in zip(centers, centers[1:])):
        return None
    boundaries = [min(p[0] for p in band[0][1].quad)-.04,
                  *[(a+b)/2 for a, b in zip(centers, centers[1:])],
                  max(p[0] for p in band[-1][1].quad)+.04]
    header_bottom = max(p[1] for _, b, _ in band for p in b.quad)
    footer = min((min(p[1] for p in b.quad) for b in source.blocks
                  if b.y > header_bottom and role(b.text)), default=1)
    cells = []
    for block in source.blocks:
        if block.y <= header_bottom or block.y >= footer:
            continue
        center = sum(p[0] for p in block.quad)/4
        owners = [r for j, (_, _, r) in enumerate(band) if boundaries[j] < center < boundaries[j+1]]
        if len(owners) == 1 and owners[0] != 'discount':
            cells.append((owners[0], block))
    descriptions = sorted((b for r, b in cells if r == 'description'), key=lambda b: b.y)
    if len(descriptions) > 30:
        return None
    rows = [{ 'description': [b]} for b in descriptions]
    for column, block in cells:
        if column == 'description':
            continue
        owners = [i for i, description in enumerate(descriptions) if same_visual_row(block, description)]
        if len(owners) == 1 and _normalize(column, block.text)[1] == 'present':
            rows[owners[0]].setdefault(column, []).append(block)
    return TableLayout(rows, tuple(Header(r, ((i, b),)) for i, b, r in band if r != 'discount'), True)
