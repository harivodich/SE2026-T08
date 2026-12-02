"""Optional recognizer must be explicit, offline and source pinned."""
from hashlib import sha256
import csv
import io
import zipfile
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from vietdoc.pipeline.ocr import neural_runtime as runtime


def source_tree(tmp_path, monkeypatch):
    entries = {
        'vietocr/__init__.py': b'',
        'vietocr/tool/translate.py': b'# fictional build fixture\n',
        'vietocr/tool/predictor.py': b'# excluded downloader\n',
        'vietocr/tool/utils.py': b'# excluded downloader\n',
        'config/base.yml': b'vocab: abc\n',
        'LICENSE': b'fictional license fixture\n',
        'setup.py': b'raise RuntimeError("Must never execute upstream setup")\n',
    }
    manifest = dict(commit=runtime.UPSTREAM_COMMIT, files={
        name: dict(sha256=sha256(data).hexdigest(), bytes=len(data))
        for name, data in entries.items()})
    monkeypatch.setattr(runtime, 'upstream_manifest', lambda: manifest)
    for name, data in entries.items():
        path = tmp_path/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return manifest


def test_offline_wheel_preserves_source_and_license_without_running_setup(tmp_path, monkeypatch):
    manifest = source_tree(tmp_path/'source', monkeypatch)
    target = tmp_path/'runtime.whl'
    runtime.build_runtime_wheel(tmp_path/'source', target)
    with zipfile.ZipFile(target) as wheel:
        assert wheel.testzip() is None
        names = set(wheel.namelist())
        assert 'vietocr/tool/predictor.py' not in names
        assert 'vietocr/tool/utils.py' not in names
        assert sha256(wheel.read('vietocr/tool/translate.py')).hexdigest() == manifest['files']['vietocr/tool/translate.py']['sha256']
        license_name = next(n for n in names if n.endswith('/licenses/LICENSE'))
        assert wheel.read(license_name) == b'fictional license fixture\n'
        record = next(n for n in names if n.endswith('/RECORD'))
        assert {row[0] for row in csv.reader(io.StringIO(wheel.read(record).decode()))} == names
        metadata = wheel.read(next(n for n in names if n.endswith('/METADATA'))).decode()
        assert 'Apache-2.0' in metadata and runtime.UPSTREAM_COMMIT in metadata
        assert wheel.read('vietocr/_runtime/config/base.yml') == b'vocab: abc\n'


def test_tampered_upstream_is_rejected_before_wheel_creation(tmp_path, monkeypatch):
    source_tree(tmp_path/'source', monkeypatch)
    (tmp_path/'source/vietocr/tool/translate.py').write_text('changed')
    target = tmp_path/'runtime.whl'
    with pytest.raises(ValueError, match='source'):
        runtime.build_runtime_wheel(tmp_path/'source', target)
    assert not target.exists()


@pytest.mark.parametrize(('old', 'neural', 'expected'), [
    ('Số lượng', 'Số lượng', 'Số lượng'),
    ('Số lượng', 'Số lưọng', 'Số lượng'),
    ('Đơn giá', 'Thành tiền', 'Đơn giá'),
    ('Giá bán', 'not a header', 'Giá bán'),
    ('Nến thơm sai', 'Nến thơm hư cấu', 'Nến thơm hư cấu'),
    ('123.000', '', '123.000'),
])
def test_header_fallback_uses_only_actual_observed_strings(old, neural, expected):
    assert runtime.choose_observation(old, neural) == expected


@pytest.mark.parametrize(('old', 'neural', 'expected'), [
    ('lượng', 'lương', 'lượng'),
    ('Số', 'Sổ', 'Số'),
    ('giá', 'gia', 'giá'),
    ('mặt hàng', 'mặt hàng mới', 'mặt hàng mới'),
    ('Nến thơm sai', 'Nến thơm hư cấu', 'Nến thơm hư cấu'),
])
def test_fragment_profile_preserves_only_exact_observed_header_words(old, neural, expected):
    assert runtime.choose_observation(old, neural, preserve_fragments=True) == expected
    if old == 'lượng':
        assert runtime.choose_observation(old, neural) == neural


def test_missing_runtime_distribution_fails_before_model_import(monkeypatch):
    def missing(_):
        raise runtime.PackageNotFoundError('fictional unavailable package')
    monkeypatch.setattr(runtime, 'distribution', missing)
    with pytest.raises(ValueError, match='runtime'):
        runtime.verified_runtime()


def test_partial_model_load_releases_own_cuda_model_without_downloads(tmp_path, monkeypatch):
    weights = tmp_path/'weights.pth'
    weights.write_bytes(b'fictional checkpoint')
    monkeypatch.setattr(runtime, 'CHECKPOINT_SHA256', sha256(weights.read_bytes()).hexdigest())
    for name in ('base.yml', 'vgg-seq2seq.yml'):
        path = tmp_path/'vietocr/_runtime/config'/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('cnn: {}\n')
    package = SimpleNamespace(locate_file=lambda name: tmp_path/name)
    monkeypatch.setattr(runtime, 'verified_runtime', lambda: package)
    model = Mock()
    api = SimpleNamespace(build_model=Mock(return_value=(model, Mock())))
    monkeypatch.setattr(runtime, 'import_module', lambda _: api)
    torch = SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: True),
                            load=Mock(side_effect=RuntimeError('fictional invalid state dict')))
    monkeypatch.setitem(runtime.sys.modules, 'torch', torch)
    with pytest.raises(RuntimeError, match='invalid state dict'):
        runtime.NeuralLineRecognizer(weights)
    model.to.assert_called_once_with('cpu')
    torch.load.assert_called_once_with(weights, map_location='cpu', weights_only=True)
    assert api.build_model.call_args.args[0]['cnn']['pretrained'] is False


def test_unpinned_checkpoint_is_rejected_without_importing_neural_dependencies(tmp_path, monkeypatch):
    weights = tmp_path/'weights.pth'
    weights.write_bytes(b'not the approved trained checkpoint')
    checked = Mock()
    monkeypatch.setattr(runtime, 'verified_runtime', checked)
    with pytest.raises(ValueError, match='checkpoint'):
        runtime.NeuralLineRecognizer(weights)
    checked.assert_not_called()


def test_supplied_checksum_cannot_authorize_an_unknown_checkpoint(tmp_path, monkeypatch):
    weights = tmp_path/'untrusted.pth'
    weights.write_bytes(b'not an accepted trained checkpoint')
    checked = Mock()
    monkeypatch.setattr(runtime, 'verified_runtime', checked)
    with pytest.raises(ValueError, match='checkpoint'):
        runtime.NeuralLineRecognizer(weights, checkpoint_sha256=sha256(weights.read_bytes()).hexdigest())
    checked.assert_not_called()


@pytest.mark.parametrize('platform', [0, 3])
def test_wheel_platform_header_is_canonical(tmp_path, monkeypatch, platform):
    source_tree(tmp_path/'source', monkeypatch)
    original = zipfile.ZipInfo
    class PlatformZipInfo(original):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.create_system = platform
    monkeypatch.setattr(runtime.zipfile, 'ZipInfo', PlatformZipInfo)
    wheel = tmp_path/'runtime.whl'
    runtime.build_runtime_wheel(tmp_path/'source', wheel)
    with zipfile.ZipFile(wheel) as bundle:
        assert {item.create_system for item in bundle.infolist()} == {0}
