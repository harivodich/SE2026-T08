"""Numeric corroboration uses fictional observations, never receipt arithmetic."""
from math import cos, sin, radians
from unittest.mock import Mock

import numpy as np
import pytest

from vietdoc.pipeline.ocr import neural_runtime as runtime
from vietdoc.pipeline.ocr import neural_crop as crops


def recognizer(first, second):
    r = object.__new__(runtime.RoutedLineRecognizer)
    r.lexical = Mock(); r.text = Mock()
    r.lexical.recognize.side_effect = first
    r.text.recognize.side_effect = second
    return r


def test_numeric_disagreement_selects_only_an_original_value_corroborated_by_pixel_recrop():
    r = recognizer(['37.000đ', '32.000d'], ['32.000', '32.000d'])
    primary, recrop = object(), object()
    assert r.recognize_corroborated(primary, recrop=recrop, deadline=100) == ('32.000', True, False)
    assert r.lexical.recognize.call_args_list[1].args == (recrop,)
    assert r.text.recognize.call_count == 2


@pytest.mark.parametrize('alt', [('37.000','32.000'), ('90.000','90.000'), ('???','32.000')])
def test_persistent_disagreement_or_new_third_value_abstains(alt):
    r = recognizer(['37.000', alt[0]], ['32.000', alt[1]])
    assert r.recognize_corroborated(None, recrop=object(), deadline=100) == ('', False, True)


def test_conflict_without_safe_recrop_abstains_without_retry():
    r = recognizer(['37.000'], ['32.000'])
    assert r.recognize_corroborated(None, recrop=None, deadline=100) == ('', False, True)
    assert r.lexical.recognize.call_count == r.text.recognize.call_count == 1


@pytest.mark.parametrize('first,second', [('1','H'), ('0','o'), ('20.000','20,000')])
def test_single_valid_number_or_equal_numeric_value_keeps_original_observation(first,second):
    r = recognizer([first], [second])
    assert r.recognize_corroborated(None, recrop=object(), deadline=100) == (first, False, False)
    assert r.lexical.recognize.call_count == 1


@pytest.mark.parametrize('text', ['17/06/2025 09:12:34', 'Số lượng', 'sl'])
def test_structured_timestamp_and_headers_keep_legacy_route(text):
    r = recognizer([text], [])
    assert r.recognize_corroborated(None, recrop=object(), deadline=100) == (text, False, False)
    r.text.recognize.assert_not_called()


def test_repeated_short_letters_are_never_substituted_with_digits():
    r = recognizer(['n'], ['r'])
    assert r.recognize_corroborated(None, recrop=object(), deadline=100) == ('r', False, False)


def test_extra_inference_timeout_is_not_hidden():
    r = recognizer(['37.000', TimeoutError('expired')], ['32.000'])
    with pytest.raises(TimeoutError): r.recognize_corroborated(None, recrop=object(), deadline=100)


def rectangle(x,y,w,h,angle=0):
    theta = radians(angle)
    return np.array([(x+dx*cos(theta)-dy*sin(theta), y+dx*sin(theta)+dy*cos(theta))
                     for dx,dy in ((0,0),(w,0),(w,h),(0,h))])


def test_document_direction_rejects_sparse_and_mixed_orientations():
    lines = [rectangle(0,i*20,100,10,4) for i in range(4)]
    assert crops.document_text_angle(lines) == pytest.approx(radians(4))
    assert crops.document_text_angle(lines[:2]) is None
    assert crops.document_text_angle([*lines[:2],*[rectangle(0,0,100,10,-9) for _ in range(2)]]) is None
    assert crops.document_text_angle([rectangle(0,0,100,10,30)]*4) is None


def test_square_quad_orientation_never_rotates_a_normal_upright_glyph():
    assert crops.ambiguous_text_axis(rectangle(20,20,12,13,45), 0)
    assert not crops.ambiguous_text_axis(rectangle(20,20,12,13,0), 0)
    assert not crops.ambiguous_text_axis(rectangle(20,20,50,15,45), 0)
    assert not crops.ambiguous_text_axis(rectangle(20,20,12,13,45), None)


@pytest.mark.parametrize("angle", [0, 3, -4])
def test_isolated_vertical_glyph_in_horizontal_row_keeps_page_orientation(angle):
    peers = [rectangle(x, 40, 96, 20, angle) for x in (50, 170, 300)]
    glyph = rectangle(10, 40, 14, 22, angle)
    assert crops.upright_row_cells([glyph, *peers]) == {0}


def test_no_rotation_for_vertical_words_sparse_or_disagreeing_rows():
    glyph = rectangle(10, 40, 14, 22)
    peers = [rectangle(x, 40, 96, 20) for x in (50, 170, 300)]
    assert not crops.upright_row_cells([glyph, *peers[:2]])
    assert not crops.upright_row_cells([rectangle(10, 40, 10, 60), *peers])
    assert not crops.upright_row_cells([rectangle(10, 90, 14, 22), *peers])
    assert not crops.upright_row_cells([glyph, *peers[:2], rectangle(300, 40, 96, 20, 30)])


