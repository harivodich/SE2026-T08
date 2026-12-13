"""Bounded, offline VieSVTR adaptation experiment; never promotes a release.

Requires the controller's pinned local bundle. Labels stay immutable; diagnostic
screening groups do not establish independent original receipts.
"""
import argparse
import hashlib
import json
import random
import sys
import time
import unicodedata
from pathlib import Path


PREFIX = ('stem', 'stage1', 'down1', 'stage2', 'down2', 'stage3', 'collapse')
WEIGHTS_SHA = '66d9a747afe9bfb9749940e4e1001d10d82f0c735b3c3277df5b5788b2d8bb78'
ONNX_SHA = 'da8dc9cac938472d97373e7eb88768e7e4e98300c4c4687c3766fbcb29d36b5e'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    partial = path.with_suffix(path.suffix + '.partial')
    partial.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    partial.replace(path)


def asset(root, relative, expected):
    path = (root / relative).resolve()
    require(path.is_relative_to(root.resolve()), 'Asset path escapes dataset')
    require(sha(path) == expected, 'Asset checksum mismatch')
    return path


def encode_target(text, charset, timesteps):
    require(isinstance(text, str) and bool(text.strip()), 'Empty target')
    require(not any(ord(c) < 32 for c in text), 'Control character in target')
    require(not charset.oov(text), 'Target contains unsupported characters')
    ids = charset.encode(text)
    require(len(ids) == len(text) and all(i > 0 for i in ids), 'Lossy target encoding')
    repeats = sum(a == b for a, b in zip(ids, ids[1:]))
    require(timesteps >= len(ids) + repeats, 'Impossible CTC alignment')
    return ids


