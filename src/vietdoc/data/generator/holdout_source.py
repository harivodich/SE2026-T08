"""Build independent physical source assets; custody and final-open stay separate.

Rehearsal fixtures use dev. Final assets must remain with the custodian and must
not be used for model development, including inspection of errors after scoring.
"""
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
import hashlib
import math
from io import BytesIO
from pathlib import Path
import random
import tempfile

from ..manifest import asset_path, encoded, read_json, require, sample_id, sha
from ..splits import assign_groups, digest
from ..validation import leaves, validate_source
from .augmentation import augment
from .d21 import environment, source_hashes, validate_source_text
from .d22 import CLEAN, payload_for
from .holdout_rendering import catalog, render_family, layout_version
from .integration import resolve_font
from .pdf import pdf_bytes
from .values import CONFIG

VERSION = 'vietdoc.holdout-source.v1'
ROWS = (0, 1, 3, 12, 30)
VARIANTS = (
    CLEAN,
    dict(name='mild', shear=.004, blur=.3, noise=2, crop=[0, 0, 0, 0], unreadable=False),
    dict(name='crop', shear=0, blur=0, noise=0, crop=[0, 180, 0, 0], unreadable=False),
    dict(name='unreadable', shear=0, blur=0, noise=2, crop=[0, 0, 0, 0], unreadable=True),
)

VALUE_DOMAIN = dict(date_start='2027-01-01', days=365,
                    date_allocation='seeded-sample-without-replacement-in-base-plan-order',
                    unit_price_offset='500', scope='prospective synthetic value domain, not a leakage waiver')


V10_VALUE_DOMAIN = dict(VALUE_DOMAIN, date_start='2028-01-01', days=366, unit_price_offset='250')


def _payload_for(record, vocabulary, *, day=None, domain=VALUE_DOMAIN):
    payload = payload_for(record, vocabulary)
    if day is None:
        return payload
    payload['transaction_date' if record['document_type'] == 'receipt' else 'issue_date'] = day.isoformat()
    for row in payload['items']:
        row['unit_price'] = str(Decimal(row['unit_price']) + Decimal(domain['unit_price_offset']))
        row['line_total'] = str(Decimal(row['quantity']) * Decimal(row['unit_price']))
    subtotal = sum((Decimal(row['line_total']) for row in payload['items']), Decimal(0))
    payload['total_amount'] = str(subtotal)
    if record['document_type'] == 'invoice':
        payload['subtotal'] = str(subtotal)
        payload['total_amount'] = str(subtotal + Decimal(payload['tax_amount']) - Decimal(payload['discount_amount']))
    return payload


def resolved_policy(policy, row_count, geometry, *, recipe_revision=1):
    """Keep scalar evidence in empty-table crops under an explicit source recipe."""
    require(type(recipe_revision) is int and recipe_revision in (1, 2), 'unknown source recipe revision')
    require(type(row_count) is int and 0 <= row_count <= 30, 'invalid source row count')
    if recipe_revision == 1 or row_count or policy['name'] != 'crop':
        return policy
    regions = geometry.get('regions')
    width, height = geometry.get('width'), geometry.get('height')
    require(type(width) is int and width > 0 and type(height) is int and height > 0
            and isinstance(regions, list), 'invalid clean scalar geometry')
    tops = []
    for region in regions:
        pointer = region.get('pointer')
        if pointer is None or isinstance(pointer, str) and pointer.startswith('/items/'):
            continue
        box = region.get('bbox_px')
        require(isinstance(pointer, str) and pointer.startswith('/') and isinstance(box, list)
                and len(box) == 4 and all(type(v) in (int, float) and math.isfinite(v) for v in box)
                and 0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height,
                'invalid clean scalar geometry')
        tops.append(box[1])
    require(tops, 'missing clean scalar geometry')
    top = min(policy['crop'][1], max(0, math.floor(min(tops)) - 2))
    require(top > 0, 'clean scalar geometry leaves no meaningful crop')
    return dict(policy, crop=[0, top, 0, 0])


def source_version(layout_revision=1):
    layout_version(layout_revision)
    return VERSION if layout_revision == 1 else 'vietdoc.holdout-source.v2'


