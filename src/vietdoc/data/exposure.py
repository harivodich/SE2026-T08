"""Conservative exposure inventory and metadata-only untouched-holdout preflight."""
import argparse
from pathlib import Path
import re

from .adapters.records import training_packet
from .manifest import encoded, read_json, require, sample_id, sha

VERSION = 'vietdoc.exposure-ledger.v1'
IDENTITIES = ('sample_id', 'base_id', 'family_id', 'source_group', 'assignment_group')
HASHES = ('png_sha256', 'gold_sha256', 'content_sha256', 'source_gold_sha256')


def identity(sample):
    result = {key: sample.get(key) for key in IDENTITIES}
    for key in ('sample_id', 'base_id', 'family_id'):
        sample_id(result[key])
    result.update(png_sha256=sample['assets']['png']['sha256'],
                  gold_sha256=sample['assets']['gold.json']['sha256'],
                  content_sha256=sample.get('content_sha256'),
                  source_gold_sha256=sample.get('source_gold_sha256'))
    validate_identity(result)
    return result


def validate_identity(entry):
    require(isinstance(entry, dict) and set(entry) == set(IDENTITIES + HASHES), 'exposure identity keys')
    for key in IDENTITIES:
        value = entry[key]
        require((key in ('source_group', 'assignment_group') and value is None) or
                isinstance(value, str) and bool(value), 'invalid exposure identity: ' + key)
    for key in HASHES:
        value = entry[key]
        require((key in ('content_sha256', 'source_gold_sha256') and value is None) or
                isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value), 'invalid exposure hash: ' + key)


def record(root, manifest, reference):
    require(isinstance(reference, str) and reference.strip(), 'exposure reference required')
    packet = training_packet(root, manifest)
    return dict(version=VERSION, classification='exposed_integration', reference=reference,
                scope='conservative exclusion from untouched final; not an authenticated per-person access log',
                manifest=packet['manifest'], schema=packet['schema'],
                entries=[identity(r['sample']) for r in packet['records']])


def _layout_signature(layout):
    from .generator.templates.families import ORDERS

    require(isinstance(layout, dict), 'layout profile must be an object')
    header, totals, columns = (layout.get(key) for key in ('header', 'totals', 'columns'))
    require(all(isinstance(value, str) and value.strip() for value in (header, totals)),
            'layout profile requires header and totals placement')
    require(isinstance(columns, list) and all(isinstance(column, str) for column in columns)
            and sorted(columns) == sorted(ORDERS[0]), 'layout profile requires each business column once')
    return (' '.join(header.casefold().split()), ' '.join(totals.casefold().split()), tuple(columns))


def _check_layouts(exposed_families, samples, layouts):
    from .generator.holdout_rendering import catalog as holdout_catalog
    from .generator.templates import columns
    from .generator.templates.families import catalog

    known = {layout['family_id']: layout for layout in catalog()}
    known.update({layout['family_id']: layout for layout in holdout_catalog()})
    known.update({layout['family_id']: layout for layout in holdout_catalog(layout_revision=2)})
    known.update({layout['family_id']: layout for layout in holdout_catalog(layout_revision=3)})
    known.update({layout['family_id']: layout for layout in holdout_catalog(layout_revision=4)})
    for kind in ('receipt', 'invoice'):
        for layout in (0, 1):
            known[f'{kind}-layout-{layout}'] = dict(
                header='stacked', totals='below table', columns=[column[0] for column in columns(layout)])
    families = {sample['family_id'] for sample in samples}
    require(isinstance(layouts, dict) and layouts.keys() == families,
            'layout inventory must cover exactly the candidate families')
    signatures = {fid: _layout_signature(known[fid]) for fid in exposed_families if fid in known}
    for fid, layout in layouts.items():
        signature = _layout_signature(layout)
        expected = (layout.get('document_type'), layout.get('source_group'))
        require(expected[0] in ('receipt', 'invoice') and isinstance(expected[1], str) and expected[1].strip(),
                f'{fid}: layout requires document type and source group')
        require(all((s.get('document_type'), s.get('source_group')) == expected
                    for s in samples if s['family_id'] == fid), f'{fid}: layout lineage mismatch')
        matches = sorted(key for key, value in signatures.items() if value == signature)
        require(not matches, f'{fid}: exposed layout structure: {matches}')
    return dict(candidate_families=len(layouts), profiled_exposed_families=len(signatures),
                unprofiled_exposed_families=sorted(exposed_families - signatures.keys()),
                scope='exact declared header/totals/column structure; manual source and visual review still required')


