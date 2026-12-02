"""Pixel-only line-crop preparation for the experimental neural recognizer."""
from PIL import Image, ImageOps


def prepare_neural_crop(image: Image.Image) -> Image.Image:
    """Return an owned RGB crop; preserve observed ink and a two-pixel margin.

    Input is already bounded by the OCR stage. This changes recognizer input only,
    never the canonical document or exported geometry. It uses no labels or text.
    """
    if image.mode != 'RGB' or min(image.size) <= 0:
        raise ValueError('A nonempty validated RGB recognition crop is required')
    with image.convert('L') as gray:
        with gray.point([255 if value < 250 else 0 for value in range(256)]) as mask:
            bounds = mask.getbbox()
    # Pure-white inputs stay blank instead of manufacturing a glyph or empty crop.
    with image.crop(bounds or (0, 0, image.width, image.height)) as content:
        return ImageOps.expand(content, border=2, fill='white')
