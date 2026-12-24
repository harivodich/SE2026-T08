"""Fail closed until the Lead's source-bound, frozen V1 quality packet exists.

This verifies the received packet; it never generates scores or grants approval.
Data's original report structure is retained through explicit JSON pointers.
"""
from decimal import Decimal
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import uuid

ROOT = Path(__file__).resolve().parents[2]
METRICS = {'raw_schema_validity', 'present_scalar_em', 'total_em', 'matched_cell_accuracy', 'exact_row_accuracy'}
BROWSER_CHECKS = {'native-upload', 'edit-revision', 'rerun-preserves-head', 'adopt-revision',
                  'history-read-only', 'required-field-blocks-approval', 'approve-export'}
BROWSER_REPORT_KEYS = {'status', 'actual_native_provider', 'candidate_id', 'source_sha', 'jar_sha256',
                       'checks', 'document_id', 'export_id', 'export_sha256'}
# Owner-approved V1 floors; a received packet cannot lower the release contract.
MINIMUMS = {key: Decimal(value) for key, value in dict(raw_schema_validity='0.98',
    present_scalar_em='0.85', total_em='0.95', matched_cell_accuracy='0.85', exact_row_accuracy='0.75').items()}
# One reviewed wire-only maintenance transition; never a configurable source exclusion.
MAINTENANCE_BASELINE = 'ffd064bd44c6e4f5ff81d3e7f67ed69653c0571169aaf6819e0966a89d4be07d'
MAINTENANCE_SERVICE = ('1e62510326b72e365090112bdb797fdc4d69bc8d517c81a8b5d03663e278b77a',
                       'e150898f5acf53755633af398be6247440c650dc8fe9192f630d8f477fe97f42')
MAINTENANCE_VALIDATOR_BASELINE = '076389858e0582badc42fdf95e857d2fa07cbff399009bfae593d83293224c0a'


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate acceptance metadata key')
        result[key] = value
    return result


def read(path):
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError('Acceptance metadata exceeds size limit')
    return json.loads(path.read_text(encoding='utf8'), parse_float=Decimal, object_pairs_hook=unique_object)


def maintenance_report(base, reference):
    if (not isinstance(reference, dict) or set(reference) != {'path', 'sha256'}
            or not isinstance(reference['path'], str) or not isinstance(reference['sha256'], str)
            or re.fullmatch('[0-9a-f]{64}', reference['sha256']) is None):
        raise ValueError('V1_NOT_READY: malformed maintenance evidence reference')
    path = PurePosixPath(reference['path'])
    if path.is_absolute() or any(p in ('.', '..') for p in path.parts) or '\\' in str(path) or ':' in str(path):
        raise ValueError('V1_NOT_READY: unsafe maintenance evidence path')
    local = base.joinpath(*path.parts)
    if (not local.is_file() or not local.resolve().is_relative_to(base.resolve())
            or any(p.is_symlink() or getattr(p.lstat(), 'st_file_attributes', 0) & 0x400
                   for p in (local, *local.parents) if p.is_relative_to(base))
            or hashlib.sha256(local.read_bytes()).hexdigest() != reference['sha256']):
        raise ValueError('V1_NOT_READY: changed or linked maintenance evidence')
    return read(local)


