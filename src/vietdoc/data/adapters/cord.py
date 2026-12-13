"""Original CORD word annotations for offline OCR, not inferred business gold."""
from dataclasses import dataclass

from vietdoc.pipeline.geometry import pixel_quad


@dataclass(frozen=True)
class CordWord:
    id: str
    image_id: int
    split: str
    width: int
    height: int
    category: str
    text: str
    quad: tuple[tuple[float, float], ...]


def load_cord_words(data: dict) -> tuple[CordWord, ...]:
    """Read only explicit source words; preserve case, spaces and corner order.

    Decoded dimensions, crop alignment, permission and split/duplicate checks
    belong to the asset consumer. A parsed field is not a word transcription.
    """
    meta = data['meta']
    image_id, split = meta['image_id'], meta['split']
    width, height = meta['image_size']['width'], meta['image_size']['height']
    if type(image_id) is not int or image_id < 0 or split not in ('train', 'dev', 'val', 'valid', 'validation', 'test'):
        raise ValueError('Invalid CORD source identity')
    if any(type(n) is not int or n <= 0 for n in (width, height)):
        raise ValueError('Invalid CORD image dimensions')
    result = []
    for line_index, line in enumerate(data['valid_line']):
        category = line['category']
        if not isinstance(category, str) or not category.strip():
            raise ValueError('Missing CORD category')
        for word_index, word in enumerate(line['words']):
            text, quad = word['text'], word['quad']
            if (not isinstance(text, str) or not text.strip()
                    or any(ord(c) < 32 or ord(c) == 127 for c in text)):
                raise ValueError('Invalid CORD word transcription')
            points = pixel_quad(tuple((quad[f'x{i}'], quad[f'y{i}']) for i in range(1, 5)),
                                width, height)
            result.append(CordWord(f'cord-{split}-{image_id}-{line_index}-{word_index}',
                                   image_id, split, width, height, category, text, points))
    return tuple(result)
