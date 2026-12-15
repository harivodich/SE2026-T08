"""Pinned CPU text detection, Tesseract and an explicit optional CUDA recognizer.

Models are explicitly provisioned; load/inference never downloads weights. The
service owns model_root and lifecycle. Input is a LoadedPage, never a request URL.
"""

from hashlib import sha256
from contextlib import ExitStack
from importlib.metadata import version
import json
import math
import os
import re
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
from threading import Lock
import time
from urllib.request import urlopen

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from vietdoc.contracts.ocr import OcrBlock, OcrPage, PreparedPage, UnreadableRegion
from vietdoc.pipeline.geometry import GEOMETRY_VERSION, canonical_quad, pixel_quad, reading_order, inverse_projective_transform
from vietdoc.pipeline.preprocess import LoadedPage
from vietdoc.pipeline.ocr import OCR_STAGE_VERSION, OcrError, recognize_document
from vietdoc.pipeline.ocr.preview import render_preview
from vietdoc.pipeline.ocr.neural_runtime import (
    CHECKPOINT_SHA256, CONTRACT_LABEL_CHECKPOINT_SHA256, RUNTIME_WHEEL_SHA256, WHEEL_NAME,
    TRANSFORMER_CHECKPOINT_SHA256, TRANSFORMER_CONFIG_SHA256,
)
from vietdoc.pipeline.ocr.senocr_runtime import (
    RECOGNITION as SENOCR_RECOGNITION, ProseOutputError, source_manifest as senocr_manifest,
)


RUNTIME_VERSIONS = {
    "paddleocr": "3.3.2", "paddlex": "3.3.13", "paddlepaddle": "3.3.1",
    "numpy": "2.2.6", "tesserocr": "2.12.0",
    "opencv-contrib-python": "4.10.0.84", "shapely": "2.2.0", "pyclipper": "1.4.0",
}
MODELS = {
    "PP-OCRv5_mobile_det": {
        "source": "https://paddle-model-ecology.bj.bcebos.com/paddlex/official_inference_model/paddle3.0.0/PP-OCRv5_mobile_det_infer.tar",
        "sha256": "50446e5d01ac2a73d5319c89513281f6578414c888c602f9af13f93feefffc58",
        "files": {
            "inference.json": "05feef1acb00aa4cd7362b15f7f501fc4f99d7b1fa73c1c871e0c7b1504b0f5c",
            "inference.pdiparams": "afa1820cb16c1fd0dad589d0f8b389139061c1ef6d68019685fd07be997dda5b",
            "inference.yml": "98069072e1b6b37d727fd9d9f11725faa46d6ea0de012f2ed26caea011c37699",
        },
    },
    "tessdata-vie": {
        "source": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/e12c65a915945e4c28e237a9b52bc4a8f39a0cec/vie.traineddata",
        "sha256": "b6b49293d95d0b6dbd8780174627e82c75be957b6f4ed9862155540d6b00bb45",
        "files": {"vie.traineddata": "b6b49293d95d0b6dbd8780174627e82c75be957b6f4ed9862155540d6b00bb45"},
    },
}
MODEL_SET_ID = "ppocrv5-det-tess-vie-50446e5d01ac-b6b49293d95d"
OCR_VERSION = (
    MODEL_SET_ID + ";paddleocr=3.3.2;paddlex=3.3.13;paddle=3.3.1;"
    "tesserocr=2.12.0;tesseract=5.5.3;cv=4.10.0.84;shapely=2.2.0;clipper=1.4.0;meantextconf/100;cpu4.cooperative.v4;"
    + GEOMETRY_VERSION
)
MAX_BLOCKS = 1000
MAX_TEXT_CHARS = 50_000
LEGACY_RECOGNITION = "processed.v1"
CANONICAL_RECOGNITION = "canonical-x2-pad10.v1"
BILINGUAL_RECOGNITION = "canonical-x2-pad10-numeric-bilingual.v1"
NEURAL_RECOGNITION = "canonical-neural-trim250-header.v1"
NEURAL_LABEL_RECOGNITION = "canonical-neural-trim250-contract-labels.v2"
NEURAL_FRAGMENT_RECOGNITION = "canonical-neural-trim250-header-fragments.v3"
CPU_FRAGMENT_RECOGNITION = "canonical-neural-trim250-header-fragments-cpu.v1"
NEURAL_TRANSFORMER_RECOGNITION = "canonical-neural-transformer-contrast.v4"
NEURAL_PRESERVE_RECOGNITION = "canonical-neural-transformer-preserve-marks.v5"
NEURAL_NUMERIC_RECOGNITION = "canonical-neural-numeric-corroborated.v6"
CPU_NUMERIC_RECOGNITION = "canonical-neural-numeric-cpu.v1"
CPU_AUTO_RECOGNITION = "canonical-neural-auto-cpu.v1"
CPU_UPRIGHT_RECOGNITION = "canonical-neural-auto-upright-cpu.v1"
CPU_AUTO_PROFILES = (CPU_AUTO_RECOGNITION, CPU_UPRIGHT_RECOGNITION)
CORROBORATED_PROFILES = (NEURAL_NUMERIC_RECOGNITION, CPU_NUMERIC_RECOGNITION,
                         *CPU_AUTO_PROFILES, SENOCR_RECOGNITION)
