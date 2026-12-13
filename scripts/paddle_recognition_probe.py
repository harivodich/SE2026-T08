"""Offline, pinned Paddle recognizer comparison; never changes a serving model."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import time


def checked_asset(root, relative, expected):
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('Asset path escapes experiment root')
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError('Asset checksum mismatch')
    return path


def checked_characters(config):
    post = config['PostProcess']
    chars = post['character_dict']
    if (post['name'] != 'CTCLabelDecode' or not chars
            or any(not isinstance(c, str) or len(c) != 1 for c in chars)
            or len(chars) != len(set(chars)) or ' ' in chars):
        raise ValueError('Expected unique character CTC dictionary without implicit space')
    return chars


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    protocol_path = root / 'protocol.json'
    protocol_bytes = protocol_path.read_bytes()
    plan = json.loads(protocol_bytes)
    if plan['promotion_allowed'] is not False:
        raise ValueError('This probe cannot promote a model')
    paths = {name: checked_asset(root, spec['path'], spec['sha256'])
             for name, spec in plan['model'].items()}
    rows = plan['records']
    if not rows or len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Expected nonempty unique input IDs')
    assets = [checked_asset(root, r['path'], r['sha256']) for r in rows]

    os.environ['PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK'] = 'true'
    import cv2
    import numpy as np
    import paddle
    import paddle.inference as pi
    from PIL import Image
    import yaml
    from paddlex.inference.models.text_recognition.processors import (
        CTCLabelDecode, OCRReisizeNormImg,
    )

    cv2.setNumThreads(1)
    model_config = yaml.safe_load(paths['config'].read_text(encoding='utf-8'))
    chars = checked_characters(model_config)
    if len(chars) != 239:
        raise ValueError('Pinned model requires 239 explicit characters')
    transforms = model_config['PreProcess']['transform_ops']
    if (transforms[0]['DecodeImage'] != {'channel_first': False, 'img_mode': 'BGR'}
            or transforms[2]['RecResizeImg']['image_shape'] != [3, 48, 320]):
        raise ValueError('Unexpected native preprocessing contract')
    resize = OCRReisizeNormImg(rec_image_shape=[3, 48, 320])
    decoder = CTCLabelDecode(character_list=chars, use_space_char=True)
    if decoder.character != ['blank'] + chars + [' ']:
        raise ValueError('CTC blank/space mapping mismatch')
    a = decoder.character.index('A')
    if decoder.decode(np.array([[a, a, 0, a]]), is_remove_duplicate=True)[0][0] != 'AA':
        raise ValueError('CTC collapse self-check failed')

    config = pi.Config(str(paths['graph']), str(paths['weights']))
    config.disable_gpu()
    config.set_cpu_math_library_num_threads(4)
    config.disable_glog_info()
    config.disable_mkldnn()
    config.enable_new_ir(True)
    predictor = pi.create_predictor(config)
    if len(predictor.get_input_names()) != 1 or len(predictor.get_output_names()) != 1:
        raise ValueError('Expected single input/output recognizer')
    handle = predictor.get_input_handle(predictor.get_input_names()[0])
    output = predictor.get_output_handle(predictor.get_output_names()[0])
    results = []
    started = time.monotonic()
    for row, path in zip(rows, assets):
        if time.monotonic() - started > plan['seconds_budget']:
            raise TimeoutError('Experiment wall budget exceeded')
        with Image.open(path) as image:
            if not 0 < image.width * image.height <= 4_000_000:
                raise ValueError('Input image size limit')
            bgr = np.asarray(image.convert('RGB'))[:, :, ::-1].copy()
        tensor = resize([bgr])[0][None]
        if (tensor.dtype != np.float32 or tensor.shape[:3] != (1, 3, 48)
                or not 320 <= tensor.shape[-1] <= 3200
                or not np.isfinite(tensor).all()
                or tensor.min() < -1 or tensor.max() > 1):
            raise ValueError('Invalid native BGR/resize/normalization result')
        begin = time.monotonic()
        handle.reshape(tensor.shape)
        handle.copy_from_cpu(tensor)
        predictor.run()
        probabilities = output.copy_to_cpu()
        if (probabilities.ndim != 3 or probabilities.shape[0] != 1
                or probabilities.shape[-1] != len(decoder.character)
                or not np.isfinite(probabilities).all()
                or probabilities.min() < 0 or probabilities.max() > 1
                or not np.allclose(probabilities.sum(-1), 1, atol=1e-4)):
            raise ValueError('Invalid CTC probability output')
        texts, scores = decoder([probabilities])
        results.append(dict(id=row['id'], prediction=texts[0],
                            uncalibrated_score=float(scores[0]),
                            seconds=time.monotonic() - begin,
                            sha256=row['sha256'], tensor_shape=list(tensor.shape)))
        print(json.dumps(dict(id=row['id'], done=len(results), total=len(rows))), flush=True)
    result = dict(protocol_sha256=hashlib.sha256(protocol_bytes).hexdigest(),
                  source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  paddle_version=paddle.__version__, device='cpu', threads=4,
                  seconds=time.monotonic() - started,
                  self_checks=['CTC-repeat/blank', 'dictionary/space', 'BGR/shape/range',
                               'finite-probabilities', 'all-input-checksums'],
                  promotion_allowed=False, predictions=results)
    partial = root / 'result.json.partial'
    partial.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    partial.replace(root / 'result.json')


if __name__ == '__main__':
    main()
