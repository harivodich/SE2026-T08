"""Prepare and verify a local custody packet for independent holdout QA."""
import argparse
from collections import Counter
import hashlib
from importlib.metadata import version
from pathlib import Path
import platform
import re
import shutil
import stat
import tempfile
import zipfile

from jsonschema import Draft202012Validator

from . import exposure
from .generator.rendering import raw
from .manifest import ASSETS, asset_path, encoded, read_json, require, sha
from .pilot_packet import SCHEMA, _check_pdf_pixels, _check_quads, _extract_archive, _no_links, _png_pixels, _safe_names
from .splits import assert_disjoint, require_clean_representatives
from .validation import leaves

VERSION = 'vietdoc.holdout-custody-packet.v1'
MANIFEST = 'dataset/manifest.json'
ARCHIVE = 'holdout.zip'
LEDGER_PINS_102 = {
    'a96bc9082e474ece901b470a7bf2eb4b5a65773d9947cbe6bb8151ed9d9cc8a5',  # D12
    '02c4173da3d534627590ec6e9a5256107089806f9baa4bd4adff88139b2dc9cb',  # fixtures
    'c13fa94ae39e7f4d3a940b5bd1366620ca81747adacc5ae2a42449211c46b340',  # D22
    'a774410ab0e151fe062c5530cf94b2528be030bcd97064c48d0b90b451cafd8a',  # pilot
}


def _file(root, name):
    _safe_names([name])
    _no_links(root / name)
    return asset_path(root, name)


def _read(root, name):
    return read_json(_file(root, name))


def _file_sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _qa_sample(root, sample, schema):
    assets = sample['assets']
    require(set(assets) == set(ASSETS), 'missing or unknown sample asset')
    paths = {}
    for kind, pin in assets.items():
        name = 'dataset/' + pin['path']
        path = _file(root, name)
        require(_file_sha(path) == pin['sha256'], f'sample asset hash mismatch: {name}')
        paths[kind] = path
    kind = sample['document_type']
    require(sample.get('schema_id') == schema['$id'], 'sample schema ID mismatch')
    gold = read_json(paths['gold.json'])
    validator = Draft202012Validator({'$ref': f'#/$defs/{kind.title()}', '$defs': schema['$defs']})
    require(validator.is_valid(gold), 'business schema/type mismatch')
    require(type(sample['row_count']) is int and sample['row_count'] == len(gold['items']), 'row count mismatch')
    values, labels = leaves(gold), read_json(paths['labels.json'])
    require(isinstance(labels, dict) and labels.keys() == values.keys(), 'label pointer coverage mismatch')
    statuses = Counter()
    for pointer, value in values.items():
        label = labels[pointer]
        require(isinstance(label, dict) and label.keys() == {'status', 'raw', 'reason'}
                and label['status'] in ('present', 'absent', 'obscured', 'unlabeled')
                and (label['status'] == 'present') == (value is not None)
                and label['raw'] == raw(pointer.rsplit('/', 1)[-1], value), f'label status/raw mismatch: {pointer}')
        reason = label['reason']
        require(reason is None if value is not None else isinstance(reason, str) and reason.strip(),
                f'label reason mismatch: {pointer}')
        statuses[label['status']] += 1
    require(statuses == sample['label_statuses'], 'label status counts mismatch')
    size, pixels = _png_pixels(root / 'dataset', sample)
    _check_pdf_pixels(paths['pdf'].read_bytes(), size, pixels)
    geometry = read_json(paths['regions.json'])
    require(geometry.get('page') == 0 and size == (geometry.get('width'), geometry.get('height'))
            and geometry.get('origin') == 'top-left' and geometry.get('units') == 'pixels',
            'geometry dimensions/page mismatch')
    _check_quads(geometry)
    regions = geometry['regions']
    require(all(r.get('page') == 0 and isinstance(r.get('text'), str) and r['text'].strip()
                and (r.get('pointer') is None or r.get('pointer') in labels
                     and labels[r['pointer']]['status'] == 'present') for r in regions), 'invalid region evidence')
    require({r.get('pointer') for r in regions} - {None} ==
            {pointer for pointer, label in labels.items() if label['status'] == 'present'},
            'present fields must have region evidence')
    require(paths['txt'].read_bytes() == ''.join(r['text'] + '\n' for r in regions).encode('utf-8'),
            'transcript drift')
    return list(paths.values())


