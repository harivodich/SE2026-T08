"""D3.2 offline comparison, traceable correctness export and freeze preparation."""
from collections import Counter, defaultdict
import hashlib
import json
import struct
import re
from pathlib import Path

from vietdoc.data.manifest import asset_path, read_json, require, sample_id, sha
from . import scalar_ocr
from .policy import FIELDS, VERSION as NORMALIZATION_VERSION
from .tables import POLICY, cell, evaluate_table, table_metrics
from .evidence import evaluate_evidence, evidence_metrics

VERSION = 'd3.2.v4'
CALIBRATION_PROTOCOL = 'd32-correctness-v1-proposed'
PINS = ('dataset_manifest_sha256', 'dataset_version', 'preprocess_version',
        'normalizer_version', 'ocr_version', 'schema_version')


def load_bundle(root, manifest_path, *, gold_mode='renderer', manifest_sha256=None,
                dev_only=False, final_only=False):
    manifest, samples, pins, validation = scalar_ocr.load_bundle(
        root, manifest_path, gold_mode=gold_mode, manifest_sha256=manifest_sha256,
        dev_only=dev_only, final_only=final_only)
    base = Path(manifest_path).parent if manifest['version'] in {
        'd2.1.v1', 'd2.2.v1', 'vietdoc.holdout-source.v1', 'vietdoc.holdout-source.v2'} else Path(root)
    for sample, entry in zip(samples, manifest['samples']):
        for key in ('family_id', 'quality', 'split', 'dev_partition', 'base_id', 'row_count'):
            sample[key] = entry.get(key)
        image = entry['assets'].get('png', {})
        sample['canonical_sha256'] = image.get('sha256')
        if image:
            image_path = asset_path(base, image['path'])
            require(sha(image_path) == image['sha256'], f'hash mismatch: {sample["sample_id"]}/png')
            with image_path.open('rb') as stream:
                header = stream.read(24)
            require(header[:8] == b'\x89PNG\r\n\x1a\n' and header[12:16] == b'IHDR', 'unsupported canonical PNG header')
            sample['canonical_dimensions'] = struct.unpack('>II', header[16:24])
            pins.append(dict(sample_id=sample['sample_id'], asset='png', **image))
        asset = entry['assets'].get('regions.json')
        if asset:
            path = asset_path(base, asset['path'])
            require(sha(path) == asset['sha256'], f'hash mismatch: {sample["sample_id"]}/regions.json')
            sample['regions'] = read_json(path)
            pins.append(dict(sample_id=sample['sample_id'], asset='regions.json', **asset))
    return manifest, samples, pins, validation


def load_gold(root, manifest_path, *, gold_mode='renderer'):
    return load_bundle(root, manifest_path, gold_mode=gold_mode)[:3]


def source_hash():
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob('*.py')):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def calibration_label(sample, artifact, entry, outcome, *, source_sha256=None):
    reasons = []
    if sample.get('split') != 'dev' or sample.get('dev_partition') != 'dev-calibration':
        reasons.append('not_dev_calibration')
    if artifact.get('calibration_protocol_version') != CALIBRATION_PROTOCOL:
        reasons.append('protocol_not_pinned')
    if any(not isinstance(artifact.get(k), str) or not artifact[k] for k in PINS):
        reasons.append('versions_not_pinned')
    if entry['status'] in ('unlabeled', 'obscured'):
        reasons.append(entry['status'])
    if outcome != 'ok':
        reasons.append('prediction_' + outcome)
    if entry['ambiguous']:
        reasons.append('ambiguous_row_identity')
    if not entry['available'] or entry['prediction'] is None or (isinstance(entry['prediction'], str) and not entry['prediction'].strip()):
        reasons.append('no_candidate')
    return dict(sample_id=sample['sample_id'], field=entry['field'],
                prediction_field=entry.get('prediction_field', entry['field']),
                candidate_version=artifact['model_version'], candidate_value=entry['prediction'],
                gold=entry['gold'], status=entry['status'], correctness=int(entry['correct']) if entry['correct'] is not None else None,
                eligible=not reasons, exclusion_reasons=reasons, outcome=outcome,
                split=sample.get('split'), dev_partition=sample.get('dev_partition'),
                protocol_version=CALIBRATION_PROTOCOL, evaluator_version=VERSION,
                policy_version=POLICY['version'], normalization_policy_version=NORMALIZATION_VERSION,
                versions={k: artifact.get(k) for k in PINS},
                evaluator_source_sha256=source_sha256 or source_hash())