def self_checks(charset):
    a = charset.c2i['A']
    require(charset.ctc_greedy([a, a, 0, a]) == [a, a], 'CTC collapse contract')
    require(encode_target('AA', charset, 3) == [a, a], 'Adjacent repeats')
    for text, length in [('AA', 2), ('', 8), ('A\n', 8), ('🙂', 8)]:
        try:
            encode_target(text, charset, length)
        except ValueError:
            pass
        else:
            raise AssertionError('Accepted invalid CTC target')
    return 6


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--stage', choices=('preflight', 'train', 'evaluate'), required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    sys.path[:0] = [str(root / 'deps'), str(root), str(root.parent / 'source/src')]
    import numpy as np
    import torch
    from PIL import Image, ImageDraw
    from safetensors.torch import load_file, save_file
    from viesvtr.charset import Charset
    from viesvtr.infer import decode, preprocess
    from viesvtr.model import VieSVTR
    from vietdoc.evaluation.scalar_ocr import edits

    plan = read(root / 'protocol.json')
    require(plan['steps'] == 200 and plan['promotion_allowed'] is False, 'Bounded research only')
    torch.set_num_threads(4)
    torch.manual_seed(plan['seed'])
    torch.cuda.manual_seed_all(plan['seed'])
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cudnn.benchmark = False
    require(torch.cuda.is_available(), 'Existing CUDA device required; no driver changes')
    require(torch.cuda.mem_get_info()[0] > 3 * 1024**3, 'Insufficient free shared GPU memory')
    charset = Charset()
    checks = self_checks(charset)
    config = read(root / 'weights/config.json')
    require(len(charset) == config['n_class'] == 230 and config['blank'] == 0, 'Vocab/config mismatch')
    require(sha(root / 'weights/viesvtr_v7.safetensors') == WEIGHTS_SHA, 'Parent weight pin')
    require(sha(root / 'model.onnx') == ONNX_SHA, 'ONNX pin')
    model = VieSVTR(230, 0, 0, height=64, dims=tuple(config['dims']),
                   blocks=tuple(config['blocks']), ctx_layers=config['ctx_layers'],
                   ctx_heads=config['ctx_heads'], ctx_ffn=config['ctx_ffn'])
    model.load_state_dict(load_file(str(root / 'weights/viesvtr_v7.safetensors')), strict=True)
    model.to('cuda').eval()
    for name in PREFIX:
        for parameter in getattr(model, name).parameters():
            parameter.requires_grad_(False)
    frozen = {k: v.cpu().clone() for k, v in model.state_dict().items()
              if k.split('.')[0] in PREFIX}
    out = root / 'results'
    out.mkdir(exist_ok=True)

    def prefix(x):
        for name in PREFIX:
            x = getattr(model, name)(x)
        return x.squeeze(2).transpose(1, 2)

    def suffix(x):
        for block in model.ctx:
            x = block(x)
        return model.head(model.norm(x))

    def tensor(path):
        with Image.open(path) as image:
            require(0 < image.width * image.height <= 4_000_000, 'Image size limit')
            value = preprocess(image.convert('RGB'))
        require(value.dtype == np.float32 and value.shape[:3] == (1, 3, 64)
                and 32 <= value.shape[-1] <= 1600 and np.isfinite(value).all()
                and value.min() >= -1 and value.max() <= 1, 'Native tensor contract')
        return torch.from_numpy(value).to('cuda')

    def row(r, base, kind):
        return dict(id=kind + ':' + str(r['id']), text=r['text'],
                    path=str(asset(base, r['crop'], r['crop_sha256'])),
                    crop_sha256=r['crop_sha256'], kind=kind,
                    group=str(r.get('group', r.get('document', ''))),
                    category=r.get('category', kind), image_sha256=r.get('image_sha256'))

    new = [dict(id=r['id'], text=r['target'], kind='bill', group=r['screening_group'],
                family=r['family'], usage=r['usage'], category='item-name',
                path=str(asset(root, r['crop_path'], r['crop_sha256'])),
                crop_sha256=r['crop_sha256'], source_sha256=r['source_sha256'])
           for r in plan['records']]
    train = [r for r in new if r['usage'] == 'train']
    valid = [r for r in new if r['usage'] == 'diagnostic-dev']
    require(len(train) == 162 and len(valid) == 40, 'Frozen diagnostic split mismatch')
    for key in ('family', 'group', 'source_sha256', 'crop_sha256'):
        require(not {r[key] for r in train} & {r[key] for r in valid}, 'Diagnostic split overlap')
    words = root.parent / 'ocr-improvement-20261204'
    replay_manifest = read(words / 'vintext-train-80/crop-manifest.json')
    eval_manifest = read(words / 'vintext-eval-24/crop-manifest.json')
    replay_source = [r for r in replay_manifest['records'] if r['usage'] == 'train']
    word_source = [r for r in eval_manifest['records'] if r['usage'] == 'selection']
    require(len(replay_source) == 560 and len(word_source) == 112, 'VinText split counts')
    require(not {r['image_sha256'] for r in replay_source}
            & {r['image_sha256'] for r in eval_manifest['records']}, 'Replay/eval source overlap')
    replay = [row(r, words / 'vintext-train-80', 'vintext-train') for r in replay_source]
    word_dev = [row(r, words / 'vintext-eval-24', 'vintext-dev') for r in word_source]
    uit_manifest = read(root / 'uit/pilot-manifest.json')
    uit = [row(r, root / 'uit', 'uit-dev') for r in uit_manifest['records']
           if r['usage'] == 'validation']
    require(len(uit) == 12, 'UIT dev count')
    all_rows = new + replay + word_dev + uit
    require(len({r['id'] for r in all_rows}) == len(all_rows), 'Duplicate row IDs')
    require(not {r['crop_sha256'] for r in train + replay}
            & {r['crop_sha256'] for r in valid + word_dev + uit}, 'Train/eval crop duplication')
    features, targets, excluded = {}, {}, []
    cache_path = out / 'features.safetensors'
    cache_identity = hashlib.sha256(json.dumps(
        [(r['id'], r['crop_sha256'], r['text']) for r in all_rows],
        ensure_ascii=False).encode()).hexdigest()
    if args.stage != 'preflight':
        preflight = read(out / 'preflight.json')
        require(preflight['cache_identity'] == cache_identity
                and preflight['cache_sha256'] == sha(cache_path), 'Stale feature cache')
        features = load_file(str(cache_path))
        require(set(features) == {r['id'] for r in all_rows}, 'Cache row mismatch')
    else:
        with torch.no_grad():
            for index, r in enumerate(all_rows):
                x = tensor(Path(r['path']))
                f = prefix(x)
                features[r['id']] = f.cpu().contiguous()
                if index < 5:
                    torch.testing.assert_close(suffix(f), model(x), atol=1e-5, rtol=1e-5)
                if index % 100 == 0:
                    print(json.dumps(dict(cached_lines=index+1, total=len(all_rows))), flush=True)
        save_file(features, str(cache_path))
    for r in train + replay:
        try:
            targets[r['id']] = encode_target(r['text'], charset, features[r['id']].shape[1])
        except ValueError as error:
            excluded.append(dict(id=r['id'], reason=str(error)))
    require(all(r['id'] in targets for r in train), 'New source target not trainable')
    replay = [r for r in replay if r['id'] in targets]
    require(replay, 'No valid replay targets')

    def predictions(rows):
        model.eval()
        result = {}
        with torch.no_grad():
            for r in rows:
                logits = suffix(features[r['id']].to('cuda'))[0].cpu().numpy()
                require(np.isfinite(logits).all(), 'Nonfinite inference')
                result[r['id']] = decode(logits)[0]
        return result

    def metrics(rows, predicted):
        errors = chars = exact = 0
        for r in rows:
            gold = unicodedata.normalize('NFC', r['text'].strip())
            value = unicodedata.normalize('NFC', predicted[r['id']].strip())
            errors += edits(gold, value)
            chars += len(gold)
            exact += gold == value
        return dict(errors=errors, characters=chars, exact=exact, crops=len(rows),
                    cer=errors / chars, exact_rate=exact / len(rows))

    pools = dict(bill_train=train, bill_diagnostic_dev=valid, uit_dev=uit, word_selection=word_dev)
    if args.stage == 'preflight':
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        session = ort.InferenceSession(str(root / 'model.onnx'), sess_options=options,
                                       providers=['CPUExecutionProvider'])
        parity = []
        with torch.no_grad():
            for r in (train[:3] + valid[:3] + uit[:3] + word_dev[:3]):
                x = tensor(Path(r['path']))
                actual = model(x).cpu().numpy()
                reference = session.run(None, {session.get_inputs()[0].name: x.cpu().numpy()})[0]
                delta = np.abs(actual - reference)
                require(actual.shape == reference.shape and delta.max() <= .001
                        and delta.mean() <= .0001, 'PyTorch/ONNX logits mismatch')
                require(decode(actual[0])[0] == decode(reference[0])[0], 'PyTorch/ONNX text mismatch')
                parity.append(dict(id=r['id'], max_abs=float(delta.max()), mean_abs=float(delta.mean())))
        baseline = {key: predictions(rows) for key, rows in pools.items()}
        baseline_scores = {key: metrics(rows, baseline[key]) for key, rows in pools.items()}
        save(out / 'baseline.json', dict(predictions=baseline, scores=baseline_scores))
        save(out / 'preflight.json', dict(status='passed', protocol_sha256=sha(root / 'protocol.json'),
             script_sha256=sha(Path(__file__)), self_checks=checks, cached_prefix_parity=5,
             native_onnx_parity=parity, eligible_replay=len(replay), excluded=excluded,
             cache_identity=cache_identity, cache_sha256=sha(cache_path),
             dataset_manifest_sha256=sha(words / 'vintext-train-80/crop-manifest.json'),
             device=torch.cuda.get_device_name(), torch=torch.__version__, promotion_allowed=False))
        print(json.dumps(dict(status='preflight-passed', replay=len(replay), scores=baseline_scores)), flush=True)
        return

    preflight = read(out / 'preflight.json')
    require(preflight['protocol_sha256'] == sha(root / 'protocol.json')
            and preflight['script_sha256'] == sha(Path(__file__)), 'Stale preflight')
    baseline = read(out / 'baseline.json')
    require(predictions(valid) == baseline['predictions']['bill_diagnostic_dev'], 'Parent baseline changed')
    if args.stage == 'train':
        require(not (out / 'candidate.safetensors').exists(), 'Never overwrite a candidate')
        params = [p for p in model.parameters() if p.requires_grad]
        before = [p.detach().cpu().clone() for p in params]
        optimizer = torch.optim.AdamW(params, lr=1e-5, weight_decay=.01)
        criterion = torch.nn.CTCLoss(blank=0, reduction='sum', zero_infinity=False)
        rng = random.Random(plan['seed'])
        order = []
        while len(order) < 1600:
            epoch = train.copy()
            rng.shuffle(epoch)
            order.extend(epoch)
        schedule = [[r['id'] for r in order[(step-1)*8:step*8] + rng.sample(replay, 8)]
                    for step in range(1, 201)]
        save(out / 'schedule.json', schedule)
        by_id = {r['id']: r for r in train + replay}
        history = []
        start = time.monotonic()
        torch.cuda.reset_peak_memory_stats()
        for step, ids in enumerate(schedule, 1):
            require(time.monotonic() - start < plan['seconds_budget'], 'Training wall limit exceeded')
            model.train()
            for name in PREFIX:
                getattr(model, name).eval()
            optimizer.zero_grad(set_to_none=True)
            loss_sum = 0
            for identifier in ids:
                logits = suffix(features[identifier].to('cuda'))
                encoded = targets[identifier]
                loss = criterion(logits.log_softmax(-1).transpose(0, 1),
                    torch.tensor(encoded, dtype=torch.long, device='cuda'),
                    torch.tensor([logits.shape[1]], dtype=torch.long),
                    torch.tensor([len(encoded)], dtype=torch.long)) / len(encoded)
                require(bool(torch.isfinite(loss)), 'Nonfinite CTC loss')
                (loss / 16).backward()
                loss_sum += loss.detach().item() / 16
            gradient = torch.nn.utils.clip_grad_norm_(params, 1., error_if_nonfinite=True)
            require(float(gradient) > 0, 'No effective gradient')
            optimizer.step()
            if step == 1:
                require(any(not torch.equal(p.detach().cpu(), old)
                            for p, old in zip(params, before)), 'Parameters did not update')
            if step == 1 or step % 20 == 0:
                record = dict(step=step, loss=loss_sum, grad_norm=float(gradient), seconds=time.monotonic()-start)
                history.append(record)
                print(json.dumps(record), flush=True)
        require(all(torch.equal(v.cpu(), model.state_dict()[k].cpu())
                    for k, v in frozen.items()), 'Frozen CNN/BN changed')
        state = {k: v.detach().cpu().contiguous() for k, v in model.state_dict().items()}
        partial = out / 'candidate.partial'
        save_file(state, str(partial))
        roundtrip = load_file(str(partial))
        require(state.keys() == roundtrip.keys() and all(torch.equal(v, roundtrip[k])
                for k, v in state.items()), 'Checkpoint round-trip mismatch')
        partial.replace(out / 'candidate.safetensors')
        save(out / 'trained.json', dict(status='completed-exploratory-not-promoted', steps=200,
             history=history, seconds=time.monotonic()-start, frozen_prefix_unchanged=True,
             checkpoint_sha256=sha(out / 'candidate.safetensors'),
             max_memory_bytes=torch.cuda.max_memory_allocated(), promotion_allowed=False))
        return

    trained = read(out / 'trained.json')
    require(sha(out / 'candidate.safetensors') == trained['checkpoint_sha256'], 'Candidate changed')
    model.load_state_dict(load_file(str(out / 'candidate.safetensors')), strict=True)
    model.eval()
    candidate = {key: predictions(rows) for key, rows in pools.items()}
    scores = {key: dict(baseline=metrics(rows, baseline['predictions'][key]),
                       candidate=metrics(rows, candidate[key])) for key, rows in pools.items()}
    for category in ('seller', 'address'):
        rows = [r for r in uit if r['category'] == category]
        scores['uit_' + category] = dict(baseline=metrics(rows, baseline['predictions']['uit_dev']),
            candidate=metrics(rows, candidate['uit_dev']))
    save(out / 'evaluation.json', dict(scores=scores, predictions=candidate,
         uncertainty='Descriptive exposed diagnostic splits; no independent receipt lineage or inferential CI',
         checkpoint_sha256=trained['checkpoint_sha256'], promotion_allowed=False))
    # Photo evidence is opened only after the final checkpoint is fixed, never for selection.
    probes = read(root.parent / 'text-observation-probe.json')
    require(len(probes) == 44, 'Photo crop count')
    photos = []
    with torch.no_grad():
        for r in probes:
            p = root.parent / 'text-crops-20261204' / (r['sample'] + '-' + r['block'] + '-warped.png')
            require(sha(p) == r['crops']['warped']['sha256'], 'Photo source crop changed')
            text, score = decode(model(tensor(p))[0].cpu().numpy())
            photos.append(dict(sample=r['sample'], block=r['block'], prediction=text,
                               uncalibrated_score=score, crop_sha256=sha(p)))
        controls = []
        for name in ('white', 'gray', 'black', 'rule', 'diagonal', 'border', 'noise', 'jpeg-rule'):
            value = {'white': 255, 'gray': 235, 'black': 0}.get(name, 255)
            im = Image.new('RGB', (256, 32), (value,)*3)
            d = ImageDraw.Draw(im)
            if name in ('rule', 'jpeg-rule'):
                d.line((0, 16, 255, 16), fill='black', width=2)
            if name == 'diagonal':
                d.line((0, 31, 255, 0), fill='black', width=2)
            if name == 'border':
                d.rectangle((0, 0, 255, 31), outline='black', width=1)
            if name == 'noise':
                im = Image.fromarray(np.random.default_rng(23001870).integers(0, 256, (32, 256, 3), dtype=np.uint8))
            if name == 'jpeg-rule':
                import io
                buf = io.BytesIO()
                im.save(buf, format='JPEG', quality=60)
                buf.seek(0)
                im = Image.open(buf).convert('RGB')
            x = torch.from_numpy(preprocess(im)).to('cuda')
            controls.append(dict(name=name, prediction=decode(model(x)[0].cpu().numpy())[0]))
    save(out / 'two-photo.json', photos)
    save(out / 'negatives.json', controls)
    print(json.dumps(dict(scores=scores, negatives=controls, photos=len(photos), promotion_allowed=False)), flush=True)


if __name__ == '__main__':
    main()