def _inventory(root, purpose):
    manifest, review, schema = (_read(root, name) for name in (MANIFEST, 'review.json', SCHEMA))
    schema_hash = _file_sha(_file(root, SCHEMA))
    require(schema.get('$id') == 'urn:vietdoc:business:v1'
            and manifest.get('schema_sha256') == schema_hash, 'business schema pin mismatch')
    Draft202012Validator.check_schema(schema)
    samples, ledgers = manifest['samples'], review['ledgers']
    require(isinstance(ledgers, dict) and ledgers, 'exposure ledgers required')
    if purpose == 'holdout':
        require(len(ledgers) == 4 and set(ledgers.values()) == LEDGER_PINS_102,
                'issue #102 requires the four pinned exposure ledgers')
    for name, digest in ledgers.items():
        require(_file_sha(_file(root, name)) == digest, f'exposure ledger pin mismatch: {name}')
    require(isinstance(samples, list) and samples and
            {s['split'] for s in samples} == {'final' if purpose == 'holdout' else 'dev'}, 'wrong or empty package split')
    require(len(review['sample_ids']) == len(samples)
            and set(review['sample_ids']) == {s['sample_id'] for s in samples}, 'reviewed membership mismatch')
    require(isinstance(review['source_reference'], str) and review['source_reference'].strip(),
            'source/layout review reference required')
    require({s['document_type'] for s in samples} == {'receipt', 'invoice'}, 'zero support for a document type')
    assert_disjoint(samples)
    require_clean_representatives(samples)
    for key in ('document_type', 'family_id', 'source_group', 'assignment_group', 'source_gold_sha256'):
        by_base = {}
        for sample in samples:
            value = sample.get(key)
            require(isinstance(value, str) and value and by_base.setdefault(sample['base_id'], value) == value,
                    f'base lineage mismatch: {key}')
    layout = _read(root, 'layouts.json')
    leakage = exposure.check([_read(root, name) for name in ledgers], samples, layouts=layout)
    names = [MANIFEST, SCHEMA, 'review.json', 'layouts.json', *ledgers]
    for sample in samples:
        names.extend(path.relative_to(root).as_posix() for path in _qa_sample(root, sample, schema))
    _safe_names(names)
    require(len({s['assets']['png']['sha256'] for s in samples}) == len(samples), 'duplicate PNG samples')
    clean = [s for s in samples if s['quality'] == 'clean']
    require(all(s.get('content_sha256') for s in clean)
            and len({s['content_sha256'] for s in clean}) == len(clean), 'duplicate or missing clean content hash')
    require(len({s['source_gold_sha256'] for s in clean}) == len(clean), 'duplicate clean source gold hash')
    counts = dict(samples=len(samples), bases=len(clean),
                  bases_by_type=dict(Counter(s['document_type'] for s in clean)),
                  bases_by_family=dict(Counter(s['family_id'] for s in clean)),
                  quality=dict(Counter(s['quality'] for s in samples)),
                  rows=dict(Counter(str(s['row_count']) for s in clean)))
    return counts, leakage, {name: dict(size=_file(root, name).stat().st_size, sha256=_file_sha(_file(root, name)))
                             for name in sorted(names)}