def check(ledgers, samples, *, layouts=None, masked_gold_ids=frozenset()):
    """Only compare metadata; no final image/gold/model IO or acceptance authority."""
    require(isinstance(ledgers, list) and ledgers, 'at least one exposure ledger required')
    index = {key: set() for key in IDENTITIES + HASHES}
    for ledger in ledgers:
        require(isinstance(ledger, dict) and ledger.get('version') == VERSION and
                ledger.get('classification') == 'exposed_integration' and
                isinstance(ledger.get('reference'), str) and ledger['reference'].strip(), 'unsupported exposure ledger')
        require(isinstance(ledger.get('entries'), list) and ledger['entries'], 'nonempty exposure entries required')
        seen = set()
        for entry in ledger['entries']:
            validate_identity(entry)
            require(entry['sample_id'] not in seen, 'duplicate sample ID in exposure ledger')
            seen.add(entry['sample_id'])
            for key in index:
                if entry[key] is not None:
                    index[key].add(entry[key])
    require(isinstance(samples, list) and samples, 'nonempty candidate metadata required')
    require(isinstance(masked_gold_ids, (set, frozenset)), 'invalid masked gold proof set')
    seen, conflicts, aliases = set(), [], []
    for sample in samples:
        entry = identity(sample)
        sid = entry['sample_id']
        require(sid not in seen, 'duplicate candidate sample ID')
        seen.add(sid)
        overlaps = [key for key in index if entry[key] is not None and entry[key] in index[key]]
        statuses = sample.get('label_statuses', {})
        if (overlaps == ['gold_sha256'] and sid in masked_gold_ids
                and sample.get('quality') in ('unreadable', 'content-loss')
                and statuses.get('present', 0) == 0 and statuses.get('unlabeled', 0) == 0
                and type(statuses.get('obscured')) is int and statuses['obscured'] > 0
                and entry['content_sha256'] is not None and entry['source_gold_sha256'] is not None):
            aliases.append(dict(sample_id=sid, gold_sha256=entry['gold_sha256'],
                ledger_references=sorted({ledger['reference'] for ledger in ledgers
                    if any(known['gold_sha256'] == entry['gold_sha256'] for known in ledger['entries'])})))
            continue
        if overlaps:
            conflicts.append(dict(sample_id=sid, overlapping_keys=overlaps))
    require(masked_gold_ids <= seen, 'unknown sample in masked gold proof set')
    require(not conflicts, 'exposed candidate metadata: ' + repr(conflicts))
    result = dict(status='no_known_exposure_overlap', samples=len(samples),
                  scope='metadata-only preflight; not asset validation, structural independence, split approval or final-open permission')
    if aliases:
        result.update(status='no_known_source_exposure_overlap', masked_annotation_hash_aliases=aliases)
    if layouts is not None:
        result['layout_check'] = _check_layouts(index['family_id'], samples, layouts)
    return result


def publish(output, result):
    output = Path(output)
    require(not output.exists(), 'output already exists')
    content = encoded(result)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as stream:
        stream.write(content)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    capture = commands.add_parser('record')
    capture.add_argument('--root', type=Path, required=True)
    capture.add_argument('--reference', required=True)
    preflight = commands.add_parser('check')
    preflight.add_argument('--ledger', type=Path, action='append', required=True)
    preflight.add_argument('--ledger-sha256', action='append', help='one expected digest per ledger, in the same order')
    preflight.add_argument('--layouts', type=Path, help='JSON object keyed by candidate family ID')
    for command in (capture, preflight):
        command.add_argument('--manifest', type=Path, required=True)
        command.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    require(not args.output.exists(), 'output already exists')
    layouts_path = getattr(args, 'layouts', None)
    inputs = [args.manifest, *getattr(args, 'ledger', [])]
    hashes = [sha(p) for p in inputs]
    if args.command == 'record':
        result = record(args.root, args.manifest, args.reference)
    else:
        if args.ledger_sha256 is not None:
            require(args.ledger_sha256 == hashes[1:], 'exposure ledger SHA-256 pins mismatch')
        layouts = None
        if layouts_path is not None:
            require(args.ledger_sha256 is not None, 'layout check requires a pin for every exposure ledger')
            inputs.append(layouts_path)
            hashes.append(sha(layouts_path))
            layouts = read_json(layouts_path)
            require(isinstance(layouts, dict), 'layout inventory must be an object')
        result = check([read_json(p) for p in args.ledger], read_json(args.manifest)['samples'], layouts=layouts)
    require(all(sha(p) == h for p, h in zip(inputs, hashes)), 'exposure inputs changed')
    publish(args.output, result)
    print(encoded(dict(status=result.get('status', 'recorded_exposed_integration'),
                       samples=result.get('samples', len(result.get('entries', []))))).decode(), end='')


if __name__ == '__main__':
    main()
