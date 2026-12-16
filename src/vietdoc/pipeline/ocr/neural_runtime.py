"""Offline, audited VietOCR runtime closure; never downloads or runs upstream setup."""
from base64 import urlsafe_b64encode
from contextlib import ExitStack
import csv
from hashlib import file_digest, sha256
from importlib import import_module
from importlib.metadata import distribution, PackageNotFoundError, version
import io
import json
from pathlib import Path
import re
import sys
import time
import unicodedata
import zipfile

from PIL import Image

from vietdoc.pipeline.ocr.neural_crop import prepare_neural_crop
from vietdoc.pipeline.extraction.ocr_input import norm
from vietdoc.pipeline.extraction.table import HEADERS, HEADER_ALIASES
from vietdoc.pipeline.normalization import normalize_money

UPSTREAM_COMMIT = 'ebd1a86d1d26ca65306e97b72779563e76e00dd8'
UPSTREAM_MANIFEST_SHA256 = 'c901c4141dd506e909ed283c16be779233b6bdf4c4e1db81c0b73bc0ad5fa417'
DISTRIBUTION = 'vietdoc-vietocr-runtime'
VERSION = '0.3.13+ebd1a86'
CHECKPOINT_SHA256 = 'd46b01859a5bb8f6ca7d403398a1704ac55e7690c11e25140dc70c47852553f0'
CONTRACT_LABEL_CHECKPOINT_SHA256 = '4b862922472f19fca90d9bdd459b9d52edd99a96b0047382771f1f269f159196'
TRANSFORMER_CHECKPOINT_SHA256 = '380512193a8b6cbf6fad80deacdc9b6939d10d473d199892fc6408d13775ea59'
TRANSFORMER_CONFIG_SHA256 = '0df9feee197754c7381871e5dfd07c6f3e292a4853eece6f1af240923e57c907'
RUNTIME_WHEEL_SHA256 = '419618c8c98bfc87352baa885892977f7d538d51bd701e98d8d5aa5e80db6c84'
WHEEL_NAME = f'vietdoc_vietocr_runtime-{VERSION}-py3-none-any.whl'
DEPENDENCIES = {'torch': '2.14.1', 'torchvision': '0.29.1', 'einops': '0.8.2',
                'numpy': '2.2.6', 'Pillow': '12.0.0', 'PyYAML': '6.0.2'}


def upstream_manifest():
    raw = Path(__file__).with_name('vietocr-source.json').read_bytes()
    if sha256(raw).hexdigest() != UPSTREAM_MANIFEST_SHA256:
        raise ValueError('Audited runtime source manifest does not match')
    return json.loads(raw)


def _runtime_path(name):
    if name in ('vietocr/tool/predictor.py', 'vietocr/tool/utils.py', 'setup.py'):
        return None  # Downloaders and upstream installation code are not runtime dependencies.
    if name.startswith('config/'):
        return 'vietocr/_runtime/' + name
    if name == 'LICENSE':
        return f'vietdoc_vietocr_runtime-{VERSION}.dist-info/licenses/LICENSE'
    return name


def _source_bytes(root, name, pin):
    path = root/name
    if (not path.is_file() or path.resolve() != path.absolute()
            or path.stat().st_size != pin['bytes']):
        raise ValueError('Audited runtime source is unavailable or linked')
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != pin['sha256']:
        raise ValueError('Audited runtime source checksum does not match')
    return raw


def build_runtime_wheel(source: Path, output: Path):
    """Build only reviewed bytes into a standard pure-Python wheel, offline."""
    source = Path(source).resolve()
    manifest = upstream_manifest()
    if manifest['commit'] != UPSTREAM_COMMIT:
        raise ValueError('Unreviewed runtime source revision')
    payload = {}
    for name, pin in manifest['files'].items():
        raw = _source_bytes(source, name, pin)
        target = _runtime_path(name)
        if target is not None:
            payload[target] = raw
    info = f'vietdoc_vietocr_runtime-{VERSION}.dist-info'
    metadata = (f'Metadata-Version: 2.1\nName: {DISTRIBUTION}\nVersion: {VERSION}\n'
                f'Summary: Audited inference-only VietOCR closure at {UPSTREAM_COMMIT}\n'
                'License: Apache-2.0 (upstream LICENSE; upstream setup MIT classifier disagrees)\n'
                'Requires-Python: >=3.11\n' +
                ''.join(f'Requires-Dist: {name}=={pin}\n' for name, pin in DEPENDENCIES.items()))
    payload[info+'/METADATA'] = metadata.encode()
    payload[info+'/WHEEL'] = b'Wheel-Version: 1.0\nGenerator: vietdoc-audited-closure-v1\nRoot-Is-Purelib: true\nTag: py3-none-any\n'
    payload[info+'/upstream-source-manifest.json'] = json.dumps(manifest, sort_keys=True).encode()
    record = io.StringIO(newline='')
    writer = csv.writer(record, lineterminator='\n')
    for name, data in sorted(payload.items()):
        writer.writerow((name, 'sha256='+urlsafe_b64encode(sha256(data).digest()).decode().rstrip('='), len(data)))
    writer.writerow((info+'/RECORD', '', ''))
    payload[info+'/RECORD'] = record.getvalue().encode()
    with zipfile.ZipFile(output, 'x', compression=zipfile.ZIP_DEFLATED) as wheel:
        for name, data in sorted(payload.items()):
            entry = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            entry.create_system = 0  # Preserve the accepted wheel bytes across build platforms.
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o644 << 16
            wheel.writestr(entry, data)


