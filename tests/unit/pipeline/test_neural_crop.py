"""Pixel preprocessing invariants; no model, annotations or OCR text involved."""
import pytest
from PIL import Image, ImageDraw

from vietdoc.pipeline.ocr.neural_crop import prepare_neural_crop


def test_detected_white_margin_is_removed_without_changing_observed_ink():
    with Image.new('RGB', (30, 24), 'white') as image:
        ImageDraw.Draw(image).rectangle((8, 7, 17, 15), fill='black')
        original = image.tobytes()
        with prepare_neural_crop(image) as result:
            assert result.mode == 'RGB' and result.size == (14, 13)
            assert sum(pixel == (0, 0, 0) for pixel in result.getdata()) == 90
            assert result.getpixel((0, 0)) == (255, 255, 255)
        assert image.tobytes() == original


def test_faint_text_and_disconnected_diacritic_remain_in_the_crop():
    with Image.new('RGB', (30, 24), 'white') as image:
        draw = ImageDraw.Draw(image)
        draw.rectangle((8, 10, 17, 15), fill='black')
        draw.point((19, 5), fill=(240, 240, 240))
        with prepare_neural_crop(image) as result:
            assert result.size == (16, 15)
            assert result.getpixel((13, 2)) == (240, 240, 240)


def test_blank_crop_is_preserved_and_caller_owns_the_result():
    image = Image.new('RGB', (9, 7), 'white')
    result = prepare_neural_crop(image)
    image.close()
    try:
        assert result.size == (13, 11) and result.getextrema() == ((255, 255),) * 3
    finally:
        result.close()


@pytest.mark.parametrize('mode,size', [('L', (9, 7)), ('RGB', (0, 4))])
def test_unvalidated_color_or_empty_geometry_is_rejected(mode, size):
    with Image.new(mode, size) as image:
        with pytest.raises(ValueError):
            prepare_neural_crop(image)


def test_preserved_contrast_crop_does_not_trim_a_faint_detached_mark():
    with Image.new('RGB', (100, 100), (245, 245, 245)) as image:
        draw = ImageDraw.Draw(image)
        draw.rectangle((20, 30, 39, 49), fill='black')
        draw.rectangle((20, 10, 22, 12), fill=(244, 244, 244))
        original = image.tobytes()
        with prepare_neural_crop(image) as source, prepare_neural_crop(
                image, contrast=True, preserve_marks=True) as result:
            assert result.size == source.size
            assert 245 < result.getpixel((22, 12))[0] < 255
        assert image.tobytes() == original


def test_preservation_is_explicit_and_keeps_legacy_contrast_crop():
    with Image.new('RGB', (100, 100), (245, 245, 245)) as image:
        ImageDraw.Draw(image).rectangle((20, 30, 39, 49), fill='black')
        with prepare_neural_crop(image, contrast=True) as legacy:
            assert legacy.size == (24, 24)
        with prepare_neural_crop(image, contrast=True, preserve_marks=True) as preserved:
            assert preserved.size == (104, 104)


@pytest.mark.parametrize('position', [(0, 0), (97, 0), (0, 97), (97, 97)])
def test_preserved_contrast_keeps_faint_marks_at_source_edges(position):
    with Image.new('RGB', (100, 100), (245, 245, 245)) as image:
        draw = ImageDraw.Draw(image)
        draw.rectangle((40, 40, 59, 59), fill='black')
        x, y = position
        draw.rectangle((x, y, x + 2, y + 2), fill=(244, 244, 244))
        with prepare_neural_crop(image, contrast=True, preserve_marks=True) as result:
            assert result.size == (104, 104)
            assert 245 < result.getpixel((x + 2, y + 2))[0] < 255


def test_preserved_contrast_does_not_create_ink_on_blank_white_source():
    with Image.new('RGB', (20, 10), 'white') as image:
        with prepare_neural_crop(image, contrast=True, preserve_marks=True) as result:
            assert result.size == (24, 14)
            assert result.getextrema() == ((255, 255),) * 3