def maintenance_source(packet_path, packet, root, current):
    """Reuse frozen model quality only for the pinned patch plus fresh native evidence."""
    if hashlib.sha256(packet_path.read_bytes()).hexdigest() != MAINTENANCE_BASELINE:
        raise ValueError('V1_NOT_READY: accepted application source changed; historical qualification differs')
    path = packet_path.parent / 'maintenance-20261203.json'
    if not path.is_file():
        raise ValueError('V1_NOT_READY: accepted application source changed; maintenance evidence missing')
    if path.is_symlink() or getattr(path.lstat(), 'st_file_attributes', 0) & 0x400:
        raise ValueError('V1_NOT_READY: linked maintenance certificate')
    certificate = read(path)
    if (set(certificate) != {'version', 'baseline_index_sha256', 'source_files', 'native'}
            or type(certificate['version']) is not int or certificate['version'] != 1
            or certificate['baseline_index_sha256'] != MAINTENANCE_BASELINE
            or certificate['source_files'] != current):
        raise ValueError('V1_NOT_READY: stale or malformed maintenance certificate')
    old = packet['source_files']
    service, validator = 'src/vietdoc/pipeline/service.py', 'scripts/ci/acceptance.py'
    changed = {name for name in set(old) | set(current) if old.get(name) != current.get(name)}
    if (set(old) != set(current) or changed != {service, validator}
            or (old.get(service), current.get(service)) != MAINTENANCE_SERVICE
            or old.get(validator) != MAINTENANCE_VALIDATOR_BASELINE
            or current.get(validator) != hashlib.sha256(Path(__file__).read_bytes()).hexdigest()):
        raise ValueError('V1_NOT_READY: runtime delta is outside the reviewed maintenance patch')
    native = maintenance_report(packet_path.parent, certificate['native'])
    required = {'version', 'status', 'actual_native_provider', 'quality_acceptance', 'candidate_id',
                'jar_sha256', 'release_manifest_sha256', 'candidate_pins', 'source_files', 'cases'}
    if (not isinstance(native, dict) or set(native) != required
            or type(native['version']) is not int or native['version'] != 1
            or native['status'] != 'PASS' or native['actual_native_provider'] is not True
            or native['quality_acceptance'] is not False or native['source_files'] != current
            or any(native[key] != packet[key] for key in
                   ('candidate_id', 'jar_sha256', 'release_manifest_sha256', 'candidate_pins'))):
        raise ValueError('V1_NOT_READY: maintenance native source/model/artifact mismatch')
    cases = native['cases']
    if (not isinstance(cases, list) or len(cases) != 2 or not all(isinstance(c, dict) for c in cases)
            or {c.get('type') for c in cases} != {'receipt', 'invoice'}):
        raise ValueError('V1_NOT_READY: maintenance requires both native document types')
    identities = set()
    evidence = 0
    for case in cases:
        if (set(case) != {'type', 'state', 'ocr_version', 'document_id', 'run_id', 'input_sha256',
                         'canonical_sha256', 'export_sha256', 'metadata_projection_exact',
                         'strict_response_valid', 'canonical_promotion_verified', 'review_approve_export',
                         'evidence_text_entries'} or case['state'] != 'SUCCEEDED'
                or not isinstance(case['ocr_version'], str) or 'tesseract' not in case['ocr_version']
                or 'fixture' in case['ocr_version'].lower()
                or any(case[key] is not True for key in ('metadata_projection_exact', 'strict_response_valid',
                                                       'canonical_promotion_verified', 'review_approve_export'))
                or type(case['evidence_text_entries']) is not int or case['evidence_text_entries'] < 0):
            raise ValueError('V1_NOT_READY: incomplete maintenance native case')
        for key in ('document_id', 'run_id'):
            value = case[key]
            if not isinstance(value, str) or str(uuid.UUID(value)) != value or value in identities:
                raise ValueError('V1_NOT_READY: duplicate or invalid maintenance identity')
            identities.add(value)
        for key in ('input_sha256', 'canonical_sha256', 'export_sha256'):
            if not isinstance(case[key], str) or re.fullmatch('[0-9a-f]{64}', case[key]) is None:
                raise ValueError('V1_NOT_READY: invalid maintenance digest')
        evidence += case['evidence_text_entries']
    if evidence == 0:
        raise ValueError('V1_NOT_READY: native replay did not exercise offline evidence metadata')
    return old


def validate_browser_report(browser, *, candidate_id, source_sha, jar_sha256):
    checks = browser.get('checks') if isinstance(browser, dict) else None
    if (not isinstance(browser, dict) or set(browser) != BROWSER_REPORT_KEYS or browser.get('status') != 'PASS'
            or browser.get('actual_native_provider') is not True
            or browser.get('candidate_id') != candidate_id or browser.get('source_sha') != source_sha
            or browser.get('jar_sha256') != jar_sha256 or not isinstance(checks, list)
            or not all(type(item) is str for item in checks)
            or len(checks) != len(BROWSER_CHECKS) or set(checks) != BROWSER_CHECKS):
        raise ValueError('V1_NOT_READY: actual candidate browser acceptance missing or mismatched')
    try:
        for key in ('document_id', 'export_id'):
            if str(uuid.UUID(browser[key])) != browser[key]:
                raise ValueError()
        if type(browser['export_sha256']) is not str or not re.fullmatch('[0-9a-f]{64}', browser['export_sha256']):
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise ValueError('V1_NOT_READY: invalid browser document/export identity') from None


