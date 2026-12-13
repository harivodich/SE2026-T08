"""One offline source-margin ablation; no transcription or serving changes."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time

from paddle_recognition_probe import checked_asset


def source_boxes(quad, size):
    if (len(quad) != 4 or any(len(p) != 2 for p in quad)
            or any(not math.isfinite(v) or not 0 <= v <= 1 for p in quad for v in p)):
        raise ValueError('Expected bounded normalized quadrilateral')
    width, height = size
    if width <= 0 or height <= 0:
        raise ValueError('Expected nonempty source image')
    left = math.floor(min(p[0] for p in quad) * width)
    top = math.floor(min(p[1] for p in quad) * height)
    right = math.ceil(max(p[0] for p in quad) * width)
    bottom = math.ceil(max(p[1] for p in quad) * height)
    if not left < right or not top < bottom:
        raise ValueError('Empty source envelope')
    margin = math.ceil(.15 * (bottom - top))
    full = (left - margin, top - margin, right + margin, bottom + margin)
    expanded = (max(0, full[0]), max(0, full[1]), min(width, full[2]), min(height, full[3]))
    return (left, top, right, bottom), expanded, full != expanded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    protocol_bytes = (root / 'margin-protocol.json').read_bytes()
    plan = json.loads(protocol_bytes)
    if plan['promotion_allowed'] is not False or plan['margin_fraction'] != .15:
        raise ValueError('Expected the fixed nonpromotion experiment')
    for spec in plan['pins']:
        checked_asset(root, spec['path'], spec['sha256'])
    sys.path[:0] = [str(root / 'native'), plan['project_source']]
    import cv2
    import numpy as np
    from PIL import Image
    from safetensors.torch import load_file
    import torch
    from viesvtr.infer import decode, preprocess
    from viesvtr.model import VieSVTR
    from vietdoc.pipeline.ocr.neural_runtime import (
        NeuralLineRecognizer, TRANSFORMER_CHECKPOINT_SHA256,
    )

    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0] < 2 * 1024**3:
        raise RuntimeError('Existing GPU lacks available memory; do not change shared jobs')
    cfg = json.loads((root / 'native/config.json').read_text())
    vie = VieSVTR(230, 0, 0, height=64, dims=tuple(cfg['dims']),
                 blocks=tuple(cfg['blocks']), ctx_layers=cfg['ctx_layers'],
                 ctx_heads=cfg['ctx_heads'], ctx_ffn=cfg['ctx_ffn'])
    vie.load_state_dict(load_file(str(root / 'native/viesvtr_v7.safetensors')), strict=True)
    vie.to('cuda').eval()
    model_root = Path(plan['transformer_root'])
    transformer = NeuralLineRecognizer(model_root / 'model.pth',
        checkpoint_sha256=TRANSFORMER_CHECKPOINT_SHA256,
        transformer_config=model_root / 'vgg-transformer.yml')
    records = []
    start = time.monotonic()
    try:
        for photo in plan['photos']:
            path = checked_asset(root, photo['path'], photo['sha256'])
            with Image.open(path) as source:
                pixels = np.asarray(source.convert('RGB'))
            height, width = pixels.shape[:2]
            if [width, height] != photo['size']:
                raise ValueError('Canonical image dimensions changed')
            for row in photo['regions']:
                base, expanded, clipped = source_boxes(row['quad'], (width, height))
                result = dict(id=photo['id'] + ':' + row['id'], clipped=clipped, arms={})
                for name, box in [('envelope', base), ('expanded', expanded)]:
                    if time.monotonic() - start > plan['seconds_budget']:
                        raise TimeoutError('Margin experiment wall limit')
                    left, top, right, bottom = box
                    crop = pixels[top:bottom, left:right].copy()
                    if not crop.size or crop.shape[0] * crop.shape[1] > 4_000_000:
                        raise ValueError('Bounded nonempty crop required')
                    retained = crop[base[1]-top:base[3]-top, base[0]-left:base[2]-left]
                    if not np.array_equal(retained, pixels[base[1]:base[3], base[0]:base[2]]):
                        raise ValueError('Original pixels were altered')
                    rectangle = np.array([[left, top], [right, top], [right, bottom],
                                          [left, bottom]], dtype=np.float32)
                    overlaps = []
                    for peer in photo['peers']:
                        if peer['id'] == row['id']:
                            continue
                        polygon = np.array([[x*width, y*height] for x, y in peer['quad']], dtype=np.float32)
                        area, _ = cv2.intersectConvexConvex(rectangle, polygon)
                        if area > 0:
                            overlaps.append(dict(id=peer['id'], area=float(area)))
                    begin = time.monotonic()
                    with Image.fromarray(crop) as image, torch.inference_mode():
                        # Bypass optional ink trimming/contrast in both arms to isolate margin.
                        value = transformer.api.process_input(image, 32, 32, 512).to('cuda')
                        ids, _ = transformer.api.translate(value, transformer.model, max_seq_length=128)
                        parent = transformer.vocab.decode(ids[0].tolist()).strip()
                        logits = vie(torch.from_numpy(preprocess(image)).to('cuda'))[0].cpu().numpy()
                        text, score = decode(logits)
                    result['arms'][name] = dict(box=list(box), shape=list(crop.shape),
                        pixels_sha256=hashlib.sha256(crop.tobytes()).hexdigest(),
                        original_pixels_retained=True, neighboring_polygons=overlaps,
                        transformer=parent, viesvtr=text, uncalibrated_score=score,
                        seconds=time.monotonic()-begin)
                records.append(result)
                print(json.dumps(dict(done=len(records), id=result['id'])), flush=True)
    finally:
        transformer.close()
        vie.to('cpu')
    if len(records) != 44:
        raise ValueError('Expected all 44 fixed regions')
    output = dict(protocol_sha256=hashlib.sha256(protocol_bytes).hexdigest(),
                  source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  seconds=time.monotonic()-start, predictions=records, promotion_allowed=False)
    partial = root / 'margin-result.json.partial'
    partial.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf-8')
    partial.replace(root / 'margin-result.json')


if __name__ == '__main__':
    main()
