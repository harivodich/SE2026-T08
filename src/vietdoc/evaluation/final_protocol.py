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
FINAL_VERSION = 'vietdoc.frozen-final-controls.v1'
QUALITY_METRICS = ('raw_schema_validity', 'present_scalar_em', 'total_em',
                   'matched_cell_accuracy', 'exact_row_accuracy')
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


def verify_final(root, protocol_path, *, protocol_sha256, freeze_path, freeze_sha256):
    """Verify frozen controls and custody before final inference or scoring.

    The caller supplies the separately approved freeze digest. A matching JSON
    file is not proof of a human signature; actor/reference attribution is kept.
    """
    from collections import Counter
    from vietdoc.data import holdout_packet

    receipt = verify(root, protocol_path, protocol_sha256=protocol_sha256)
    root = Path(root).resolve(strict=True)
    _sha256(freeze_sha256, 'freeze')
    frozen, _ = json_snapshot(freeze_path, freeze_sha256)
    require(isinstance(frozen, dict) and frozen.get('artifact_version') == FINAL_VERSION
            and frozen.get('protocol_sha256') == receipt['protocol_sha256'], 'final freeze/protocol mismatch')
    decision = frozen.get('decision', {})
    require(isinstance(decision, dict) and decision.get('final_open_permitted') is True
            and all(isinstance(decision.get(k), str) and decision[k].strip()
                    for k in ('actor', 'authority_reference')), 'explicit final-open decision required')
    for key in ('policy', 'custody'):
        _verify_file(root, frozen.get(key), key)
    policy, _ = json_snapshot(root / frozen['policy']['path'], frozen['policy']['sha256'])
    custody, _ = json_snapshot(root / frozen['custody']['path'], frozen['custody']['sha256'])
    required = {f'{kind}/{metric}' for kind in ('receipt', 'invoice') for metric in QUALITY_METRICS}
    minimums = policy.get('minimums', {})
    require(policy.get('status') == 'frozen' and policy.get('final_open_permitted') is True
            and isinstance(minimums, dict) and set(minimums) == required
            and all(type(v) in (int, float) and 0 < v <= 1 for v in minimums.values()),
            'frozen numeric per-type quality policy required')
    manifest_pin = receipt['dataset_manifest']
    manifest, _ = json_snapshot(root / manifest_pin['path'], manifest_pin['sha256'])
    samples = manifest.get('samples')
    require(isinstance(samples, list) and samples and all(isinstance(s, dict)
            and s.get('split') == 'final' for s in samples), 'final-only membership required')
    ids = [s.get('sample_id') for s in samples]
    require(all(isinstance(s, str) and s for s in ids) and len(set(ids)) == len(ids),
            'invalid or duplicate final membership')
    clean = [s for s in samples if s.get('quality') == 'clean']
    counts = dict(Counter(s['document_type'] for s in clean))
    population = policy.get('population', {})
    require(set(counts) == {'receipt', 'invoice'} and len(clean) == population.get('base_documents')
            and len({s.get('base_id') for s in clean}) == len(clean), 'final base population mismatch')
    if 'bases_per_type' in population:
        require(all(n == population['bases_per_type'] for n in counts.values()), 'final type support mismatch')
    provenance = frozen.get('prediction_provenance', {})
    require(isinstance(provenance, dict) and set(provenance) == set(receipt['candidates']),
            'frozen prediction candidate inventory mismatch')
    for name, expected in provenance.items():
        roles = receipt['candidates'][name]
        require(isinstance(expected, dict) and expected.get('output_semantics') ==
                'serving-raw-schema-and-evidence.v1', f'{name}: serving output semantics required')
        require(expected.get('config_file_sha256') in {p['sha256'] for p in roles['config']},
                f'{name}: frozen config pin mismatch')
        model_pins = {p['sha256'] for p in roles['model']}
        require(expected.get('snapshot_manifest_sha256') in model_pins
                and 'run_manifest_sha256' in expected
                and (expected['run_manifest_sha256'] is None or expected['run_manifest_sha256'] in model_pins),
                f'{name}: frozen model/adapter pins mismatch')
    require(custody.get('artifact_version') == holdout_packet.VERSION and custody.get('purpose') == 'holdout',
            'final requires a holdout custody transfer')
    actual_counts, _, actual_files = holdout_packet._inventory(root, 'holdout')
    require(actual_counts == custody.get('counts') and actual_files == custody.get('files'),
            'final custody bytes or counts changed')
    require(custody['files'].get(manifest_pin['path'], {}).get('sha256') == manifest_pin['sha256'],
            'final custody/manifest pin mismatch')
    return dict(receipt, final_inputs_verified=True, freeze_sha256=freeze_sha256,
                frozen_controls=frozen, decision=decision)


def evaluate_final(root, protocol_path, *, protocol_sha256, freeze_path, freeze_sha256,
                   prediction_paths, prediction_sha256, diagnostics_paths=None):
    """Score the frozen final set without granting quality acceptance or tuning."""
    receipt = verify_final(root, protocol_path, protocol_sha256=protocol_sha256,
                           freeze_path=freeze_path, freeze_sha256=freeze_sha256)
    require(prediction_paths.keys() == receipt['candidates'].keys()
            and prediction_sha256.keys() == prediction_paths.keys(), 'final prediction inventory mismatch')
    for name, path in prediction_paths.items():
        artifact, _ = json_snapshot(path, prediction_sha256[name])
        require(all(artifact.get(k) == v for k, v in
                    receipt['frozen_controls']['prediction_provenance'][name].items()),
                f'{name}: final prediction provenance mismatch')
    bundle = evaluate_files(root, Path(root) / receipt['dataset_manifest']['path'], prediction_paths,
        manifest_sha256=receipt['dataset_manifest']['sha256'], prediction_sha256=prediction_sha256,
        final_only=True, diagnostics_paths=diagnostics_paths,
        expected_schema_sha256=receipt['schema']['sha256'],
        expected_evaluator_sha256=receipt['evaluator_source_sha256'])
    bundle['freeze_record']['final_protocol'] = dict(protocol_sha256=protocol_sha256,
        freeze_sha256=freeze_sha256, policy_sha256=receipt['frozen_controls']['policy']['sha256'],
        custody_sha256=receipt['frozen_controls']['custody']['sha256'], selection='final',
        scope='Frozen-set scoring; quality thresholds and release acceptance remain separate')
    bundle['freeze_record']['status'] = 'scored_frozen_final'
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
