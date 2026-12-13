"""Read the author's UIT-MLReceipts COCO export for offline OCR experiments.

This export uses literal ``a`` as an untranscribed-region placeholder. Geometry
is axis-aligned, without orientation labels; callers must verify decoded image
dimensions and orientation before constructing recognition crops. No business
labels, splits, license grant or inference-derived targets are produced here.
"""
from dataclasses import dataclass
import math
from pathlib import PurePosixPath


CATEGORIES = {15: 'seller', 16: 'address', 17: 'timestamp', 18: 'total_cost'}


@dataclass(frozen=True)
class ReceiptLine:
    id: int
    image_id: int
    filename: str
    width: int
    height: int
    category: str
    text: str
    bbox: tuple[float, float, float, float]


@dataclass(frozen=True)
class ReceiptLines:
    lines: tuple[ReceiptLine, ...]
    placeholder_ids: tuple[int, ...]


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def load_receipt_lines(data: dict) -> ReceiptLines:
    """Validate source identities/xywh and explicitly exclude missing transcripts."""
    images = {}
    for image in data['images']:
        identifier, name = image['id'], image['file_name']
        _require(type(identifier) is int and identifier not in images,
                 'Invalid or duplicate image id')
        _require(isinstance(name, str) and bool(name) and name not in ('.', '..')
                 and PurePosixPath(name).name == name and '\\' not in name
                 and ':' not in name and not any(ord(c) < 32 or ord(c) == 127 for c in name),
                 'Unsafe image filename')
        _require(all(type(image[k]) is int and image[k] > 0 for k in ('width', 'height')),
                 'Invalid image dimensions')
        images[identifier] = image
    lines, placeholders, seen = [], [], set()
    for annotation in data['annotations']:
        identifier = annotation['id']
        _require(type(identifier) is int and identifier not in seen,
                 'Invalid or duplicate annotation id')
        seen.add(identifier)
        image_id, category = annotation['image_id'], annotation['category_id']
        _require(type(image_id) is int and image_id in images, 'Unknown image id')
        _require(type(category) is int and category in CATEGORIES, 'Unknown text category')
        image, box = images[image_id], annotation['bbox']
        _require(isinstance(box, (list, tuple)) and len(box) == 4
                 and all(type(v) in (int, float) and math.isfinite(v) for v in box),
                 'Invalid bounding box')
        x, y, width, height = box
        _require(x >= 0 and y >= 0 and width > 0 and height > 0
                 and x + width <= image['width'] and y + height <= image['height'],
                 'Bounding box outside image')
        _require(not annotation.get('segmentation'), 'Unsupported segmentation; inspect geometry')
        text = annotation['text']
        _require(isinstance(text, str) and bool(text.strip())
                 and not any(ord(c) < 32 or ord(c) == 127 for c in text),
                 'Empty or control-containing transcript')
        if text.strip() == 'a':
            placeholders.append(identifier)
            continue
        lines.append(ReceiptLine(identifier, image_id, image['file_name'], image['width'],
                                 image['height'], CATEGORIES[category], text, tuple(box)))
    return ReceiptLines(tuple(lines), tuple(placeholders))


def source_line_box(image) -> tuple[int, int, int, int] | None:
    """Suggest an offline training subcrop using pixels alone; never read labels.

    Keep the full ROI width and faint nearby marks, or abstain. The caller must
    inspect the suggestion against its immutable source ROI/transcription and
    retain the original geometry plus this local pixel box. This is not a
    production OCR transform or proof that the source label is correct.
    """
    _require(image.mode == 'RGB' and min(image.size) > 0
             and image.width * image.height <= 4_000_000, 'Bounded RGB source ROI required')
    width, height = image.size
    with image.convert('L') as gray:
        low, high = gray.getextrema()
        if low == high:
            return None
        pixels = gray.tobytes()
    row_limit = max(2, math.ceil(width * .005))

    def projection(fraction):
        threshold = low + fraction * (high - low)
        return [sum(value <= threshold for value in pixels[y * width:(y + 1) * width])
                for y in range(height)]

    def bands(rows):
        active = [y for y, count in enumerate(rows) if count >= row_limit]
        result = []
        for y in active:
            if not result or y - result[-1][1] > 1:
                result.append([y, y + 1])
            else:
                result[-1][1] = y + 1
        return [(start, end, sum(rows[start:end])) for start, end in result]

    def dominant(values):
        values = sorted(values, key=lambda value: value[2], reverse=True)
        if not values or (len(values) > 1 and values[0][2] < 2.5 * values[1][2]):
            return None
        start, end, _ = values[0]
        if end - start < 2 or abs((start + end) / 2 - height / 2) > height / 4:
            return None
        return values[0]

    body = dominant(bands(projection(.45)))
    sensitive_rows = projection(.80)
    sensitive_bands = bands(sensitive_rows)
    guarded = dominant(sensitive_bands)
    if body is None or guarded is None:
        return None
    start, end, mass = guarded
    body_height = body[1] - body[0]
    if not (start <= body[0] and body[1] <= end) or end - start > 2 * body_height + 4:
        return None
    reach = max(2, math.ceil(.75 * body_height))
    for other_start, other_end, other_mass in sensitive_bands:
        if (other_start, other_end) == (guarded[0], guarded[1]):
            continue
        gap = max(body[0] - other_end, other_start - body[1], 0)
        if gap <= reach:
            if other_mass >= .3 * mass or other_end - other_start > max(3, math.ceil(.5 * body_height)):
                return None
            start, end = min(start, other_start), max(end, other_end)
    top, bottom = start - 2, end + 2
    if top < 0 or bottom > height:
        return None
    if sensitive_rows[top] >= row_limit or sensitive_rows[bottom - 1] >= row_limit:
        return None
    return 0, top, width, bottom