NEURAL_PROFILES = (NEURAL_RECOGNITION, NEURAL_LABEL_RECOGNITION, NEURAL_FRAGMENT_RECOGNITION, CPU_FRAGMENT_RECOGNITION,
                   NEURAL_TRANSFORMER_RECOGNITION, NEURAL_PRESERVE_RECOGNITION, *CORROBORATED_PROFILES)
RECOGNITION_PROFILES = (LEGACY_RECOGNITION, CANONICAL_RECOGNITION, BILINGUAL_RECOGNITION, *NEURAL_PROFILES)
NEURAL_MODEL = {"files": {
    "model.pth": CHECKPOINT_SHA256,
    WHEEL_NAME: RUNTIME_WHEEL_SHA256,
}}
NEURAL_LABEL_MODEL = {"files": {
    "model.pth": CONTRACT_LABEL_CHECKPOINT_SHA256,
    WHEEL_NAME: RUNTIME_WHEEL_SHA256,
}}
NEURAL_TRANSFORMER_MODEL = {"files": {
    "model.pth": CONTRACT_LABEL_CHECKPOINT_SHA256,
    "transformer.pth": TRANSFORMER_CHECKPOINT_SHA256,
    "vgg-transformer.yml": TRANSFORMER_CONFIG_SHA256,
    WHEEL_NAME: RUNTIME_WHEEL_SHA256,
}}
BILINGUAL_MODEL = {
    "source": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/e12c65a915945e4c28e237a9b52bc4a8f39a0cec/eng.traineddata",
    "sha256": "8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba",
    "files": {"vie.traineddata": MODELS["tessdata-vie"]["sha256"],
              "eng.traineddata": "8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba"},
}
MAX_RECOGNITION_PIXELS = 8_000_000


def neural_device(recognition_profile: str) -> str:
    if recognition_profile not in NEURAL_PROFILES:
        raise ValueError("Expected a neural OCR profile")
    cpu = (CPU_NUMERIC_RECOGNITION, CPU_FRAGMENT_RECOGNITION, *CPU_AUTO_PROFILES)
    return "cpu" if recognition_profile in cpu else "cuda:0"


def page_profile(profile, pixels):
    """Use trim250 alone only when near-white pixels dominate the page."""
    if profile not in CPU_AUTO_PROFILES:
        return profile
    # Sample the processed image once, before reading any text. Dark margins
    # survive trim250 and benefit from contrast adjustment and numeric checks.
    background = np.all(pixels[::8, ::8] >= 250, axis=2)
    if np.count_nonzero(background) * 2 > background.size:
        return CPU_FRAGMENT_RECOGNITION
    return CPU_NUMERIC_RECOGNITION


def model_specs(recognition_profile=LEGACY_RECOGNITION):
    if recognition_profile not in RECOGNITION_PROFILES:
        raise ValueError("Unsupported recognition profile")
    specs = dict(MODELS)
    if recognition_profile in (BILINGUAL_RECOGNITION, *NEURAL_PROFILES):
        specs["tessdata-vie-eng"] = BILINGUAL_MODEL
    if recognition_profile in NEURAL_PROFILES:
        specs["neural-vietocr"] = NEURAL_MODEL if recognition_profile == NEURAL_RECOGNITION else NEURAL_LABEL_MODEL
        if recognition_profile in (NEURAL_TRANSFORMER_RECOGNITION, NEURAL_PRESERVE_RECOGNITION, *CORROBORATED_PROFILES):
            specs["neural-vietocr"] = NEURAL_TRANSFORMER_MODEL
        if recognition_profile == SENOCR_RECOGNITION:
            specs['senocr_vi'] = {'files': {entry['path']: entry['sha256'] for entry in senocr_manifest()['files']}}
    return specs


def _recognition_class(text):
    if len(text) > MAX_TEXT_CHARS:
        raise OcrError("OUTPUT_INVALID", "OCR text exceeds output cap")
    if re.fullmatch(r"[0-9][0-9., ]*(?:đ|₫|vnd|vnđ)?", text, re.IGNORECASE):
        return "number"
    return "ascii" if re.fullmatch(r"[a-z]{1,4}", text, re.IGNORECASE | re.ASCII) else None


def _file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_link(path: Path) -> bool:
    # Includes Windows junctions, also when running on Python 3.11.
    return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400)


def _verify_model(directory: Path, spec: dict) -> None:
    if not directory.is_dir() or _is_link(directory):
        raise OcrError("MANIFEST_UNAVAILABLE", "Pinned model directory is unavailable")
    if {entry.name for entry in directory.iterdir()} != set(spec["files"]):
        raise OcrError("MANIFEST_UNAVAILABLE", "Pinned model file set does not match")
    for name, expected in spec["files"].items():
        path = directory / name
        if not path.is_file() or _is_link(path) or _file_hash(path) != expected:
            raise OcrError("MANIFEST_UNAVAILABLE", "Pinned model checksum does not match")