def evaluate(samples, artifact, *, source_sha256=None):
    source_sha256 = source_sha256 or source_hash()
    report = scalar_ocr.evaluate(samples, artifact)
    report.update(evaluator_version=VERSION, table_evidence_policy=POLICY,
                  calibration_protocol=dict(version=CALIBRATION_PROTOCOL, status='proposed; consumer/Lead confirmation required; no fitting'))
    records = defaultdict(list)
    for r in artifact['predictions']:
        records[r['sample_id']].append(r)
    table_counts, evidence_counts, slices = Counter(), Counter(), defaultdict(list)
    details, labels = [], []
    for sample, outcome in zip(samples, report['samples']):
        sid = sample['sample_id']
        record = records[sid][0] if outcome['outcome'] == 'ok' else {}
        payload = record.get('payload', {})
        table = evaluate_table(sample, payload)
        evidence = evaluate_evidence(sample, record, table)
        table_counts.update(table['counts'])
        evidence_counts.update(evidence['counts'])
        details.append(dict(sample_id=sid, outcome=outcome['outcome'], table=table, evidence=evidence))
        for m in table['matches']:
            if m['ambiguous']:
                report['errors'].append(dict(sample_id=sid, category='ambiguous_row_matching',
                    gold_row=m['gold'], prediction_row=m['prediction'], features=m['features'],
                    gold=sample['gold']['items'][m['gold']], prediction=payload['items'][m['prediction']]))
        for error in table['errors']:
            report['errors'].append(dict(sample_id=sid, document_type=sample['document_type'],
                                         outcome=outcome['outcome'], **error))
        for e in evidence['details']:
            if not e['available'] or not e['text_correct'] or len(e['region_matches']) != len(e['gold']):
                report['errors'].append(dict(sample_id=sid, category='evidence_unavailable_or_mismatch', **e))
        entries = table['cells'] + [cell(sample, '/' + f, f, sample['gold'].get(f), payload.get(f),
                                        outcome['outcome'] == 'ok') for f in FIELDS[sample['document_type']]]
        labels.extend(calibration_label(sample, artifact, e, outcome['outcome'],
                                        source_sha256=source_sha256) for e in entries)
        for j in table.get('unmatched_prediction', []):
            for f, value in payload['items'][j].items():
                e = dict(field=f'/items/extra-{j}/{f}', prediction_field=f'/items/{j}/{f}', gold=None,
                         prediction=value, status='unlabeled', correct=None, available=True, ambiguous=True)
                labels.append(calibration_label(sample, artifact, e, outcome['outcome'], source_sha256=source_sha256))
        keys = [('type', sample['document_type']), ('family', sample.get('family_id') or 'unknown'),
                ('quality', sample.get('quality') or 'unknown'),
                ('split', sample.get('split') or 'unspecified'),
                ('dev_partition', sample.get('dev_partition') or 'unpartitioned'),
                ('missing', 'has_absent' if any(v.get('status') == 'absent' for v in sample['labels'].values()) else 'no_absent'),
                ('table', 'unlabeled' if 'items' not in sample['gold'] else str(len(sample['gold']['items'])))]
        for axis, value in keys:
            slices[axis + '/' + value].append(sample)
    report['tables'] = table_metrics(table_counts)
    report['evidence'] = evidence_metrics(evidence_counts)
    report['evidence_exclusions'] = [d['evidence']['exclusion'] for d in details
                                     if 'exclusion' in d['evidence']]
    report['table_evidence_samples'] = details
    report['correctness_labels'] = labels
    split_counts = dict(Counter(s.get('split') or 'unspecified' for s in samples))
    report['population'] = dict(split_counts=split_counts,
        dev_partition_counts=dict(Counter(s.get('dev_partition') or 'unpartitioned' for s in samples)),
        mixed_splits=len(split_counts) > 1,
        note='All supplied manifest IDs are scored; mixed splits are not a dev/final headline or authorization to open holdout.')
    report['calibration_coverage'] = dict(records=len(labels), eligible=sum(e['eligible'] for e in labels),
        exclusions=dict(Counter(r for e in labels for r in e['exclusion_reasons'])))
    report['slices'] = {}
    for key, subset in sorted(slices.items()):
        # D3.1 per-slice metrics reuse the exact scalar/OCR implementation.
        ids = {s['sample_id'] for s in subset}
        scalar = scalar_ocr.evaluate(subset, dict(artifact, predictions=[r for r in artifact['predictions'] if r['sample_id'] in ids]))
        tc, ec = Counter(), Counter()
        for d in details:
            if d['sample_id'] in ids:
                tc.update(d['table']['counts'])
                ec.update(d['evidence']['counts'])
        report['slices'][key] = dict(samples=len(subset), accounting=scalar['accounting'],
            scalar=scalar['scalar']['all'], ocr=scalar['ocr']['all'], tables=table_metrics(tc), evidence=evidence_metrics(ec))
    return report


