"""Explicit OCR candidate selection, not model-quality assertions."""
import hashlib
import json
from unittest.mock import Mock

from PIL import Image, ImageDraw
import pytest

from vietdoc.ml.release_manifest import Release, ReleaseFile
from vietdoc.pipeline.composition import PROFILE, checked_profile
from vietdoc.pipeline.ocr import neural_runtime as runtime
from vietdoc.pipeline.ocr.neural_crop import prepare_neural_crop
from vietdoc.pipeline.ocr.paddle_adapter import model_specs

PROFILE_NAME = 'canonical-neural-transformer-contrast.v4'


def test_cpu_automatic_route_depends_on_background_and_keeps_fixed_profiles():
    import numpy as np
    from vietdoc.pipeline.ocr import paddle_adapter as ocr

    auto = ocr.CPU_AUTO_RECOGNITION
    assert ocr.neural_device(auto) == "cpu"
    pixels = np.full((128, 128, 3), 250, dtype=np.uint8)
    pixels[:32] = 0
    assert ocr.page_profile(auto, pixels) == ocr.CPU_FRAGMENT_RECOGNITION
    pixels[32:64] = 249
    assert ocr.page_profile(auto, pixels) == ocr.CPU_NUMERIC_RECOGNITION
    for fixed in (ocr.NEURAL_FRAGMENT_RECOGNITION, ocr.CPU_FRAGMENT_RECOGNITION,
                  ocr.CPU_NUMERIC_RECOGNITION):
        assert ocr.page_profile(fixed, pixels) == fixed


def test_cpu_fragment_profile_uses_gpu_label_weights_without_transformer(tmp_path):
    from vietdoc.pipeline.ocr import paddle_adapter as ocr
    name = ocr.CPU_FRAGMENT_RECOGNITION
    assert ocr.model_specs(name) == ocr.model_specs(ocr.NEURAL_FRAGMENT_RECOGNITION)
    assert name not in ocr.CORROBORATED_PROFILES
    assert "transformer.pth" not in ocr.model_specs(name)["neural-vietocr"]["files"]
    assert ocr.neural_device(name) == "cpu"
    assert ocr.neural_device(ocr.NEURAL_FRAGMENT_RECOGNITION) == "cuda:0"
    assert ocr.neural_device(ocr.CPU_NUMERIC_RECOGNITION) == "cpu"
    for number in (13, 7, 12):
        profile = dict(PROFILE, profile_version=number, ocr_artifact_version=2, recognition_profile=name)
        raw = json.dumps(profile).encode()
        (tmp_path / "pipeline.json").write_bytes(raw)
        release = Release("fictional", tmp_path,
                          (ReleaseFile("pipeline.json", hashlib.sha256(raw).hexdigest(), len(raw)),))
        if number == 13:
            assert checked_profile(release, ocr_artifact_version=2) == profile
        else:
            with pytest.raises(ValueError):
                checked_profile(release, ocr_artifact_version=2)


@pytest.mark.parametrize('name', [PROFILE_NAME, 'canonical-neural-transformer-preserve-marks.v5'])
def test_transformer_profile_pins_architecture_weights_and_runtime_separately(name):
    spec=model_specs(name)['neural-vietocr']['files']
    assert spec['model.pth']==runtime.CONTRACT_LABEL_CHECKPOINT_SHA256
    assert spec['transformer.pth']=='380512193a8b6cbf6fad80deacdc9b6939d10d473d199892fc6408d13775ea59'
    assert spec['vgg-transformer.yml']=='0df9feee197754c7381871e5dfd07c6f3e292a4853eece6f1af240923e57c907'
    assert spec[runtime.WHEEL_NAME]==runtime.RUNTIME_WHEEL_SHA256


@pytest.mark.parametrize('number,name', [(8,PROFILE_NAME), (9,'canonical-neural-transformer-preserve-marks.v5')])
def test_transformer_requires_matching_manifest_and_explicit_v2_consumer(tmp_path,number,name):
    profile=dict(PROFILE,profile_version=number,ocr_artifact_version=2,recognition_profile=name)
    raw=json.dumps(profile).encode();(tmp_path/'pipeline.json').write_bytes(raw)
    release=Release('fictional',tmp_path,(ReleaseFile('pipeline.json',hashlib.sha256(raw).hexdigest(),len(raw)),))
    assert checked_profile(release,ocr_artifact_version=2)==profile
    with pytest.raises(ValueError):checked_profile(release)


def test_unpinned_transformer_config_fails_before_dependency_or_checkpoint_load(tmp_path,monkeypatch):
    config=tmp_path/'config.yml';config.write_text('cnn: {}')
    weights=tmp_path/'model.pth';weights.write_bytes(b'fictional')
    checked=Mock();monkeypatch.setattr(runtime,'verified_runtime',checked)
    with pytest.raises(ValueError):runtime.NeuralLineRecognizer(weights,transformer_config=config)
    checked.assert_not_called()


def test_contrast_crop_changes_only_owned_recognition_pixels():
    with Image.new('RGB',(30,24),(180,180,180)) as image:
        draw=ImageDraw.Draw(image);draw.rectangle((8,10,17,15),fill=(90,90,90))
        draw.point((15,6),fill=(95,95,95));original=image.tobytes()
        with prepare_neural_crop(image,contrast=True) as result:
            assert result.mode=='RGB'
            assert result.getextrema()==((0,255),)*3
            assert result.getpixel((0,0))==(255,255,255)
        assert image.tobytes()==original


@pytest.mark.parametrize('observed,expected',[
    ('23/09/2024 17:41','23/09/2024 17:41'),('42.000','42.000'),('2','2'),
    ('Thành tiền','Thành tiền'),('Phố sai chữ','Chữ do transformer quan sát'),
    ('Món mẫu A7','Chữ do transformer quan sát'),
])
def test_explicit_hybrid_routes_whole_observations_not_characters(tmp_path,monkeypatch,observed,expected):
    models=[]
    def factory(weights,**kw):
        model=Mock();model.recognize.return_value=observed if len(models)==0 else 'Chữ do transformer quan sát'
        models.append(model);return model
    monkeypatch.setattr(runtime,'NeuralLineRecognizer',factory)
    recognizer=runtime.RoutedLineRecognizer(tmp_path)
    try:
        assert recognizer.recognize(None,deadline=123)==expected
        assert models[1].recognize.call_count==(0 if expected==observed else 1)
    finally:recognizer.close()
    assert all(m.close.call_count==1 for m in models)


def test_failed_text_recognizer_load_closes_lexical_model(tmp_path,monkeypatch):
    model=Mock()
    def factory(weights,**kw):
        if 'transformer_config' in kw:raise ValueError('fictional bad transformer')
        return model
    monkeypatch.setattr(runtime,'NeuralLineRecognizer',factory)
    with pytest.raises(ValueError):runtime.RoutedLineRecognizer(tmp_path)
    model.close.assert_called_once()


def test_mark_preservation_is_only_forwarded_to_the_text_recognizer(tmp_path,monkeypatch):
    factory=Mock(side_effect=[Mock(),Mock()])
    monkeypatch.setattr(runtime,'NeuralLineRecognizer',factory)
    recognizer=runtime.RoutedLineRecognizer(tmp_path,preserve_marks=True)
    try:
        assert 'preserve_marks' not in factory.call_args_list[0].kwargs
        assert factory.call_args_list[1].kwargs['preserve_marks'] is True
    finally:recognizer.close()