def provision_models(model_root: Path, *, recognition_profile=LEGACY_RECOGNITION) -> None:
    """Explicit offline-setup action, never called by load/recognize.

    Fixed official URLs, size caps, exact file/hash checks, no extractall and no
    overwrite of an existing invalid model. Hashes pin observed upstream bytes.
    """
    specs = model_specs(recognition_profile)
    if recognition_profile in NEURAL_PROFILES:
        raise OcrError("MANIFEST_UNAVAILABLE", "Neural profile needs the audited local checkpoint and runtime wheel; provision bilingual base models separately")
    root = Path(model_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    for name, spec in specs.items():
        destination = root / (name + "_infer")
        if destination.exists():
            _verify_model(destination, spec)
            continue
        with TemporaryDirectory(prefix=".ocr-download-", dir=root) as temporary:
            temp = Path(temporary)
            download = temp / "download"
            with urlopen(spec["source"], timeout=30) as response, download.open("xb") as stream:
                size = 0
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    if size > 20 * 1024 * 1024:
                        raise OcrError("MANIFEST_UNAVAILABLE", "Model download exceeds pinned size cap")
                    stream.write(chunk)
            if _file_hash(download) != spec["sha256"]:
                raise OcrError("MANIFEST_UNAVAILABLE", "Model download checksum does not match")
            staged = temp / "model"
            staged.mkdir()
            if name == "tessdata-vie":
                download.rename(staged / "vie.traineddata")
            elif name == "tessdata-vie-eng":
                (staged / "vie.traineddata").write_bytes((root / "tessdata-vie_infer/vie.traineddata").read_bytes())
                download.rename(staged / "eng.traineddata")
            else:
                with tarfile.open(download) as archive:
                    expected = {name + "_infer/" + filename for filename in spec["files"]}
                    files = [member for member in archive.getmembers() if not member.isdir()]
                    if {member.name for member in files} != expected or len(files) != len(expected):
                        raise OcrError("MANIFEST_UNAVAILABLE", "Unexpected model archive file set")
                    for member in files:
                        if not member.isfile() or not 0 < member.size <= 20 * 1024 * 1024:
                            raise OcrError("MANIFEST_UNAVAILABLE", "Invalid model archive member")
                        with archive.extractfile(member) as source:
                            (staged / Path(member.name).name).write_bytes(source.read())
            _verify_model(staged, spec)
            staged.rename(destination)


def _source_quad(polygon, width: int, height: int) -> np.ndarray:
    raw = np.asarray(polygon)
    if raw.shape != (4, 2) or raw.dtype.kind not in "fiu" or not np.isfinite(raw).all():
        raise ValueError("Invalid detector quad")
    raw = raw.astype(np.float64)
    pixel_quad(raw.tolist(), width, height)
    return raw


def _canonical_quad(polygon, metadata: PreparedPage) -> tuple | None:
    raw = _source_quad(polygon, metadata.processed.width, metadata.processed.height)
    return canonical_quad(raw.tolist(), metadata)


def _sort_polygons(polygons):
    return [polygons[index] for index in reading_order([np.asarray(polygon).tolist() for polygon in polygons])]


def _to_page(result, metadata: PreparedPage, *, artifact_version: int = 1, ocr_version: str | None = None) -> OcrPage:
    texts, polygons, scores = (result[key] for key in ("rec_texts", "rec_polys", "rec_scores"))
    if not len(texts) == len(polygons) == len(scores) or len(texts) > MAX_BLOCKS:
        raise ValueError("Unaligned or oversized OCR output")
    if any(not isinstance(text, str) for text in texts) or sum(map(len, texts)) > MAX_TEXT_CHARS:
        raise ValueError("Invalid or oversized OCR text")
    blocks, unreadable = [], []
    for index, (text, polygon, score) in enumerate(zip(texts, polygons, scores), start=1):
        if score is not None:
            if isinstance(score, (bool, np.bool_)) or not isinstance(score, (int, float, np.integer, np.floating)):
                raise ValueError("Invalid recognition score")
            score = float(score)
        quad = _canonical_quad(polygon, metadata)
        region_id = f"p0-b{index:04d}"
        reason = metadata.geometry_reason if quad is None else None
        if artifact_version == 2 and not text.strip():
            unreadable.append(UnreadableRegion(region_id, quad, score, reason))
        else:
            blocks.append(OcrBlock(region_id, text, quad, score, reason))
    page = OcrPage(0, metadata.canonical.width, metadata.canonical.height, ocr_version or OCR_VERSION, tuple(blocks),
                   artifact_version=artifact_version, unreadable_regions=tuple(unreadable))
    page.validate_against(metadata)
    return page


def _check_deadline(deadline: float) -> None:
    if time.monotonic() >= deadline:
        raise OcrError("COMPUTE_TIMEOUT", "OCR budget has expired")


class _PaddleTessPredictor:
    def __init__(self, detector, recognizer, sorter, cropper, *, recognition_profile=LEGACY_RECOGNITION,
                 numeric_recognizer=None, neural_recognizer=None):
        if (recognition_profile not in RECOGNITION_PROFILES
                or (recognition_profile in (BILINGUAL_RECOGNITION, *NEURAL_PROFILES)) != (numeric_recognizer is not None)
                or (recognition_profile in NEURAL_PROFILES) != (neural_recognizer is not None)):
            raise ValueError("Unsupported recognition profile")
        self.detector, self.recognizer = detector, recognizer
        self.numeric_recognizer = numeric_recognizer
        self.neural_recognizer = neural_recognizer
        self.sorter, self.cropper = sorter, cropper
        self.recognition_profile = recognition_profile

    def predict(self, pixels, *, deadline: float, canonical_pixels=None, metadata=None):
        _check_deadline(deadline)
        profile = page_profile(self.recognition_profile, pixels)
        reader = self.neural_recognizer
        if self.recognition_profile in CPU_AUTO_PROFILES and profile == CPU_FRAGMENT_RECOGNITION:
            reader = reader.lexical
        high_resolution = profile != LEGACY_RECOGNITION
        if high_resolution and (canonical_pixels is None or metadata is None):
            raise OcrError("OUTPUT_INVALID", "Canonical recognition needs prepared source pixels")
        for detected in self.detector.predict(pixels):
            _check_deadline(deadline)
            polygons = detected["dt_polys"]
            if len(polygons) > MAX_BLOCKS:
                raise OcrError("OUTPUT_INVALID", "Too many detected text regions")
            try:
                for polygon in polygons:
                    _source_quad(polygon, pixels.shape[1], pixels.shape[0])
            except (ValueError, TypeError, OverflowError) as exc:
                raise OcrError("OUTPUT_INVALID", "Detector returned invalid text geometry") from exc
            polygons = self.sorter(polygons)
            upright = set()
            page_cache = None
            if self.recognition_profile == CPU_UPRIGHT_RECOGNITION and profile == CPU_FRAGMENT_RECOGNITION:
                from vietdoc.pipeline.ocr.neural_crop import upright_row_cells
                upright = upright_row_cells(polygons)
                page_cache = {}
            canonical_polygons = None
            text_angle = None
            if profile in CORROBORATED_PROFILES:
                from vietdoc.pipeline.ocr.neural_crop import document_text_angle
                canonical_polygons = []
                for polygon in polygons:
                    quad = _canonical_quad(polygon, metadata)
                    if quad is None:
                        raise OcrError('OUTPUT_INVALID', 'Numeric recognition requires canonical geometry')
                    canonical_polygons.append(np.asarray([[x*metadata.canonical.width, y*metadata.canonical.height]
                                                         for x,y in quad], dtype=np.float32))
                text_angle = document_text_angle(canonical_polygons)
            output_polygons = list(polygons)
            texts, scores = [], []
            total_chars = 0
            for index, polygon in enumerate(polygons):
                _check_deadline(deadline)
                if high_resolution:
                    quad = _canonical_quad(polygon, metadata)
                    if quad is None:
                        raise OcrError("OUTPUT_INVALID", "Canonical recognition requires verified geometry")
                    canonical_polygon = np.asarray([
                        [x * metadata.canonical.width, y * metadata.canonical.height] for x, y in quad
                    ], dtype=np.float32)
                    # Bound the canonical envelope before the vendor allocates its minimum-area warp.
                    span = np.ptp(canonical_polygon.astype(np.float64), axis=0)
                    envelope_width, envelope_height = (math.ceil(float(value)) + 2 for value in span)
                    if 4 * envelope_width * envelope_height > MAX_RECOGNITION_PIXELS:
                        raise OcrError("PROFILE_EXCEEDED", "Canonical crop envelope exceeds pixel budget")
                    crop = self.cropper(canonical_pixels, [canonical_polygon])[0]
                    height, width = crop.shape[:2]
                    # PaddleX rotates tall crops counter-clockwise for vertical
                    # text. Undo only a confirmed axis swap for a compact cell.
                    if (index in upright and envelope_height > envelope_width
                            and 1.5 * height <= width <= 2.25 * height):
                        crop = np.rot90(crop, -1)
                        height, width = crop.shape[:2]
                    if (2 * width + 20) * (2 * height + 20) > MAX_RECOGNITION_PIXELS:
                        raise OcrError("PROFILE_EXCEEDED", "Recognition crop exceeds pixel budget")
                else:
                    crop = self.cropper(pixels, [polygon])[0]
                _check_deadline(deadline)
                with ExitStack() as images:
                    image = images.enter_context(Image.fromarray(np.ascontiguousarray(crop[:, :, ::-1])))
                    recrop = None
                    envelope = None
                    used_envelope = False
                    if canonical_polygons is not None and text_angle is not None:
                        from vietdoc.pipeline.ocr.neural_crop import ambiguous_text_axis, recognition_envelope
                        try:
                            envelope = recognition_envelope(canonical_polygons[index],
                                canonical_polygons[:index]+canonical_polygons[index+1:],
                                metadata.canonical.width, metadata.canonical.height,
                                max_pixels=MAX_RECOGNITION_PIXELS)
                        except ValueError as exc:
                            raise OcrError('PROFILE_EXCEEDED', 'Numeric recognition envelope exceeds budget') from exc
                        if envelope is not None:
                            left,top,right,bottom = envelope
                            if (2*(right-left)+20)*(2*(bottom-top)+20) > MAX_RECOGNITION_PIXELS:
                                raise OcrError('PROFILE_EXCEEDED', 'Numeric recognition envelope exceeds budget')
                            recrop = images.enter_context(Image.fromarray(np.ascontiguousarray(
                                canonical_pixels[top:bottom,left:right,::-1])))
                            if ambiguous_text_axis(canonical_polygons[index], text_angle):
                                image, recrop, used_envelope = recrop, None, True
                    observed_crop = image
                    if high_resolution:
                        scaled = images.enter_context(image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS))
                        image = images.enter_context(ImageOps.expand(scaled, border=10, fill="white"))
                    try:
                        _check_deadline(deadline)
                        self.recognizer.SetImage(image)
                        _check_deadline(deadline)
                        text = self.recognizer.GetUTF8Text().strip()
                        _check_deadline(deadline)
                        score = self.recognizer.MeanTextConf() / 100.0
                    finally:
                        self.recognizer.Clear()
                    lexical_class = _recognition_class(text) if self.numeric_recognizer is not None else None
                    if lexical_class is not None:
                        try:
                            _check_deadline(deadline)
                            self.numeric_recognizer.SetImage(image)
                            _check_deadline(deadline)
                            candidate = self.numeric_recognizer.GetUTF8Text().strip()
                            _check_deadline(deadline)
                            candidate_score = self.numeric_recognizer.MeanTextConf() / 100.0
                            if _recognition_class(candidate) == lexical_class:
                                text, score = candidate, candidate_score
                        finally:
                            self.numeric_recognizer.Clear()
                    if reader is not None:
                        from vietdoc.pipeline.ocr.neural_runtime import choose_observation
                        _check_deadline(deadline)
                        try:
                            conflict = False
                            if profile in CORROBORATED_PROFILES:
                                neural, selected_envelope, conflict = reader.recognize_corroborated(
                                    observed_crop, recrop=recrop, deadline=deadline)
                                used_envelope |= selected_envelope
                            elif page_cache is not None:
                                neural = reader.recognize(observed_crop, deadline=deadline, page_cache=page_cache)
                            else:
                                neural = reader.recognize(observed_crop, deadline=deadline)
                        except TimeoutError as exc:
                            raise OcrError("COMPUTE_TIMEOUT", "Neural OCR budget has expired") from exc
                        except ProseOutputError as exc:
                            raise OcrError("OUTPUT_INVALID", "Prose OCR output was incomplete or oversized") from exc
                        text = '' if conflict or profile == SENOCR_RECOGNITION and not neural.strip() else choose_observation(text, neural,
                            preserve_fragments=profile in (
                                NEURAL_FRAGMENT_RECOGNITION, CPU_FRAGMENT_RECOGNITION, NEURAL_TRANSFORMER_RECOGNITION,
                                NEURAL_PRESERVE_RECOGNITION, *CORROBORATED_PROFILES))
                        score = None
                        _check_deadline(deadline)
                    if used_envelope:
                        left,top,right,bottom = envelope
                        canonical = np.asarray([[left,top,1],[right,top,1],[right,bottom,1],[left,bottom,1]],dtype=np.float64)
                        try:
                            projected = canonical @ np.asarray(inverse_projective_transform(metadata.inverse_transform)).T
                            if np.any(projected[:,2] == 0):
                                raise ValueError('Invalid recognition footprint')
                            selected_polygon = projected[:,:2]/projected[:,2,None]
                            _source_quad(selected_polygon, metadata.processed.width, metadata.processed.height)
                        except ValueError as exc:
                            raise OcrError('OUTPUT_INVALID', 'Cannot map recognition footprint') from exc
                        output_polygons[index] = selected_polygon
                total_chars += len(text)
                if total_chars > MAX_TEXT_CHARS:
                    raise OcrError("OUTPUT_INVALID", "OCR text exceeds output cap")
                texts.append(text)
                scores.append(score)
            _check_deadline(deadline)
            yield {"rec_texts": texts, "rec_polys": output_polygons, "rec_scores": scores,
                   "page_profile": profile}

    def close(self):
        try:
            self.recognizer.End()
        finally:
            try:
                if self.numeric_recognizer is not None:
                    self.numeric_recognizer.End()
            finally:
                if self.neural_recognizer is not None:
                    self.neural_recognizer.close()
                self.detector = None