def build(root, output, *, seed, bases_per_family, dataset_version, purpose, font=None, layout_revision=1, recipe_revision=1, value_revision=1):
    """Write a new asset root atomically, with a complete plan before any values."""
    root, output = Path(root).resolve(strict=True), Path(output).absolute()
    require(type(recipe_revision) is int and recipe_revision in (1, 2)
            and (recipe_revision == 1 or layout_revision in (2,3,4,5)), 'unknown source recipe revision')
    require(type(value_revision) is int and value_revision in (1, 2, 3), 'unknown source value revision')
    require((layout_revision == 5) == (value_revision == 3),
            'incompatible source value revision: layout 5 requires its independent value domain')
    domain = V10_VALUE_DOMAIN if value_revision == 3 else VALUE_DOMAIN
    require(purpose in ('rehearsal', 'holdout'), 'explicit source purpose required')
    require(type(seed) is int and 0 <= seed < 2**63, 'invalid source seed')
    require(type(bases_per_family) is int and 1 <= bases_per_family <= 50,
            'one to fifty bases per family required')
    sample_id(dataset_version)
    require(not output.exists(), 'source output already exists')
    font = resolve_font(font)
    schema_path = root / 'specs/contracts/business.schema.json'
    schema, vocabulary = read_json(schema_path), read_json(CONFIG)
    families = catalog(layout_revision=layout_revision)
    version, template_version = source_version(layout_revision), layout_version(layout_revision)
    records = []
    for family in families:
        for i in range(bases_per_family):
            base = f"{dataset_version}-{family['family_id']}-b{i:04}"
            sample_id(base + '-unreadable')
            records.append(dict(base_id=base, family_id=family['family_id'],
                                source_group=family['source_group'],
                                document_type=family['document_type'],
                                split='final' if purpose == 'holdout' else 'dev',
                                row_count=ROWS[i % len(ROWS)],
                                value_seed=int(digest([seed, base])[:15], 16)))
    records = assign_groups(records)
    days = (random.Random(seed).sample(range(domain['days']), len(records))
            if value_revision != 1 else [None] * len(records))
    layouts = {f['family_id']: f for f in families}
    samples = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='holdout-source-', dir=output.parent) as temporary:
        stage = Path(temporary) / 'dataset'
        stage.mkdir()
        for record, day_index in zip(records, days):
            day = date.fromisoformat(domain['date_start']) + timedelta(days=day_index) if day_index is not None else None
            payload = _payload_for(record, vocabulary, day=day, domain=domain)
            kind = record['document_type']
            validate_source(payload, kind, schema, font)
            image, geometry = render_family(payload, layouts[record['family_id']], font,
                                             layout_revision=layout_revision)
            content = {p: v for p, v in leaves(payload).items() if p != '/invoice_number'}
            for declared_policy in VARIANTS:
                policy = resolved_policy(declared_policy, record['row_count'], geometry, recipe_revision=recipe_revision)
                variant_seed = int(digest([record['value_seed'], policy['name']])[:15], 16)
                raster, gold, labels, regions, transcript = augment(
                    image, geometry, payload, policy, variant_seed)
                validate_source(gold, kind, schema, font)
                validate_source_text(transcript, font)
                stream = BytesIO()
                raster.save(stream, format='PNG')
                files = dict(png=stream.getvalue(), pdf=pdf_bytes(raster),
                             **{'gold.json': encoded(gold), 'labels.json': encoded(labels),
                                'regions.json': encoded(regions), 'txt': transcript.encode('utf-8')})
                sid = record['base_id'] + '-' + policy['name']
                quality = ('unreadable' if policy['unreadable'] else 'clean' if policy['name'] == 'clean'
                           else 'content-loss' if any(v['status'] == 'obscured' for v in labels.values())
                           else 'bounded')
                assets = {}
                for suffix, data in files.items():
                    name = f'{sid}.{suffix}'
                    (stage / name).write_bytes(data)
                    assets[suffix] = dict(path=name, sha256=hashlib.sha256(data).hexdigest())
                samples.append(dict(record, sample_id=sid, template_id=record['family_id'] + '-' + template_version,
                                    schema_id=schema['$id'], generator_version=version, quality=quality,
                                    augmentation=policy, augmentation_seed=variant_seed,
                                    source_gold_sha256=digest(payload), content_sha256=digest(content),
                                    label_statuses=dict(Counter(v['status'] for v in labels.values())), assets=assets))
        sources = dict(source_hashes())
        base = Path(__file__).parent
        for name in ('holdout_source.py', 'holdout_rendering.py', 'd22.py', 'augmentation.py'):
            sources['generator/' + name] = sha(base / name)
        plan = dict(bases_per_family=bases_per_family, rows=list(ROWS), variants=[p['name'] for p in VARIANTS])
        if layout_revision != 1:
            plan['layout_revision'] = layout_revision
        if recipe_revision != 1:
            plan['recipe_revision'] = recipe_revision
        if value_revision != 1:
            plan.update(value_revision=value_revision, value_domain=dict(domain))
        manifest = dict(version=version, dataset_version=dataset_version, purpose=purpose,
                        schema_sha256=sha(schema_path), seed=seed, font_sha256=sha(font),
                        generator_sources=sources, vocabulary_sha256=sha(CONFIG),
                        environment=environment(), families=families,
                        transcript_scope='full_page', transcript_order='renderer-draw-call-v1',
                        plan=plan, samples=samples,
                        scope='source preparation only; no membership approval or final-open permission')
        (stage / 'manifest.json').write_bytes(encoded(manifest))
        stage.rename(output)
    return manifest


def verify(root, manifest_path, *, font=None):
    """Rebuild from the declared source plan, not from supplied gold or OCR."""
    manifest_path = Path(manifest_path).resolve(strict=True)
    manifest = read_json(manifest_path)
    revision = manifest.get('plan', {}).get('layout_revision', 1)
    require(manifest.get('version') == source_version(revision), 'holdout source version/revision mismatch')
    font = resolve_font(font)
    require(sha(font) == manifest['font_sha256'], 'holdout font pin mismatch')
    for sample in manifest['samples']:
        for asset in sample['assets'].values():
            require(sha(asset_path(manifest_path.parent, asset['path'])) == asset['sha256'],
                    'holdout source asset checksum mismatch')
    with tempfile.TemporaryDirectory(prefix='holdout-source-verification-', dir=manifest_path.parent.parent) as folder:
        expected = build(root, Path(folder) / 'expected', seed=manifest['seed'],
                         bases_per_family=manifest['plan']['bases_per_family'],
                         dataset_version=manifest['dataset_version'],
                         purpose=manifest['purpose'], font=font, layout_revision=revision,
                         recipe_revision=manifest.get('plan', {}).get('recipe_revision', 1),
                         value_revision=manifest.get('plan', {}).get('value_revision', 1))
        require(manifest == expected, 'holdout source plan, gold or producer pins mismatch')
    return dict(version=source_version(revision), semantic_replay=True, samples=len(manifest['samples']),
                manifest_sha256=sha(manifest_path), font_sha256=sha(font))