def fingerprint(root):
    files = [p for folder in ('src/vietdoc', 'backend/src/main', 'specs/contracts', 'scripts/ci')
             for p in (root / folder).rglob('*') if p.is_file() and
             '__pycache__' not in p.parts and p.suffix not in ('.pyc', '.md')]
    files.extend(p for p in (root / 'infra').rglob('*') if p.is_file()
                 and (p.suffix in ('.yml','.yaml','.Dockerfile') or p.name == 'Dockerfile'))
    for name in ('scripts/serve_compute_candidate.py', 'scripts/provision_vietocr_runtime.py',
                 '.dockerignore', 'pyproject.toml', 'backend/pom.xml', '.github/workflows/ci.yml'):
        runtime_entrypoint = root / name
        if runtime_entrypoint.is_file():files.append(runtime_entrypoint)
    if not files:
        raise ValueError('Missing application source inventory')
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}


def pointer(document, path):
    if not isinstance(path, str) or not path.startswith('/'):
        raise ValueError('Metric JSON pointer required')
    for part in path[1:].split('/'):
        key = part.replace('~1', '/').replace('~0', '~')
        document = document[int(key)] if isinstance(document, list) else document[key]
    return document


def metric_location(kind, metric):
    if metric == 'raw_schema_validity':
        return 'raw_schema', f'/{kind}/raw_schema_validity'
    if metric == 'present_scalar_em':
        return 'quality', f'/scalar/{kind}/normalized_exact_match'
    if metric == 'total_em':
        return 'quality', f'/scalar/{kind}~1total_amount/normalized_exact_match'
    return 'quality', f'/slices/type~1{kind}/tables/{metric}'


