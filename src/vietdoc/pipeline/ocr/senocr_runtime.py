"""Pinned, offline experimental prose OCR; no model-provided Python is executed."""
from hashlib import file_digest, sha256
from importlib.metadata import version
import json
from pathlib import Path
import time

from PIL import Image

from vietdoc.pipeline.ocr.neural_runtime import RoutedLineRecognizer, choose_observation

SOURCE_SHA256 = 'a87bb2a6b5d0c931d479ff9b2c2f8f85ed20dba37e6bb9d02ab7c4c7d18f6678'
RECOGNITION = 'canonical-neural-senocr-prose.v7'
MODEL_SHA256 = '7eddf25b5fd85055ac559108d2e33e07146f8eaf82e8fc38cc434a49f4fb2ff1'
VERSION = 'senocr-9c52e6f53ef8;transformers=5.20.2;bf16;eager;OCR:;greedy128;blank-constant+symbol-abstention;prior-header-guard.v3'


class ProseOutputError(ValueError):
    """Expected model-output rejection, distinct from unexpected engine faults."""


def _constant_crop(image, deadline):
    if time.monotonic() >= deadline:
        raise TimeoutError('Prose OCR deadline expired')
    if image.mode != 'RGB' or min(image.size) <= 0 or image.width * image.height > 4_000_000:
        raise ValueError('Bounded RGB recognition crop required')
    return all(low == high for low, high in image.getextrema())


def source_manifest():
    raw = Path(__file__).with_name('senocr-source.json').read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Unapproved prose recognizer source manifest')
    return json.loads(raw)


class SenOCRLineRecognizer:
    def __init__(self, root: Path):
        root = Path(root).absolute()
        if root.resolve() != root:
            raise ValueError('Prose model directory must not be linked')
        for entry in source_manifest()['files']:
            path = root / entry['path']
            if not path.is_file() or path.resolve() != path or path.stat().st_size != entry['size']:
                raise ValueError('Prose model asset is unavailable or linked')
            with path.open('rb') as stream:
                if file_digest(stream, 'sha256').hexdigest() != entry['sha256']:
                    raise ValueError('Prose model asset checksum does not match')
        if version('transformers') != '5.20.2' or version('torch').split('+')[0] != '2.14.1':
            raise ValueError('Prose OCR dependency versions do not match')
        import torch
        from transformers import AutoProcessor, PaddleOCRVLForConditionalGeneration

        if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
            raise ValueError('Prose OCR requires CUDA0 with native bfloat16 support')
        self.model = None
        self.processor = AutoProcessor.from_pretrained(root, local_files_only=True, trust_remote_code=False)
        model, info = PaddleOCRVLForConditionalGeneration.from_pretrained(
            root, local_files_only=True, trust_remote_code=False, use_safetensors=True,
            dtype=torch.bfloat16, attn_implementation='eager', output_loading_info=True)
        if any(info.get(key) for key in ('missing_keys', 'unexpected_keys', 'mismatched_keys', 'error_msgs')):
            raise ValueError('Prose model parameters do not match the native architecture')
        if not all(item.__class__.__module__.startswith('transformers.') for item in (model, self.processor)):
            raise ValueError('Prose OCR must use the installed native implementation')
        try:
            self.model = model.to('cuda:0').eval()
        except Exception:
            model.to('cpu')
            raise

    def recognize(self, image: Image.Image, *, deadline: float) -> str:
        # No spatial signal exists in a constant crop; a generative decoder can invent words.
        if _constant_crop(image, deadline):
            return ''
        text = self._decode(image, deadline=deadline).strip()
        if time.monotonic() >= deadline:
            raise TimeoutError('Prose OCR deadline expired')
        return text if any(character.isalnum() for character in text) else ''

    def _decode(self, image, *, deadline):
        import torch
        messages = [{'role': 'user', 'content': [
            {'type': 'image', 'image': image}, {'type': 'text', 'text': 'OCR:'}]}]
        inputs = self.processor.apply_chat_template(messages, add_generation_prompt=True,
            tokenize=True, return_dict=True, return_tensors='pt')
        inputs = {key: value.to(device='cuda:0', dtype=torch.bfloat16 if value.is_floating_point()
                                else value.dtype) for key, value in inputs.items()}
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('Prose OCR deadline expired')
        with torch.inference_mode():
            output = self.model.generate(**inputs, do_sample=False, num_beams=1,
                                        max_new_tokens=128, max_time=remaining, use_cache=True)
        tokens = output[0, inputs['input_ids'].shape[-1]:]
        eos = self.model.generation_config.eos_token_id or self.processor.tokenizer.eos_token_id
        eos = [eos] if isinstance(eos, int) else eos
        if time.monotonic() >= deadline:
            raise TimeoutError('Prose OCR deadline expired')
        if not len(tokens) or eos is None or int(tokens[-1]) not in eos:
            raise ProseOutputError('Truncated prose OCR output')
        text = self.processor.tokenizer.decode(tokens.tolist(), skip_special_tokens=True,
                                               clean_up_tokenization_spaces=False)
        if len(text) > 512:
            raise ProseOutputError('Prose OCR output exceeds character cap')
        return text

    def close(self):
        model, self.model = self.model, None
        if model is not None:
            model.to('cpu')


class SenOCRRoutedRecognizer(RoutedLineRecognizer):
    """Keep both old numeric observers; only dispatch prose to the new member."""
    def __init__(self, root: Path, prose_root: Path):
        super().__init__(root, preserve_marks=True)
        try:
            self.prose = SenOCRLineRecognizer(prose_root)
        except Exception:
            super().close()
            raise

    def _recognize_prose(self, image, *, deadline):
        observed = self.prose.recognize(image, deadline=deadline)
        if not observed:
            return ''
        # Keep the existing recognizer's structural vocabulary when prose loses it.
        prior = self.text.recognize(image, deadline=deadline)
        return choose_observation(prior, observed, preserve_fragments=True, fold_header_marks=True)

    def recognize(self, image, *, deadline):
        return '' if _constant_crop(image, deadline) else super().recognize(image, deadline=deadline)

    def recognize_corroborated(self, image, *, recrop, deadline):
        if _constant_crop(image, deadline):
            return '', False, True
        return super().recognize_corroborated(image, recrop=recrop, deadline=deadline)

    def close(self):
        try:
            self.prose.close()
        finally:
            super().close()
