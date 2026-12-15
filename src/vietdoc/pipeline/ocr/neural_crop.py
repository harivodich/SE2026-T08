"""Pixel-only line-crop preparation for the experimental neural recognizer."""
from PIL import Image, ImageChops, ImageOps
from math import atan2, floor, ceil, hypot, isfinite, pi, radians
from statistics import median


def _edges(polygon):
    return [(float(b[0]-a[0]), float(b[1]-a[1]))
            for a, b in zip(polygon, [*polygon[1:], polygon[0]])]


def document_text_angle(polygons):
    """Near-square glyph boxes do not establish a page's text direction."""
    angles = []
    for polygon in polygons:
        edges = _edges(polygon)
        lengths = [hypot(x,y) for x,y in edges]
        if min(lengths) <= 0 or max(lengths) < 3*min(lengths):
            continue
        dx,dy = max(edges, key=lambda edge: abs(edge[0]))
        if dx < 0:
            dx,dy = -dx,-dy
        angles.append(atan2(dy,dx))
    if len(angles) < 3:
        return None
    angle = median(angles)
    if abs(angle) > radians(15) or sum(abs(a-angle) <= radians(3) for a in angles) < .75*len(angles):
        return None
    return angle


def upright_row_cells(polygons):
    """Find portrait-shaped cells supported by two separate horizontal peers."""
    if document_text_angle(polygons) is None:
        return set()
    boxes = []
    for polygon in polygons:
        x, y = zip(*polygon)
        boxes.append((min(x), min(y), max(x), max(y)))
    lines = [(l, t, r, b) for l, t, r, b in boxes if r - l >= 3 * (b - t) > 0]
    cells = set()
    for index, (left, top, right, bottom) in enumerate(boxes):
        height = bottom - top
        if not 0 < right - left < height:
            continue
        peers = []
        for l, t, r, b in lines:
            if (r > left and l < right) or not .5 * height <= b - t <= 2 * height:
                continue
            if min(b, bottom) - max(t, top) < .5 * min(height, b - t):
                continue
            if any(r <= start or end <= l for start, end in peers):
                cells.add(index)
                break
            peers.append((l, r))
    return cells


def ambiguous_text_axis(polygon, angle):
    if angle is None:
        return False
    edges = _edges(polygon)
    lengths = [hypot(x,y) for x,y in edges]
    if min(lengths) <= 0 or max(lengths) > 1.5*min(lengths):
        return False
    dx,dy = max(edges, key=lambda edge: abs(edge[0]))
    difference = abs((atan2(dy,dx)-angle+pi/2) % pi-pi/2)
    return difference > radians(15)


def recognition_envelope(polygon, peers, width, height, *, max_pixels):
    """A bounded original-pixel countercheck; no adjacent region center may enter."""
    if not all(isfinite(float(v)) for point in polygon for v in point):
        raise ValueError('Nonfinite crop geometry')
    left,top = floor(min(p[0] for p in polygon)), floor(min(p[1] for p in polygon))
    right,bottom = ceil(max(p[0] for p in polygon)), ceil(max(p[1] for p in polygon))
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        return None
    if (right-left)*(bottom-top) > max_pixels:
        raise ValueError('Recognition envelope exceeds pixel budget')
    # shortcut: centers cannot exclude partial neighboring strokes; retain corroboration and review.
    for peer in peers:
        x,y = (sum(p[axis] for p in peer)/len(peer) for axis in (0,1))
        if left <= x < right and top <= y < bottom:
            return None
    return left,top,right,bottom


def prepare_neural_crop(image: Image.Image, *, contrast: bool = False,
                        preserve_marks: bool = False) -> Image.Image:
    """Return an owned RGB crop; preserve observed ink and a two-pixel margin.

    Input is already bounded by the OCR stage. This changes recognizer input only,
    never the canonical document or exported geometry. It uses no labels or text.
    """
    if image.mode != 'RGB' or min(image.size) <= 0:
        raise ValueError('A nonempty validated RGB recognition crop is required')
    if contrast and not preserve_marks:
        with image.convert('L') as gray, ImageOps.autocontrast(gray, cutoff=1) as adjusted:
            with adjusted.convert('RGB') as rgb:
                return prepare_neural_crop(rgb)
    if preserve_marks:
        # A luminance cutoff can discard a detached mark before contrast sees it.
        with Image.new('RGB', image.size, 'white') as white, ImageChops.difference(image, white) as difference:
            bounds = difference.getbbox()
    else:
        with image.convert('L') as gray:
            with gray.point([255 if value < 250 else 0 for value in range(256)]) as mask:
                bounds = mask.getbbox()
    if contrast:
        with image.convert('L') as gray, gray.crop(bounds or (0, 0, image.width, image.height)) as content:
            with ImageOps.autocontrast(content, cutoff=1) as adjusted, adjusted.convert('RGB') as rgb:
                return ImageOps.expand(rgb, border=2, fill='white')
    # Pure-white inputs stay blank instead of manufacturing a glyph or empty crop.
    with image.crop(bounds or (0, 0, image.width, image.height)) as content:
        return ImageOps.expand(content, border=2, fill='white')