def compare(artifacts, *, extra_pins=()):
    """Missing pins are mismatches, never inferred equality from two nulls."""
    missing = [c for c in ('B0', 'M0', 'M1') if c not in artifacts]
    problems = []
    for pin in (*PINS, *extra_pins):
        values = {name: a.get(pin) for name, a in artifacts.items()}
        if any(not isinstance(v, str) or not v for v in values.values()) or len({v for v in values.values() if isinstance(v, str)}) > 1:
            problems.append(dict(pin=pin, values=values))
    return dict(fair=not missing and not problems, missing_candidates=missing, mismatches=problems,
                evaluator_version=VERSION, policy_version=POLICY['version'],
                note='Same evaluator and policy used for all supplied candidates; no full comparison unless all pins and B0/M0/M1 present.')


def evaluate_files(root, manifest_path, prediction_paths, *, gold_mode='renderer', diagnostics_paths=None,
                   manifest_sha256=None, prediction_sha256=None, dev_only=False, final_only=False,
                   expected_schema_sha256=None, expected_evaluator_sha256=None):
    pinned = manifest_sha256 is not None
    require(not final_only or (pinned and not dev_only),
            'final evaluation requires a manifest pin and exclusive final selection')
    if pinned or prediction_sha256 is not None or dev_only or final_only:
        require(pinned and prediction_sha256 is not None and prediction_paths
                and prediction_sha256.keys() == prediction_paths.keys(),
                'pinned evaluation requires a manifest SHA-256 and one SHA-256 per candidate')
        require(all(isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value)
                    for value in (manifest_sha256, *prediction_sha256.values())), 'invalid SHA-256 pin')
    manifest, samples, pins, validation = load_bundle(
        root, manifest_path, gold_mode=gold_mode, manifest_sha256=manifest_sha256,
        dev_only=dev_only, final_only=final_only)
    artifacts, reports = {}, {}
    prediction_hashes, companions = {}, {}
    gold_ids = {s['sample_id'] for s in samples}
    manifest_hash = validation['manifest_sha256']
    evaluator_hash = source_hash()
    if expected_schema_sha256 is not None:
        require(validation.get('schema_sha256') == expected_schema_sha256,
                'evaluation schema does not match the protocol pin')
    if expected_evaluator_sha256 is not None:
        require(evaluator_hash == expected_evaluator_sha256,
                'evaluation source does not match the protocol pin')
    diagnostics_paths = diagnostics_paths or {}
    require(set(diagnostics_paths) <= set(prediction_paths), 'diagnostics candidate has no predictions')
    for name, path in prediction_paths.items():
        require(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_-]+', name), 'unsafe candidate name')
        artifact, digest = scalar_ocr.json_snapshot(path, prediction_sha256[name] if pinned else None)
        json.dumps(artifact, allow_nan=False)
        require(isinstance(artifact, dict), 'prediction artifact must be an object')
        require(artifact.get('dataset_manifest_sha256') == manifest_hash, 'prediction dataset pin mismatch')
        if artifact.get('dataset_version') is not None:
            require(artifact['dataset_version'] == scalar_ocr.dataset_version(manifest), 'dataset version mismatch')
        if pinned:
            if 'candidate' in artifact:
                require(artifact['candidate'] == name, f'{name}: prediction candidate name mismatch')
            if 'schema_sha256' in artifact:
                require(validation.get('schema_sha256') is not None
                        and artifact['schema_sha256'] == validation['schema_sha256'], 'prediction schema hash mismatch')
            require(artifact.get('artifact_version') == scalar_ocr.ARTIFACT_VERSION
                    and isinstance(artifact.get('predictions'), list), 'invalid prediction envelope')
            for key in ('model_version', 'normalizer_version', 'ocr_version'):
                require(isinstance(artifact.get(key), str) and artifact[key].strip(),
                        f'{name}: {key} required')
            for key in ('ocr_index_sha256', 'ocr_inputs_sha256'):
                if key in artifact:
                    require(isinstance(artifact[key], str) and re.fullmatch(r'[0-9a-f]{64}', artifact[key]),
                            f'{name}: invalid {key}')
            for record in artifact['predictions']:
                require(isinstance(record, dict) and sample_id(record.get('sample_id')) in gold_ids,
                        f'{name}: prediction ID outside evaluation population')
        artifacts[name] = artifact
        prediction_hashes[name] = digest
        if name in diagnostics_paths:
            from .diagnostics import load
            companions[name] = load(diagnostics_paths[name], artifact, digest, gold_ids)

    for name, artifact in artifacts.items():
        digest = prediction_hashes[name]
        reports[name] = evaluate(samples, artifact, source_sha256=evaluator_hash)
        if name in companions:
            reports[name]['ocr_diagnostics'] = companions[name]
        reports[name]['inputs'] = dict(manifest_sha256=manifest_hash, dataset_version=scalar_ocr.dataset_version(manifest),
            manifest_format_version=manifest['version'],
            predictions_sha256=digest, assets=pins, evaluator_source_sha256=evaluator_hash,
            manifest_helpers_sha256=sha(Path(__file__).parents[1] / 'data/manifest.py'),
            prediction_metadata={k: v for k, v in artifact.items() if k != 'predictions'},
            gold_validation=validation)
        if name in diagnostics_paths:
            reports[name]['inputs']['diagnostics_sha256'] = reports[name]['ocr_diagnostics']['companion_sha256']
        for label in reports[name]['correctness_labels']:
            label.update(candidate=name, predictions_sha256=digest, manifest_sha256=manifest_hash,
                         dataset_version=scalar_ocr.dataset_version(manifest), manifest_format_version=manifest['version'])
    freeze = dict(status='prepared_not_frozen', decision=None, evaluator_version=VERSION,
                  evaluator_source_sha256=evaluator_hash, policy=POLICY, gold_validation=validation,
                  normalization_policy=scalar_ocr.POLICY, calibration_protocol=CALIBRATION_PROTOCOL,
                  manifest_sha256=manifest_hash, dataset_version=scalar_ocr.dataset_version(manifest),
                  manifest_format_version=manifest['version'],
                  candidates=prediction_hashes,
                  diagnostics={k: companion['companion_sha256'] for k, companion in companions.items()},
                  review_required=['AI-1 evidence geometry/association', 'AI-2 matching/normalization/calibration', 'Lead metrics/splits/freeze decision'],
                  changes='Metric definition changes require evaluator/policy version bump and all candidates rescored.')
    extra_pins = ()
    if pinned:
        freeze['evaluation_population'] = dict(selection='final' if final_only else 'dev' if dev_only else 'manifest',
                                              sample_ids=sorted(gold_ids))
        extra_pins = tuple(key for key in ('schema_sha256', 'ocr_index_sha256', 'ocr_inputs_sha256')
                           if any(key in artifact for artifact in artifacts.values()))
    return dict(comparison=compare(artifacts, extra_pins=extra_pins), reports=reports, freeze_record=freeze)