def _build_predictor(root: Path, *, recognition_profile=LEGACY_RECOGNITION):
    if os.environ.get("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "").lower() != "true":
        raise OcrError("MODEL_LOAD_FAILED", "Disable Paddle model source checks before loading local models")
    from paddleocr import TextDetection
    from paddlex.inference.pipelines.components import CropByPolys
    import tesserocr

    if not tesserocr.tesseract_version().startswith("tesseract 5.5.3\n"):
        raise OcrError("MANIFEST_UNAVAILABLE", "Native Tesseract version does not match pinned runtime")
    detector = TextDetection(
        model_name="PP-OCRv5_mobile_det", model_dir=str(root / "PP-OCRv5_mobile_det_infer"),
        limit_side_len=1920 if recognition_profile in NEURAL_PROFILES else 960,
        limit_type="max", device="cpu", cpu_threads=4, enable_mkldnn=False,
    )
    with ExitStack() as resources:
        recognizer = tesserocr.PyTessBaseAPI(
            path=str(root / "tessdata-vie_infer"), lang="vie",
            psm=tesserocr.PSM.SINGLE_LINE, oem=tesserocr.OEM.LSTM_ONLY,
        )
        resources.callback(recognizer.End)
        numeric = None
        if recognition_profile in (BILINGUAL_RECOGNITION, *NEURAL_PROFILES):
            numeric = tesserocr.PyTessBaseAPI(
                path=str(root / "tessdata-vie-eng_infer"), lang="vie+eng",
                psm=tesserocr.PSM.SINGLE_LINE, oem=tesserocr.OEM.LSTM_ONLY,
            )
            resources.callback(numeric.End)
        neural = None
        if recognition_profile in NEURAL_PROFILES:
            from vietdoc.pipeline.ocr.neural_runtime import NeuralLineRecognizer, RoutedLineRecognizer
            expected = model_specs(recognition_profile)["neural-vietocr"]["files"]["model.pth"]
            if recognition_profile == SENOCR_RECOGNITION:
                from vietdoc.pipeline.ocr.senocr_runtime import SenOCRRoutedRecognizer
                neural = SenOCRRoutedRecognizer(root / 'neural-vietocr_infer', root / 'senocr_vi_infer')
            else:
                neural = (RoutedLineRecognizer(root / 'neural-vietocr_infer',
                              device=neural_device(recognition_profile),
                              preserve_marks=recognition_profile != NEURAL_TRANSFORMER_RECOGNITION)
                          if recognition_profile in (NEURAL_TRANSFORMER_RECOGNITION, NEURAL_PRESERVE_RECOGNITION, *CORROBORATED_PROFILES) else
                          NeuralLineRecognizer(root / "neural-vietocr_infer/model.pth", checkpoint_sha256=expected,
                                               device=neural_device(recognition_profile)))
            resources.callback(neural.close)
        predictor = _PaddleTessPredictor(detector, recognizer, _sort_polygons, CropByPolys("quad"),
                                         recognition_profile=recognition_profile, numeric_recognizer=numeric,
                                         neural_recognizer=neural)
        resources.pop_all()
        return predictor


class VietnameseOcrEngine:
    """One reusable engine/slot; optional profile 5 uses CUDA for recognition.

    A running native call retains its slot until it really returns. The budget is
    cooperative between native calls/regions; this is not hard cancellation.
    """

    def __init__(self, model_root: Path, *, artifact_version: int = 1, recognition_profile=LEGACY_RECOGNITION):
        # v2 is an explicit consumer opt-in until the fixture migration is accepted.
        if type(artifact_version) is not int or artifact_version not in (1, 2):
            raise ValueError("Unsupported OCR artifact version")
        if (recognition_profile not in RECOGNITION_PROFILES
                or recognition_profile != LEGACY_RECOGNITION and artifact_version != 2):
            raise ValueError("Unsupported OCR recognition/artifact combination")
        self.artifact_version = artifact_version
        self.recognition_profile = recognition_profile
        self.model_root = Path(model_root).resolve()
        self._predictor = None
        self._slot = Lock()
        self.load_seconds = None
        self.last_inference_seconds = None

    @property
    def ready(self) -> bool:
        return self._predictor is not None

    def load(self):
        if not self._slot.acquire(blocking=False):
            raise OcrError("AI_BUSY", "OCR engine slot is busy")
        try:
            if self.ready:
                return self
            started = time.monotonic()
            for package, expected in RUNTIME_VERSIONS.items():
                if version(package) != expected:
                    raise OcrError("MANIFEST_UNAVAILABLE", "OCR runtime version does not match pinned manifest")
            for name, spec in model_specs(self.recognition_profile).items():
                _verify_model(self.model_root / (name + "_infer"), spec)
            if self.recognition_profile in NEURAL_PROFILES:
                from vietdoc.pipeline.ocr.neural_runtime import verified_runtime, PackageNotFoundError
                try:
                    verified_runtime()
                except (ValueError, PackageNotFoundError) as exc:
                    raise OcrError("MANIFEST_UNAVAILABLE", "Pinned neural runtime is unavailable") from exc
            self._predictor = _build_predictor(self.model_root, recognition_profile=self.recognition_profile)
            self.load_seconds = time.monotonic() - started
            return self
        except OcrError:
            raise
        except MemoryError as exc:
            raise OcrError("MODEL_OOM", "OCR memory allocation failed") from exc
        except Exception as exc:
            raise OcrError("MODEL_LOAD_FAILED", "Pinned OCR engine could not be loaded") from exc
        finally:
            self._slot.release()

    def recognize(self, loaded: LoadedPage, *, remaining_budget_ms: int = 180_000) -> OcrPage:
        if not self._slot.acquire(blocking=False):
            raise OcrError("AI_BUSY", "OCR engine slot is busy")
        try:
            if not self.ready:
                raise OcrError("AI_NOT_READY", "OCR engine has not been loaded")
            if type(remaining_budget_ms) is not int or remaining_budget_ms <= 0:
                raise OcrError("COMPUTE_TIMEOUT", "OCR budget has expired")
            started = time.monotonic()
            deadline = started + remaining_budget_ms / 1000
            metadata = loaded.metadata
            for image, descriptor in ((loaded.canonical, metadata.canonical), (loaded.processed, metadata.processed)):
                if image.mode != "RGB" or descriptor.color_order != "RGB" or image.size != (descriptor.width, descriptor.height):
                    raise OcrError("INPUT_INVALID", "Prepared pixels do not match RGB image metadata")
            pixels = np.ascontiguousarray(np.asarray(loaded.processed)[:, :, ::-1])
            try:
                _check_deadline(deadline)
                arguments = {}
                if self.recognition_profile != LEGACY_RECOGNITION:
                    arguments = dict(canonical_pixels=np.ascontiguousarray(np.asarray(loaded.canonical)[:, :, ::-1]),
                                     metadata=metadata)
                    _check_deadline(deadline)
                outputs = iter(self._predictor.predict(pixels, deadline=deadline, **arguments))
                missing = object()
                result = next(outputs, missing)
                _check_deadline(deadline)
                if result is missing or next(outputs, missing) is not missing:
                    raise OcrError("OUTPUT_INVALID", "Expected one OCR page")
            except OcrError:
                raise
            except MemoryError as exc:
                raise OcrError("MODEL_OOM", "OCR memory allocation failed") from exc
            except Exception as exc:
                raise OcrError("INTERNAL_ERROR", "OCR engine inference failed") from exc
            finally:
                self.last_inference_seconds = time.monotonic() - started
            try:
                ocr_version = OCR_VERSION if self.recognition_profile == LEGACY_RECOGNITION else (
                    OCR_VERSION + ";recognition=" + self.recognition_profile)
                if self.recognition_profile in NEURAL_PROFILES:
                    revision = 5 if self.recognition_profile == NEURAL_RECOGNITION else 6
                    device = "cpu4" if neural_device(self.recognition_profile) == "cpu" else "cpu4+cuda0"
                    ocr_version = ocr_version.replace("cpu4.cooperative.v4", f"{device}.cooperative.v{revision}")
                    selected = model_specs(self.recognition_profile)["neural-vietocr"]["files"]["model.pth"]
                    ocr_version += ";detector=max1920;neural=" + selected + ";runtime=" + RUNTIME_WHEEL_SHA256
                    active = self.recognition_profile
                    if active in CPU_AUTO_PROFILES:
                        active = result.get("page_profile")
                        if active not in (CPU_FRAGMENT_RECOGNITION, CPU_NUMERIC_RECOGNITION):
                            raise ValueError("Missing CPU OCR route")
                        ocr_version += ";route=" + active
                    if active in (NEURAL_TRANSFORMER_RECOGNITION, NEURAL_PRESERVE_RECOGNITION, *CORROBORATED_PROFILES):
                        ocr_version += (';text-neural=' + TRANSFORMER_CHECKPOINT_SHA256
                            + ';routing=seq2seq-lexical-transformer-text.v1;decoder=greedy128;crop=gray-autocontrast1-trim250.v1;config='
                            + TRANSFORMER_CONFIG_SHA256)
                        if self.recognition_profile in (NEURAL_PRESERVE_RECOGNITION, *CORROBORATED_PROFILES):
                            ocr_version = ocr_version.replace('crop=gray-autocontrast1-trim250.v1',
                                                              'crop=gray-trim250-autocontrast1.v2')
                        if self.recognition_profile in CORROBORATED_PROFILES:
                            ocr_version += ';numeric=dual-observation-pixel-envelope.v1;footprint=actual-recognition-envelope.v1'
                        if self.recognition_profile == SENOCR_RECOGNITION:
                            from vietdoc.pipeline.ocr.senocr_runtime import VERSION, MODEL_SHA256
                            ocr_version = ocr_version.replace('routing=seq2seq-lexical-transformer-text.v1',
                                'routing=seq2seq-lexical-transformer-numeric-senocr-prose.v2')
                            ocr_version += ';prose=' + MODEL_SHA256 + ';prose-runtime=' + VERSION
                page = _to_page(result, metadata, artifact_version=self.artifact_version, ocr_version=ocr_version)
            except (ValueError, KeyError, TypeError, OverflowError) as exc:
                raise OcrError("OUTPUT_INVALID", "OCR output violates the page contract") from exc
            _check_deadline(deadline)
            return page
        except MemoryError as exc:
            raise OcrError("MODEL_OOM", "OCR memory allocation failed") from exc
        finally:
            self._slot.release()

    def close(self):
        if not self._slot.acquire(blocking=False):
            raise OcrError("AI_BUSY", "OCR engine slot is busy")
        try:
            if self._predictor is not None:
                predictor, self._predictor = self._predictor, None
                predictor.close()
        finally:
            self._slot.release()


def draw_overlay(canonical: Image.Image, page: OcrPage) -> Image.Image:
    """Draw actual canonical quads and IDs/scores, without vendor font downloads."""
    if canonical.mode != "RGB" or canonical.size != (page.width, page.height):
        raise ValueError("Overlay must use the matching canonical RGB image")
    image = canonical.copy()
    draw = ImageDraw.Draw(image)
    for block in (*page.blocks, *page.unreadable_regions):
        if block.quad is None:
            continue
        points = [(x * page.width, y * page.height) for x, y in block.quad]
        unreadable = isinstance(block, UnreadableRegion)
        color = "darkorange" if unreadable else "red"
        draw.line(points + [points[0]], fill=color, width=2)
        label = (block.region_id + " unreadable" if unreadable else block.block_id) + ("" if block.score is None else f" {block.score:.2f}")
        x, y = min(points, key=lambda point: (point[1], point[0]))
        draw.text((x, max(0, y - 14)), label, fill=color)
    return image


def main() -> int:
    """Small local smoke CLI; service integration is owned by AI-2."""
    import argparse
    from vietdoc.pipeline.preprocess import PreprocessError, PreprocessLimits

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path)
    parser.add_argument("--model-root", type=Path, required=True)
    parser.add_argument("--download", action="store_true", help="Explicitly provision pinned pretrained weights")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/evaluation/ocr-smoke"))
    parser.add_argument("--processed-long-edge", type=int, default=2000)
    parser.add_argument("--artifact-version", type=int, choices=(1, 2), default=1,
                        help="Explicit opt-in to proposed v2 partial/unreadable artifacts")
    parser.add_argument("--recognition-profile", choices=RECOGNITION_PROFILES,
                        default=LEGACY_RECOGNITION)
    parser.add_argument("--transcript", type=Path, help="Optional UTF-8 reference; never used by OCR")
    args = parser.parse_args()
    engine = VietnameseOcrEngine(args.model_root, artifact_version=args.artifact_version,
                                recognition_profile=args.recognition_profile)
    try:
        if args.download:
            provision_models(args.model_root, recognition_profile=args.recognition_profile)
        if args.input is None:
            if args.download:
                return 0
            parser.error("input is required unless provisioning models")
        limits = PreprocessLimits(processed_long_edge=args.processed_long_edge)
        with args.input.open("rb") as stream:
            data = stream.read(limits.max_file_bytes + 1)
        reference = None
        if args.transcript:
            with args.transcript.open("r", encoding="utf-8-sig") as stream:
                reference = stream.read(MAX_TEXT_CHARS + 1)
            if len(reference) > MAX_TEXT_CHARS:
                raise ValueError("Transcript exceeds text cap")
        engine.load()  # Warm lifecycle startup happens outside a job's deadline.
        with recognize_document(data, engine, limits=limits, remaining_budget_ms=180_000) as result:
            loaded, page = result.loaded, result.ocr
            args.output_dir.mkdir(parents=True, exist_ok=False)
            loaded.canonical.save(args.output_dir / "canonical.png")
            with draw_overlay(loaded.canonical, page) as overlay:
                overlay.save(args.output_dir / "overlay.png")
            (args.output_dir / "ocr.json").write_text(json.dumps(page.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            (args.output_dir / "preview.html").write_text(render_preview(loaded.canonical, page, transcript=reference), encoding="utf-8")
            summary = {
                "ocr_stage_version": OCR_STAGE_VERSION,
                "ocr_version": page.ocr_version, "input_sha256": loaded.input_sha256,
                "prepared": loaded.metadata.to_dict(), "load_seconds": engine.load_seconds,
                "inference_seconds": engine.last_inference_seconds,
                "score_method": "Tesseract MeanTextConf (0..100) / 100; not field correctness",
                "block_count": len(page.blocks),
                "artifact_version": page.artifact_version, "recognition_status": page.recognition_status,
                "unreadable_count": len(page.unreadable_regions), "review_flags": list(page.review_flags),
            }
            if reference is not None:
                # Whitespace only; do not strip Vietnamese accents or change prediction.
                summary["transcript_exact_after_whitespace"] = " ".join(reference.split()) == " ".join(" ".join(block.text for block in page.blocks).split())
            (args.output_dir / "run.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({k: v for k, v in summary.items() if k != "prepared"}, ensure_ascii=True))
        return 0
    except (OcrError, PreprocessError) as exc:
        print(json.dumps({"code": exc.code, "message": str(exc)}))
        return 2
    except (OSError, ValueError):
        print(json.dumps({"code": "INPUT_INVALID", "message": "Check local input, transcript, limits and a new output directory"}))
        return 2
    finally:
        engine.close()


if __name__ == "__main__":
    raise SystemExit(main())