def test_envelope_is_minimal_original_pixel_bounds_and_refuses_other_centers():
    polygon = rectangle(30,20,12,13,45)
    box = crops.recognition_envelope(polygon, [], 100, 100, max_pixels=10000)
    assert box == (20,20,39,38)
    assert crops.recognition_envelope(polygon, [rectangle(25,25,4,4)], 100,100,max_pixels=10000) is None
    assert crops.recognition_envelope(rectangle(-1,0,5,5), [],100,100,max_pixels=10000) is None
    with pytest.raises(ValueError): crops.recognition_envelope(polygon, [],100,100,max_pixels=20)


@pytest.mark.parametrize("version,name", [
    (10, "canonical-neural-numeric-corroborated.v6"),
    (12, "canonical-neural-numeric-cpu.v1"),
    (14, "canonical-neural-auto-cpu.v1"),
    (15, "canonical-neural-auto-upright-cpu.v1"),
])
def test_new_numeric_profile_uses_existing_pinned_weights_only(tmp_path, version, name):
    import hashlib,json
    from vietdoc.ml.release_manifest import Release,ReleaseFile
    from vietdoc.pipeline.composition import PROFILE,checked_profile
    from vietdoc.pipeline.ocr.paddle_adapter import model_specs
    assert model_specs(name)['neural-vietocr']==model_specs('canonical-neural-transformer-preserve-marks.v5')['neural-vietocr']
    raw=json.dumps(dict(PROFILE,profile_version=version,recognition_profile=name,ocr_artifact_version=2)).encode()
    (tmp_path/'pipeline.json').write_bytes(raw)
    release=Release('fictional',tmp_path,(ReleaseFile('pipeline.json',hashlib.sha256(raw).hexdigest(),len(raw)),))
    assert checked_profile(release,ocr_artifact_version=2)['profile_version']==version
    with pytest.raises(ValueError):checked_profile(release)


@pytest.mark.parametrize('mode', ['axis', 'conflict', 'unresolved'])
@pytest.mark.parametrize('shift', [(0,0), (10,20)])
@pytest.mark.parametrize('profile', ['canonical-neural-numeric-corroborated.v6', 'canonical-neural-senocr-prose.v7',
                                    'canonical-neural-numeric-cpu.v1', 'canonical-neural-auto-cpu.v1'])
def test_predictor_uses_actual_pixel_footprint_and_never_replaces_abstention_with_tesseract(mode,shift,profile):
    import time
    from vietdoc.contracts.ocr import ImageInfo,PreparedPage
    from vietdoc.pipeline.ocr.paddle_adapter import _PaddleTessPredictor,_to_page
    headers = [rectangle(5,y,30,4) for y in (5,15,25)]
    target = (rectangle(50,60,7,7,45) if mode=='axis' else
              np.array([[50,60],[80,63],[80,68],[50,65]],dtype=float))
    polygons = [*headers,target]; frozen = target.copy()
    detector=Mock();detector.predict.return_value=iter([{'dt_polys':polygons}])
    tess=Mock();tess.GetUTF8Text.return_value='99';tess.MeanTextConf.return_value=95
    numeric=Mock();numeric.GetUTF8Text.return_value='99';numeric.MeanTextConf.return_value=95
    seen=[];neural=Mock()
    def observe(image,*,recrop,deadline):
        seen.append((image.size,image.getpixel((0,0)),None if recrop is None else recrop.size))
        if len(seen)<4:return 'metadata',False,False
        if mode=='axis':
            assert recrop is None
            return '7',False,False
        assert recrop is not None
        return ('32.000',True,False) if mode=='conflict' else ('',False,True)
    neural.recognize_corroborated.side_effect=observe
    cropper=Mock(side_effect=lambda pixels,polys:[np.full((4,12,3),(33,22,11),dtype=np.uint8)])
    predictor=_PaddleTessPredictor(detector,tess,lambda p:p,cropper,
        recognition_profile=profile,numeric_recognizer=numeric,neural_recognizer=neural)
    image=ImageInfo(200,200,'RGB','uint8');processed=ImageInfo(100,100,'RGB','uint8')
    metadata=PreparedPage(0,image,processed,'fixture.v1','available',((2,0,shift[0]),(0,2,shift[1]),(0,0,1)),None)
    pixels=np.full((200,200,3),(33,22,11),dtype=np.uint8)
    try:
        result=next(predictor.predict(np.zeros((100,100,3),dtype=np.uint8),deadline=time.monotonic()+5,
                                     canonical_pixels=pixels,metadata=metadata))
        np.testing.assert_array_equal(target,frozen)
        if mode=='unresolved':
            assert result['rec_texts'][-1]==''
            page=_to_page(result,metadata,artifact_version=2)
            assert page.recognition_status=='partial' and len(page.unreadable_regions)==1
        else:
            lo=np.floor(target.min(axis=0)*2+shift);hi=np.ceil(target.max(axis=0)*2+shift)
            expected=(np.array([[lo[0],lo[1]],[hi[0],lo[1]],[hi[0],hi[1]],[lo[0],hi[1]]])-shift)/2
            np.testing.assert_allclose(result['rec_polys'][-1],expected)
            assert result['rec_scores'][-1] is None
            if mode=='axis':assert seen[-1][:2]==((int(hi[0]-lo[0]),int(hi[1]-lo[1])),(11,22,33))
    finally:predictor.close()
    neural.close.assert_called_once()