def write_bundle(bundle, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    def write(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8', newline='\n')
    write(output / 'comparison.json', bundle['comparison'])
    write(output / 'freeze-record.json', bundle['freeze_record'])
    for name, report in bundle['reports'].items():
        folder = output / name
        folder.mkdir()
        write(folder / 'report.json', report)
        summary = ['# VietDoc D3.2 table/evidence evaluation', '',
                   'Fixture candidates are test inputs; interpret measured coverage with their declared purpose.', '']
        table_keys = ('matched_cell_accuracy', 'e2e_cell_accuracy', 'exact_row_accuracy')
        evidence_keys = [key for key in report['evidence'] if key != 'counts']
        for group, label, keys in (('tables', 'Table', table_keys), ('evidence', 'Evidence', evidence_keys)):
            metrics = report[group]
            summary += [f'| {label} metric | Numerator | Denominator | Value |',
                        '| --- | --- | --- | --- |']
            for key in keys:
                metric = metrics[key]
                value = 'N/A' if metric['value'] is None else metric['value']
                summary.append(f"| {key} | {metric['numerator']} | {metric['denominator']} | {value} |")
            summary += ['', f'{label} counts: ' + json.dumps(metrics['counts'], ensure_ascii=False), '']
        summary += [
                    'Calibration: ' + json.dumps(report['calibration_coverage'], ensure_ascii=False), '',
                    scalar_ocr.markdown(report).replace('# VietDoc D3.1 offline evaluation', '## Scalar/OCR and complete report', 1)]
        (folder / 'report.md').write_text('\n'.join(summary), encoding='utf-8', newline='\n')
        (folder / 'correctness-labels.jsonl').write_text(''.join(json.dumps(e, ensure_ascii=False, allow_nan=False)+'\n'
            for e in report['correctness_labels']), encoding='utf-8', newline='\n')
        write(folder / 'errors.json', report['errors'])