def pack(root, output, *, purpose):
    require(purpose in ('holdout', 'rehearsal'), 'unknown custody packet purpose')
    root, output = Path(root).resolve(strict=True), Path(output).absolute()
    _no_links(output)
    require(not output.exists(), 'output already exists')
    counts, leakage, files = _inventory(root, purpose)
    with tempfile.TemporaryDirectory(prefix='holdout-build-', dir=output.parent) as temporary:
        stage = Path(temporary) / 'packet'
        stage.mkdir(mode=0o700)
        archive_path = stage / ARCHIVE
        with zipfile.ZipFile(archive_path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for name in files:
                info = zipfile.ZipInfo(name)
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o600) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                with _file(root, name).open('rb') as source, archive.open(info, 'w', force_zip64=True) as target:
                    shutil.copyfileobj(source, target)
        transfer = dict(artifact_version=VERSION, purpose=purpose, counts=counts, leakage=leakage,
                        archive_sha256=_file_sha(archive_path), archive_size=archive_path.stat().st_size, files=files,
                        scope='QA and custody preparation only; no membership approval or final-open decision',
                        runtime=dict(python=platform.python_version(), pillow=version('Pillow'),
                                     jsonschema=version('jsonschema')),
                        validator_sources={p.relative_to(Path(__file__).parent).as_posix(): sha(p)
                                           for p in sorted(Path(__file__).parent.rglob('*.py'))})
        (stage / 'transfer.json').write_bytes(encoded(transfer))
        transfer_sha = sha(stage / 'transfer.json')
        verify(stage, Path(temporary) / 'receiver', transfer_sha256=transfer_sha)
        require(not output.exists(), 'output already exists')
        stage.rename(output)
    return dict(transfer_sha256=transfer_sha, archive_sha256=transfer['archive_sha256'], counts=counts, purpose=purpose)


def verify(bundle, output, *, transfer_sha256):
    bundle, output = Path(bundle).absolute(), Path(output).absolute()
    _no_links(output)
    require(not output.exists(), 'output already exists')
    transfer_path = _file(bundle, 'transfer.json')
    require(re.fullmatch('[0-9a-f]{64}', transfer_sha256) and sha(transfer_path) == transfer_sha256,
            'transfer SHA-256 pin mismatch')
    transfer = read_json(transfer_path)
    require(sha(transfer_path) == transfer_sha256, 'transfer changed while reading')
    require(transfer.get('artifact_version') == VERSION and transfer.get('purpose') in ('holdout', 'rehearsal'),
            'unsupported custody packet')
    files = transfer['files']
    require(isinstance(files, dict) and files, 'missing custody member inventory')
    _safe_names(files)
    archive_path = _file(bundle, ARCHIVE)
    require(archive_path.stat().st_size == transfer['archive_size'], 'archive size mismatch')
    with tempfile.TemporaryDirectory(prefix='holdout-receive-', dir=output.parent) as temporary:
        stage = Path(temporary)
        _extract_archive(archive_path, transfer['archive_sha256'], files, stage,
                         max_archive_bytes=transfer['archive_size'], max_members=len(files))
        counts, leakage, actual = _inventory(stage, transfer['purpose'])
        require((counts, leakage, actual) == (transfer['counts'], transfer['leakage'], files), 'custody inventory drift')
        require(not output.exists(), 'output already exists')
        stage.rename(output)
    return dict(verified=True, purpose=transfer['purpose'], counts=counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    packing = actions.add_parser('pack')
    packing.add_argument('--root', type=Path, required=True)
    packing.add_argument('--purpose', choices=('holdout', 'rehearsal'), required=True)
    receiving = actions.add_parser('verify')
    receiving.add_argument('--bundle', type=Path, required=True)
    receiving.add_argument('--transfer-sha256', required=True)
    for action in (packing, receiving):
        action.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.action == 'pack':
        result = pack(args.root, args.output, purpose=args.purpose)
    else:
        result = verify(args.bundle, args.output, transfer_sha256=args.transfer_sha256)
    print(encoded(result).decode(), end='')


if __name__ == '__main__':
    main()
