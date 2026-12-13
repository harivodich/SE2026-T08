"""Experimental prose OCR preserves actual observations and numeric corroboration."""
import time
from types import SimpleNamespace
from unittest.mock import Mock, MagicMock

import numpy as np
import pytest
from PIL import Image

from vietdoc.pipeline.ocr.senocr_runtime import SenOCRLineRecognizer, SenOCRRoutedRecognizer


@pytest.mark.parametrize('color', ['white', (230, 230, 230), (224, 236, 255), 'black'])
def test_spatially_constant_crop_abstains_without_calling_the_model(color):
    model = object.__new__(SenOCRLineRecognizer)
    model._decode = Mock(side_effect=AssertionError('No image signal'))
    with Image.new('RGB', (80, 20), color) as image:
        assert model.recognize(image, deadline=time.monotonic() + 5) == ''
    model._decode.assert_not_called()


def test_faint_detached_ink_is_not_thresholded_away_or_rewritten():
    model = object.__new__(SenOCRLineRecognizer)
    model._decode = Mock(return_value='  Mẫu chữ nhạt  ')
    with Image.new('RGB', (80, 20), (245, 245, 245)) as image:
        image.putpixel((20, 4), (244, 244, 244)); before = image.tobytes()
        assert model.recognize(image, deadline=time.monotonic() + 5) == 'Mẫu chữ nhạt'
        assert image.tobytes() == before
    model._decode.assert_called_once()


@pytest.mark.parametrize('text', ['___', '-----', '…', ''])
def test_separator_only_output_abstains_without_fabricating_letters(text):
    model = object.__new__(SenOCRLineRecognizer)
    model._decode = Mock(return_value=text)
    with Image.new('RGB', (80, 20), 'white') as image:
        image.putpixel((2, 2), (0, 0, 0))
        assert model.recognize(image, deadline=time.monotonic() + 5) == ''


def test_expired_budget_applies_to_blank_crops_too():
    model = object.__new__(SenOCRLineRecognizer)
    with Image.new('RGB', (80, 20), 'white') as image:
        with pytest.raises(TimeoutError): model.recognize(image, deadline=0)


def test_wrong_assets_fail_before_loading_optional_frameworks(tmp_path):
    with pytest.raises(ValueError): SenOCRLineRecognizer(tmp_path)


def test_routed_blank_abstains_before_the_numeric_models_can_invent_a_header():
    model = object.__new__(SenOCRRoutedRecognizer)
    model.lexical = Mock(side_effect=AssertionError('No signal'))
    model.text = Mock(); model.prose = Mock()
    with Image.new('RGB', (80, 20), 'white') as image:
        assert model.recognize_corroborated(image, recrop=None, deadline=time.monotonic() + 5) == ('', False, True)
    model.lexical.recognize.assert_not_called()


def test_new_prose_member_does_not_replace_either_numeric_observer():
    model = object.__new__(SenOCRRoutedRecognizer)
    model.lexical = Mock(); model.text = Mock(); model.prose = Mock()
    model.lexical.recognize.side_effect = ['37.000', '32.000d']
    model.text.recognize.side_effect = ['32.000', '32.000d']
    image = Image.new('RGB', (30, 20), 'white'); image.putpixel((2, 2), (0, 0, 0))
    assert model.recognize_corroborated(image, recrop=object(), deadline=time.monotonic() + 5) == ('32.000', True, False)
    model.prose.recognize.assert_not_called()
    model.lexical.recognize.side_effect = None
    model.text.recognize.side_effect = None
    model.text.recognize.return_value = 'Văn bản cũ'
    model.lexical.recognize.return_value = 'chữ quan sát'
    model.prose.recognize.return_value = 'Văn bản thử'
    assert model.recognize(image, deadline=time.monotonic() + 5) == 'Văn bản thử'
    image.close()
    assert model.text.recognize.call_count == 3


def test_prose_cannot_erase_an_existing_table_header_or_resurrect_abstention():
    model = object.__new__(SenOCRRoutedRecognizer)
    model.text = Mock(); model.prose = Mock()
    model.text.recognize.return_value = 'Thành tiên'
    model.prose.recognize.return_value = 'Nội dung khác'
    assert model._recognize_prose(object(), deadline=100) == 'Thành tiên'
    model.prose.recognize.return_value = ''
    assert model._recognize_prose(object(), deadline=100) == ''
    assert model.text.recognize.call_count == 1


def test_profile11_is_explicit_and_pins_the_prose_assets_separately(tmp_path):
    import hashlib, json
    from vietdoc.ml.release_manifest import Release, ReleaseFile
    from vietdoc.pipeline.composition import PROFILE, checked_profile
    from vietdoc.pipeline.ocr.paddle_adapter import model_specs
    from vietdoc.pipeline.ocr.senocr_runtime import RECOGNITION, MODEL_SHA256
    spec = model_specs(RECOGNITION)
    assert spec['senocr_vi']['files']['model-00001-of-00001.safetensors'] == MODEL_SHA256
    assert spec['neural-vietocr'] == model_specs('canonical-neural-numeric-corroborated.v6')['neural-vietocr']
    assert 'senocr_vi' not in model_specs('canonical-neural-numeric-corroborated.v6')
    raw = json.dumps(dict(PROFILE, profile_version=11, recognition_profile=RECOGNITION, ocr_artifact_version=2)).encode()
    (tmp_path/'pipeline.json').write_bytes(raw)
    release = Release('fictional', tmp_path, (ReleaseFile('pipeline.json', hashlib.sha256(raw).hexdigest(), len(raw)),))
    assert checked_profile(release, ocr_artifact_version=2)['profile_version'] == 11
    with pytest.raises(ValueError): checked_profile(release)


@pytest.mark.parametrize('tokens,eos,expired,error', [([10, 20, 30], 99, False, ValueError),
    ([10, 20, 30], 30, True, TimeoutError), ([10], 30, False, ValueError)])
def test_partial_or_expired_generation_never_returns_a_transcription(monkeypatch, tokens, eos, expired, error):
    import sys
    from vietdoc.pipeline.ocr import senocr_runtime as runtime
    monkeypatch.setitem(sys.modules, 'torch', MagicMock())
    monkeypatch.setattr(runtime.time, 'monotonic', Mock(side_effect=[0, 2 if expired else 0]))
    model = object.__new__(SenOCRLineRecognizer)
    tensor = Mock(); tensor.shape = (1, 1); tensor.is_floating_point.return_value = False
    tensor.to.return_value = tensor
    model.processor = Mock(); model.processor.apply_chat_template.return_value = {'input_ids': tensor}
    model.model = Mock(); model.model.generate.return_value = np.array([tokens])
    model.model.generation_config = SimpleNamespace(eos_token_id=eos)
    with pytest.raises(error): model._decode(object(), deadline=1)
    model.processor.tokenizer.decode.assert_not_called()


def test_prose_initialization_failure_releases_both_numeric_models(monkeypatch, tmp_path):
    from vietdoc.pipeline.ocr import neural_runtime, senocr_runtime
    models = [Mock(), Mock()]
    monkeypatch.setattr(neural_runtime, 'NeuralLineRecognizer', Mock(side_effect=models))
    monkeypatch.setattr(senocr_runtime, 'SenOCRLineRecognizer', Mock(side_effect=ValueError('Bad model pin')))
    with pytest.raises(ValueError): SenOCRRoutedRecognizer(tmp_path, tmp_path)
    for model in models: model.close.assert_called_once()