def final_chain(packet, documents, root):
    """Reject unrelated or stale scores even when their numeric values pass."""
    names = {'final_protocol', 'final_controls', 'final_scores', 'custody','final_manifest','source_inventory','ocr_identity'}
    if not names <= documents.keys():
        raise ValueError('V1_NOT_READY: frozen final evidence chain missing')
    protocol, controls, scores, custody = (documents[name] for name in
        ('final_protocol', 'final_controls', 'final_scores', 'custody'))
    digests = {name: pin['sha256'] for name, pin in packet['reports'].items()}
    source = hashlib.sha256()
    for path in sorted((root / 'src/vietdoc/evaluation').glob('*.py')):
        source.update(path.name.encode()); source.update(path.read_bytes())
    manifest = protocol.get('dataset_manifest', {}).get('sha256')
    frozen = scores.get('final_protocol', {})
    inputs = documents['quality'].get('inputs', {})
    raw_inputs = documents['raw_schema'].get('inputs', {})
    decision = controls.get('decision', {})
    expected = dict(protocol_sha256=digests['final_protocol'], freeze_sha256=digests['final_controls'],
                    policy_sha256=digests['policy'], custody_sha256=digests['custody'], selection='final')
    if (protocol.get('artifact_version') != 'vietdoc.final-evaluation-pins.v1'
            or controls.get('artifact_version') != 'vietdoc.frozen-final-controls.v1'
            or controls.get('protocol_sha256') != digests['final_protocol']
            or controls.get('policy', {}).get('sha256') != digests['policy']
            or controls.get('custody', {}).get('sha256') != digests['custody']
            or controls.get('source_files') != packet['source_files']
            or decision.get('final_open_permitted') is not True
            or any(not isinstance(decision.get(k), str) or not decision[k].strip()
                   for k in ('actor','authority_reference'))
            or scores.get('status') != 'scored_frozen_final'
            or any(frozen.get(key) != value for key, value in expected.items())
            or not isinstance(manifest, str) or re.fullmatch('[0-9a-f]{64}', manifest) is None
            or scores.get('manifest_sha256') != manifest or inputs.get('manifest_sha256') != manifest
            or protocol.get('evaluator_source_sha256') != source.hexdigest()
            or scores.get('evaluator_source_sha256') != source.hexdigest()
            or inputs.get('evaluator_source_sha256') != source.hexdigest()
            or not isinstance(scores.get('candidates', {}).get('M1'), str)
            or re.fullmatch('[0-9a-f]{64}', scores['candidates']['M1']) is None
            or inputs.get('predictions_sha256') != scores['candidates']['M1']):
        raise ValueError('V1_NOT_READY: frozen final provenance mismatch')
    if any(raw_inputs.get(key) != inputs[key] for key in
           ('manifest_sha256','predictions_sha256','evaluator_source_sha256')):
        raise ValueError('V1_NOT_READY: raw schema report differs from frozen final inputs')
    population = scores.get('evaluation_population', {})
    ids = population.get('sample_ids', [])
    counts = custody.get('counts', {})
    candidate = controls.get('prediction_provenance', {}).get('M1', {})
    pins = packet['candidate_pins']
    families = counts.get('bases_by_family', {})
    roles = protocol.get('candidates', {}).get('M1', {})
    bindings = {'config': [pins['config-sha256']],
                'model': [pins['snapshot-manifest-sha256'],pins['run-manifest-sha256']],
                'release': [packet['release_manifest_sha256']],
                'source': [digests['source_inventory']], 'ocr': [digests['ocr_identity']]}
    if (population.get('selection') != 'final' or not isinstance(ids, list) or len(ids) != 800
            or any(not isinstance(s, str) or not s for s in ids) or len(set(ids)) != len(ids)
            or custody.get('artifact_version') != 'vietdoc.holdout-custody-packet.v1'
            or custody.get('purpose') != 'holdout' or counts.get('bases') != 200
            or counts.get('samples') != 800 or counts.get('bases_by_type') != {'receipt':100,'invoice':100}
            or not isinstance(families, dict) or len(families) != 4
            or any(type(n) is not int or n != 50 for n in families.values())
            or custody.get('files', {}).get(protocol['dataset_manifest'].get('path'), {}).get('sha256') != manifest
            or documents['quality'].get('population', {}).get('split_counts') != {'final':800}
            or any(not isinstance(roles.get(role), list) or not roles[role] for role in
                   ('release','config','source','model','ocr'))
            or any(not set(values) <= {p.get('sha256') for p in roles[role]} for role, values in bindings.items())
            or candidate.get('config_file_sha256') != pins['config-sha256']
            or candidate.get('snapshot_manifest_sha256') != pins['snapshot-manifest-sha256']
            or candidate.get('run_manifest_sha256') != pins['run-manifest-sha256']
            or candidate.get('output_semantics') != 'serving-raw-schema-and-evidence.v1'
            or any(inputs.get('prediction_metadata', {}).get(key) != candidate.get(key) for key in
                   ('config_file_sha256','snapshot_manifest_sha256','run_manifest_sha256','output_semantics'))):
        raise ValueError('V1_NOT_READY: frozen final population/candidate mismatch')
    members = documents['final_manifest'].get('samples', [])
    if (not isinstance(members, list) or len(members) != 800 or any(not isinstance(s, dict)
            or any(not isinstance(s.get(k), str) or not s[k] for k in
                   ('sample_id','base_id','family_id','document_type','split','quality')) for s in members)):
        raise ValueError('V1_NOT_READY: frozen final manifest members invalid')
    by_id = {s.get('sample_id'):s for s in members}
    measured = documents['quality'].get('samples', [])
    raw_ids = documents['raw_schema'].get('sample_ids', [])
    clean = [s for s in members if s.get('quality') == 'clean']
    if (digests['final_manifest'] != manifest or len(members) != 800 or len(by_id) != 800
            or set(by_id) != set(ids) or any(s.get('split') != 'final' for s in members)
            or dict(Counter(s.get('document_type') for s in members)) != {'receipt':400,'invoice':400}
            or len(clean) != 200 or len({s.get('base_id') for s in clean}) != 200
            or dict(Counter(s.get('document_type') for s in clean)) != counts['bases_by_type']
            or dict(Counter(s.get('family_id') for s in clean)) != families
            or not isinstance(measured, list) or len(measured) != 800
            or any(not isinstance(s, dict) for s in measured)
            or {s.get('sample_id') for s in measured} != set(by_id)
            or any(s.get('document_type') != by_id[s['sample_id']]['document_type'] for s in measured)
            or not isinstance(raw_ids, list) or len(raw_ids) != 800 or set(raw_ids) != set(by_id)):
        raise ValueError('V1_NOT_READY: frozen final exact membership mismatch')
    ocr = documents['ocr_identity']
    if (documents['source_inventory'] != packet['source_files']
            or ocr != documents['candidate_e2e'].get('ocr_identity')
            or ocr.get('version') != 'vietdoc.native-ocr-identity.v1'
            or ocr.get('release_manifest_sha256') != packet['release_manifest_sha256']
            or str(ocr.get('artifact_version')) != pins['ocr-artifact-version']
            or not isinstance(ocr.get('files'), dict) or not ocr['files']
            or not isinstance(ocr.get('pipeline_profile_sha256'), str)
            or re.fullmatch('[0-9a-f]{64}', ocr['pipeline_profile_sha256']) is None
            or not isinstance(ocr.get('ocr_version'), str) or 'tesseract' not in ocr['ocr_version']
            or any(case.get('ocr_version') != ocr['ocr_version'] for case in documents['candidate_e2e']['cases'])
            or candidate.get('ocr_identity_sha256') != digests['ocr_identity']
            or inputs.get('prediction_metadata', {}).get('ocr_identity_sha256') != digests['ocr_identity']):
        raise ValueError('V1_NOT_READY: frozen final source/OCR identity mismatch')