def verified_runtime():
    """Check installed source before importing its optional Torch code."""
    try:
        package = distribution(DISTRIBUTION)
    except PackageNotFoundError as exc:
        raise ValueError('Audited neural runtime is not installed') from exc
    if package.version != VERSION:
        raise ValueError('Audited neural runtime version does not match')
    expected = {}
    for name, pin in upstream_manifest()['files'].items():
        target = _runtime_path(name)
        if target is not None:
            path = Path(package.locate_file(target)).absolute()
            _source_bytes(path.parent, path.name, pin)
            if target.startswith('vietocr/'):
                if target.endswith('.py'):
                    module_name = target[:-3].replace('/', '.')
                    if module_name.endswith('.__init__'):
                        module_name = module_name[:-9]
                    expected[module_name] = path.resolve()
    for name, module in tuple(sys.modules.items()):
        if name == 'vietocr' or name.startswith('vietocr.'):
            origin = getattr(module, '__file__', None)
            if origin is None or Path(origin).resolve() != expected.get(name):
                raise ValueError('Cached neural runtime import origin does not match')
    import importlib.util
    spec = importlib.util.find_spec('vietocr')
    if spec is None or spec.origin is None or Path(spec.origin).resolve() != expected.get('vietocr'):
        raise ValueError('Neural runtime import origin does not match installed distribution')
    for name, pin in DEPENDENCIES.items():
        if version(name).split('+', 1)[0] != pin:
            raise ValueError('Neural runtime dependency version does not match')
    return package


def choose_observation(original: str, neural: str, *, preserve_fragments=False,
                       fold_header_marks=False) -> str:
    """Keep a real prior header if the new observation loses or contradicts its role."""
    old = HEADERS.get(HEADER_ALIASES.get(norm(original), norm(original)))
    new = HEADERS.get(HEADER_ALIASES.get(norm(neural), norm(neural)))
    if fold_header_marks:
        def folded(text):
            return ''.join(c for c in unicodedata.normalize('NFD', norm(text))
                           if not unicodedata.combining(c))
        # Only classify complete multiword headers; never rewrite observed characters.
        labels = {folded(label): role for label, role in HEADERS.items() if len(label.split()) > 1}
        labels.update({folded(label): HEADERS[target] for label, target in HEADER_ALIASES.items()
                       if len(label.split()) > 1})
        old = old or labels.get(folded(original))
        new = new or labels.get(folded(neural))
    if preserve_fragments and norm(original) in {
            word for label in HEADERS.keys() | HEADER_ALIASES.keys()
            for word in label.split() if word.isalpha()}:
        return original
    return original if not neural or old and old != new else neural


