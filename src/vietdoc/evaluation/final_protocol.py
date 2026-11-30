"""Preflight the file pins for an offline final evaluation."""
import argparse
import hashlib
from pathlib import Path
import re
import stat

from vietdoc.data.manifest import encoded, require
from .extended import evaluate_files, source_hash
from .scalar_ocr import json_snapshot

VERSION = 'vietdoc.final-evaluation-pins.v1'
CANDIDATE_ROLES = ('release', 'config', 'source', 'model', 'ocr')


def _sha256(value, label):
    require(isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value),
            f'{label}: expected a lowercase SHA-256 digest')


def _file_hash(root, relative_path):
    require(isinstance(relative_path, str) and '\\' not in relative_path and ':' not in relative_path,
            'expected a relative artifact path')
    parts = relative_path.split('/')
    require(all(part not in ('', '.', '..') for part in parts), 'expected a relative artifact path')
    path = root
    for part in parts:
        path = path / part
        info = path.lstat()
        require(not stat.S_ISLNK(info.st_mode)
                and not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                f'linked artifact path: {relative_path}')
    require(stat.S_ISREG(info.st_mode), f'expected a regular artifact file: {relative_path}')
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _verify_file(root, pin, label):
    require(isinstance(pin, dict) and pin.keys() == {'path', 'sha256'}, f'{label}: expected a file pin')
    _sha256(pin['sha256'], label)
    require(_file_hash(root, pin['path']) == pin['sha256'], f'{label}: artifact SHA-256 mismatch')


def verify(root, protocol_path, *, protocol_sha256):
    """Return the verified pin inventory for the caller's protocol snapshot."""
    _sha256(protocol_sha256, 'protocol')
    require(stat.S_ISREG(Path(protocol_path).lstat().st_mode), 'expected a regular protocol file')
    protocol, digest = json_snapshot(protocol_path, protocol_sha256)
    require(isinstance(protocol, dict) and protocol.keys() == {
        'artifact_version', 'dataset_manifest', 'schema', 'evaluator_source_sha256', 'candidates'
    } and protocol['artifact_version'] == VERSION, 'unsupported final pin protocol')
    root = Path(root).resolve(strict=True)
    require(root.is_dir(), 'artifact root must be a directory')
    _sha256(protocol['evaluator_source_sha256'], 'evaluator')
    require(source_hash() == protocol['evaluator_source_sha256'], 'evaluator source SHA-256 mismatch')
    for key in ('dataset_manifest', 'schema'):
        _verify_file(root, protocol[key], key)
    candidates = protocol['candidates']
    require(isinstance(candidates, dict) and candidates, 'at least one candidate is required')
    for name, candidate in candidates.items():
        require(re.fullmatch(r'[A-Za-z0-9_-]+', name), 'invalid candidate name')
        require(isinstance(candidate, dict) and candidate.keys() == set(CANDIDATE_ROLES),
                f'{name}: expected release, config, source, model and OCR pins')
        for role in CANDIDATE_ROLES:
            pins = candidate[role]
            label = f'{name}/{role}'
            require(isinstance(pins, list) and pins, f'{label}: expected nonempty file pins')
            for pin in pins:
                _verify_file(root, pin, label)
    return dict(protocol, pins_verified=True, protocol_sha256=digest)


def rehearse(root, protocol_path, *, protocol_sha256, manifest_path, prediction_paths,
             prediction_sha256, manifest_sha256=None, diagnostics_paths=None):
    """Preflight the protocol and score only the dev population it pins."""
    receipt = verify(root, protocol_path, protocol_sha256=protocol_sha256)
    manifest_pin = receipt['dataset_manifest']
    require(Path(manifest_path).resolve() == (Path(root) / manifest_pin['path']).resolve(),
            'evaluation manifest path does not match the protocol pin')
    require(manifest_sha256 in (None, manifest_pin['sha256']),
            'evaluation manifest SHA-256 does not match the protocol pin')
    require(prediction_paths.keys() == receipt['candidates'].keys(),
            'prediction candidates do not match the protocol inventory')
    bundle = evaluate_files(
        root, manifest_path, prediction_paths, manifest_sha256=manifest_pin['sha256'],
        prediction_sha256=prediction_sha256, dev_only=True, diagnostics_paths=diagnostics_paths,
        expected_schema_sha256=receipt['schema']['sha256'],
        expected_evaluator_sha256=receipt['evaluator_source_sha256'],
    )
    bundle['freeze_record']['rehearsal'] = {
        'protocol_sha256': receipt['protocol_sha256'],
        'pins_verified': True,
        'selection': 'dev',
    }
    return bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True, help='directory containing the pinned files')
    parser.add_argument('--protocol', type=Path, required=True)
    parser.add_argument('--protocol-sha256', required=True, help='expected digest received separately')
    args = parser.parse_args()
    try:
        result = verify(args.root, args.protocol, protocol_sha256=args.protocol_sha256)
    except (OSError, ValueError) as error:
        print(encoded(dict(pins_verified=False, error=str(error))).decode(), end='')
        return 1
    print(encoded(result).decode(), end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