# R10 is immutable. This is an additional application replay for one UI-only build.
REVIEW_BASELINE = '638ce012e88ef02ded60a82254e12a5c385a3aecbfa8347733e88e32f8f60a3a'
REVIEW_REPLAY = '8ce292bce2ab3800fa225ecc8e5dff8403e2336ce78ee11d987657e43eafde03'


def review_jar(packet, current, certificate, root=ROOT):
    """Allow exactly the tested app.js and validator delta, never another model or server."""
    replay = certificate.get('replay')
    digest = hashlib.sha256(json.dumps(replay, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    if set(certificate) != {'validator_sha256', 'replay'} or digest != REVIEW_REPLAY:
        raise ValueError('V1_NOT_READY: UI replay missing or changed')
    app, validator = 'backend/src/main/resources/static/app.js', 'scripts/ci/acceptance.py'
    original = packet['source_files']
    tested = replay['source_files']
    if (set(tested) != set(original) or {k for k in tested if tested[k] != original[k]} != {app}
            or certificate['validator_sha256'] != hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
            or current != {**tested, validator: certificate['validator_sha256']}):
        raise ValueError('V1_NOT_READY: source changed outside the tested UI release')
    for name, key in [('offline_qwen_server.py', 'worker_sha256'), ('offline_qwen.py', 'launcher_sha256')]:
        script = root / 'scripts' / name
        if not script.is_file() or script.is_symlink() or hashlib.sha256(script.read_bytes()).hexdigest() != replay[key]:
            raise ValueError('V1_NOT_READY: offline runtime differs from UI release')
    # This CPU replay qualifies browser behavior only. The GPU quality, provider,
    # browser and restore reports must still pass all original checks below.
    candidate = 'local-qwen3-lora-cpu.v10.5.4'
    jar = replay['jar_sha256']
    if (replay['status'] != 'PASS' or replay['actual_native_provider'] is not True
            or replay['database'] != 'PostgreSQL' or replay['extractor'] != 'qwen3-lora-gguf-q8.v4'
            or replay['candidate_id'] != candidate or replay['model_release'] != candidate
            or replay['cpu_bundle']['training_pins'] != packet['candidate_pins']
            or replay['delta']['baseline_jar_sha256'] != packet['jar_sha256']
            or sorted((case['type'], case['state']) for case in replay['cases']) !=
                [('invoice', 'SUCCEEDED'), ('receipt', 'SUCCEEDED')]
            or replay['process_restart']['status'] != 'PASS' or replay['process_restart']['replayed_reviews'] != 2
            or replay['backup_restore']['status'] != 'PASS' or replay['backup_restore']['documents'] != 2
            or replay['backup_restore']['same_jar_sha256'] != jar):
        raise ValueError('V1_NOT_READY: UI release requires native CPU review and restore')
    validate_browser_report(replay['browser'], candidate_id=candidate,
                            source_sha=replay['source_sha'], jar_sha256=jar)
    return jar


def check(packet_path, root=ROOT):
    if not packet_path.is_file():
        raise ValueError('V1_NOT_READY: missing frozen quality/actual-candidate packet; baseline smoke is insufficient')
    packet = read(packet_path)
    if type(packet.get('version')) is not int or packet['version'] != 1 or packet.get('status') != 'accepted' or packet.get('final_status') != 'completed':
        raise ValueError('V1_NOT_READY: quality packet is not accepted/final-completed')
    current = fingerprint(root)
    expected_jar = packet.get('jar_sha256')
    if packet.get('source_files') != current:
        if hashlib.sha256(packet_path.read_bytes()).hexdigest() == REVIEW_BASELINE:
            cert = packet_path.parent / 'review-ui-20261224.json'
            if not cert.is_file() or cert.is_symlink() or getattr(cert.lstat(), 'st_file_attributes', 0) & 0x400:
                raise ValueError('V1_NOT_READY: missing or linked UI release evidence')
            expected_jar = review_jar(packet, current, read(cert), root)
        elif maintenance_source(packet_path, packet, root, current) != packet.get('source_files'):
            raise ValueError('V1_NOT_READY: accepted application source changed')
    jar = root / 'backend/target/vietdoc-backend-1.0.0.jar'
    if (not jar.is_file() or jar.is_symlink()
            or hashlib.sha256(jar.read_bytes()).hexdigest() != expected_jar):
        raise ValueError('V1_NOT_READY: frozen JAR differs from the tested application artifact')
    base = packet_path.parent.resolve()
    documents = {}
    for name, record in packet['reports'].items():
        path = PurePosixPath(record['path'])
        if path.is_absolute() or any(p in ('..', '.') for p in path.parts) or '\\' in str(path) or ':' in str(path):
            raise ValueError('Unsafe acceptance report path')
        local = base.joinpath(*path.parts)
        if local.is_symlink() or not local.resolve().is_relative_to(base):
            raise ValueError('Acceptance report outside packet')
        if hashlib.sha256(local.read_bytes()).hexdigest() != record['sha256']:
            raise ValueError('Acceptance report bytes changed')
        documents[name] = read(local)
    policy = documents['policy']
    if policy.get('status') != 'frozen' or policy.get('final_open_permitted') is not True:
        raise ValueError('V1_NOT_READY: policy/final-open decision missing')
    population = policy.get('population', {})
    if (any(type(population.get(k)) is not int or population[k] != v for k, v in
            dict(base_documents=200,bases_per_type=100,families=4,bases_per_family=50).items())
            or population.get('variants') != ['clean','mild','crop','unreadable']):
        raise ValueError('V1_NOT_READY: final population differs from the accepted contract')
    required = {f'{kind}/{metric}' for kind in ('receipt', 'invoice') for metric in METRICS}
    checks = packet['checks']
    if len(checks) != len(required) or {c['id'] for c in checks} != required:
        raise ValueError('Incomplete per-type quality checks')
    for item in checks:
        kind, metric = item['id'].split('/')
        report, path = metric_location(kind, metric)
        if (item['report'] != report or item['value_pointer'] != path + '/value'
                or item['support_pointer'] != path + '/support'):
            raise ValueError('V1_NOT_READY: quality metric mapping differs from its definition')
        minimum = policy['minimums'][item['id']]
        value = pointer(documents[item['report']], item['value_pointer'])
        support = pointer(documents[item['report']], item['support_pointer'])
        if type(support) is not int or support <= 0 or type(value) not in (int, Decimal) or type(minimum) not in (int, Decimal):
            raise ValueError('Unknown/zero-support/non-numeric quality cannot pass')
        metric_path, separator, field = item['value_pointer'].rpartition('/')
        if (not separator or field != 'value' or item['support_pointer'] != metric_path + '/support'):
            raise ValueError('V1_NOT_READY: quality counts must come from the same metric')
        counts = pointer(documents[item['report']], metric_path)
        numerator, denominator = counts.get('numerator'), counts.get('denominator')
        if (type(numerator) is not int or type(denominator) is not int
                or not 0 <= numerator <= denominator or not 0 < denominator <= support
                or (metric != 'matched_cell_accuracy' and denominator != support)
                or abs(value - Decimal(numerator) / Decimal(denominator)) > Decimal('1e-12')):
            raise ValueError('V1_NOT_READY: quality value disagrees with counts')
        if minimum < MINIMUMS[metric] or (metric == 'raw_schema_validity' and support != 400):
            raise ValueError('V1_NOT_READY: quality floor or all-case support changed')
        if not Decimal(0) < minimum <= Decimal(1) or not Decimal(0) <= value <= Decimal(1) or value < minimum:
            raise ValueError('V1 quality target failed: ' + item['id'])
    candidate = documents['candidate_e2e']
    if (candidate.get('status') != 'PASS' or candidate.get('actual_native_provider') is not True or
            candidate.get('database') != 'PostgreSQL' or candidate.get('candidate_id') != packet['candidate_id'] or
            candidate.get('extractor') != 'qwen-local' or
            {c['type'] for c in candidate.get('cases', [])} != {'receipt', 'invoice'}):
        raise ValueError('V1_NOT_READY: actual accepted model E2E missing; B0/demo/fixture does not substitute')
    cases = candidate['cases']
    if (len(cases) != 2 or any(case.get('state') != 'SUCCEEDED' for case in cases)):
        raise ValueError('V1_NOT_READY: E2E cases must both succeed exactly once')
    if candidate.get('source_files') != packet['source_files']:
        raise ValueError('V1_NOT_READY: E2E provenance differs from frozen source inventory')
    validate_browser_report(candidate.get('browser'), candidate_id=packet['candidate_id'],
                            source_sha=packet.get('source_sha'), jar_sha256=packet.get('jar_sha256'))
    for key, length in (('source_sha', 40), ('jar_sha256', 64), ('release_manifest_sha256', 64)):
        value = packet.get(key)
        if (not isinstance(value, str) or re.fullmatch('[0-9a-f]{' + str(length) + '}', value) is None
                or candidate.get(key) != value):
            raise ValueError('V1_NOT_READY: E2E provenance mismatch: ' + key)
    pins = packet.get('candidate_pins')
    required_pins = {'config-sha256', 'snapshot-manifest-sha256', 'run-manifest-sha256', 'ocr-artifact-version'}
    if (not isinstance(pins, dict) or set(pins) not in (required_pins, required_pins | {'decoding-profile'})
            or pins.get('decoding-profile', 'greedy.v1') not in ('greedy.v1', 'xgrammar-json-schema.v1')
            or pins.get('ocr-artifact-version') not in ('1', '2')
            or any(not isinstance(pins.get(key), str) or re.fullmatch('[0-9a-f]{64}', pins[key]) is None
                   for key in ('config-sha256', 'snapshot-manifest-sha256'))
            or not isinstance(pins.get('run-manifest-sha256'), str)
            or re.fullmatch('[0-9a-f]{64}', pins['run-manifest-sha256']) is None
            or candidate.get('candidate_pins') != pins or candidate.get('model_release') != packet['candidate_id']):
        raise ValueError('V1_NOT_READY: E2E provenance does not match frozen model/config/release')
    restart, restore = candidate.get('process_restart', {}), candidate.get('backup_restore', {})
    if (restart.get('status') != 'PASS' or restart.get('replayed_reviews') != 2
            or restore.get('status') != 'PASS' or restore.get('documents') != 2
            or restore.get('same_jar_sha256') != packet['jar_sha256']):
        raise ValueError('V1_NOT_READY: actual candidate restart/replay or backup restore missing')
    final_chain(packet, documents, root)
    return dict(status='PASS', candidate_id=packet['candidate_id'], per_type_checks=len(checks),
                scope='Validated frozen quality packet; final raw evidence/replay remains Lead review responsibility')


def main():
    print(json.dumps(check(ROOT / 'docs/reviews/v1-acceptance/index.json')))


if __name__ == '__main__':
    main()