class NeuralLineRecognizer:
    """One bounded recognizer, with device explicitly selected by the profile."""
    def __init__(self, weights: Path, *, checkpoint_sha256=None, transformer_config: Path | None = None,
                 preserve_marks: bool = False, device: str = "cuda:0"):
        if device not in ("cpu", "cuda:0"):
            raise ValueError("Unsupported OCR device")
        self.device = device
        expected = CHECKPOINT_SHA256 if checkpoint_sha256 is None else checkpoint_sha256
        self.contrast = transformer_config is not None
        self.preserve_marks = preserve_marks
        if transformer_config is not None:
            transformer_config = Path(transformer_config).absolute()
            if (not transformer_config.is_file() or transformer_config.resolve() != transformer_config
                    or transformer_config.stat().st_size > 16384
                    or sha256(transformer_config.read_bytes()).hexdigest() != TRANSFORMER_CONFIG_SHA256
                    or checkpoint_sha256 not in (None, TRANSFORMER_CHECKPOINT_SHA256)):
                raise ValueError('Unapproved transformer recognition configuration')
            expected = TRANSFORMER_CHECKPOINT_SHA256
        elif expected not in (CHECKPOINT_SHA256, CONTRACT_LABEL_CHECKPOINT_SHA256):
            raise ValueError('Unapproved neural checkpoint selection')
        weights = Path(weights).absolute()
        if not weights.is_file() or weights.resolve() != weights:
            raise ValueError('Neural checkpoint does not match the pinned profile')
        with weights.open('rb') as stream:
            if file_digest(stream, 'sha256').hexdigest() != expected:
                raise ValueError('Neural checkpoint does not match the pinned profile')
        package = verified_runtime()
        import torch
        import yaml
        api = import_module('vietocr.tool.translate')
        # Recheck cached/imported module origins after transitive imports as well.
        verified_runtime()
        config = yaml.safe_load(Path(package.locate_file('vietocr/_runtime/config/base.yml')).read_text(encoding='utf-8'))
        selected_config = (transformer_config if transformer_config is not None else
                           Path(package.locate_file('vietocr/_runtime/config/vgg-seq2seq.yml')))
        config.update(yaml.safe_load(selected_config.read_text(encoding='utf-8')))
        if transformer_config is not None:
            config['seq_modeling'] = 'transformer'
        config['cnn']['pretrained'] = False
        config['device'] = self.device
        if self.device == 'cuda:0' and not torch.cuda.is_available():
            raise ValueError('This accepted neural profile requires CUDA device 0')
        self.model = None
        with ExitStack() as resources:
            model, vocab = api.build_model(config)
            resources.callback(model.to, 'cpu')
            state = torch.load(weights, map_location='cpu', weights_only=True)
            model.load_state_dict(state, strict=True)
            self.model, self.vocab, self.api = model.eval(), vocab, api
            resources.pop_all()

    def recognize(self, image: Image.Image, *, deadline: float,
                  page_cache: dict[tuple[tuple[int, int], bytes], str] | None = None) -> str:
        import torch
        if time.monotonic() >= deadline:
            raise TimeoutError('Neural OCR deadline expired')
        key = None
        with prepare_neural_crop(image, contrast=self.contrast, preserve_marks=self.preserve_marks) as crop:
            # Match the exact model input, including its shape. At most 3 MiB of RGB per page.
            if page_cache is not None and crop.width * crop.height <= 8192:
                key = (crop.size, crop.tobytes())
                if time.monotonic() >= deadline:
                    raise TimeoutError('Neural OCR deadline expired')
                if key in page_cache:
                    return page_cache[key]
            tensor = self.api.process_input(crop, 32, 32, 512).to(self.device)
            with torch.inference_mode():
                sequences, _ = self.api.translate(tensor, self.model, max_seq_length=128)
            text = self.vocab.decode(sequences[0].tolist()).strip()
        if time.monotonic() >= deadline:
            raise TimeoutError('Neural OCR deadline expired')
        if key is not None and page_cache is not None and text and len(page_cache) < 128:
            page_cache[key] = text
        return text

    def close(self):
        model, self.model = self.model, None
        if model is not None:
            model.to('cpu')


class RoutedLineRecognizer:
    """Explicit two-model profile: retain structured observations, recognize prose."""
    def __init__(self, root: Path, *, preserve_marks: bool = False, device: str = "cuda:0"):
        with ExitStack() as resources:
            self.lexical = NeuralLineRecognizer(root / 'model.pth',
                                               checkpoint_sha256=CONTRACT_LABEL_CHECKPOINT_SHA256, device=device)
            resources.callback(self.lexical.close)
            self.text = NeuralLineRecognizer(root / 'transformer.pth',
                checkpoint_sha256=TRANSFORMER_CHECKPOINT_SHA256,
                transformer_config=root / 'vgg-transformer.yml', preserve_marks=preserve_marks, device=device)
            resources.callback(self.text.close)
            resources.pop_all()

    def recognize(self, image: Image.Image, *, deadline: float) -> str:
        observed = self.lexical.recognize(image, deadline=deadline)
        return self._route(observed, image, deadline)

    def _route(self, observed, image, deadline):
        label = norm(observed)
        if (re.fullmatch(r'\d[\d.,:/ \-]*(?:đ|₫|vnđ|vnd)?', observed.strip(), re.IGNORECASE)
                or label in HEADERS or label in HEADER_ALIASES
                or label in {word for text in HEADERS.keys() | HEADER_ALIASES.keys() for word in text.split()}):
            return observed
        return self._recognize_prose(image, deadline=deadline)

    def _recognize_prose(self, image, *, deadline):
        return self.text.recognize(image, deadline=deadline)

    def recognize_corroborated(self, image, *, recrop, deadline):
        """Return whole observations only; unresolved numeric conflicts abstain."""
        observed = self.lexical.recognize(image, deadline=deadline)
        first = normalize_money(observed)
        if first.status != 'ok':
            return self._route(observed, image, deadline), False, False
        second = self.text.recognize(image, deadline=deadline)
        alternative = normalize_money(second)
        if alternative.status != 'ok' or alternative.value == first.value:
            return observed, False, False
        if recrop is None:
            return '', False, True

        def comparison_value(raw):
            value = normalize_money(raw)
            if value.status != 'ok' and raw.endswith(('d','D')):
                # Compare a currency-glyph observation; never publish a rewritten token.
                value = normalize_money(raw[:-1])
            return value.value if value.status == 'ok' else None

        left = self.lexical.recognize(recrop, deadline=deadline)
        right = self.text.recognize(recrop, deadline=deadline)
        value = comparison_value(left)
        if value is not None and value == comparison_value(right):
            if value == first.value:
                return observed, True, False
            if value == alternative.value:
                return second, True, False
        return '', False, True

    def close(self):
        try:
            self.text.close()
        finally:
            self.lexical.close()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Build audited optional VietOCR inference wheel offline')
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build_runtime_wheel(args.source, args.output)
