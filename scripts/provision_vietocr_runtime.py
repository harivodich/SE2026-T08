"""Explicit build-time provisioning of the audited inference-only source wheel.

No model weights are downloaded. Serving/load never invokes this script.
"""
import argparse
from hashlib import file_digest, sha1, sha256
import json
from pathlib import Path, PurePosixPath
from urllib.request import urlopen

from vietdoc.pipeline.ocr.neural_runtime import (
    UPSTREAM_COMMIT, RUNTIME_WHEEL_SHA256, WHEEL_NAME, build_runtime_wheel, upstream_manifest,
)


def download_sources(output: Path):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    manifest = upstream_manifest()
    if manifest['commit'] != UPSTREAM_COMMIT:
        raise ValueError('Unreviewed upstream source revision')
    for name, pin in manifest['files'].items():
        relative = PurePosixPath(name)
        if relative.is_absolute() or '..' in relative.parts or '\\' in name:
            raise ValueError('Invalid upstream source path')
        size = pin['bytes']
        if type(size) is not int or not 0 <= size <= 512*1024:
            raise ValueError('Unbounded upstream source size')
        url = f'https://raw.githubusercontent.com/pbcquoc/vietocr/{UPSTREAM_COMMIT}/{name}'
        with urlopen(url, timeout=30) as response:
            raw = response.read(size+1)
        blob = b'blob '+str(len(raw)).encode()+b'\0'+raw
        if len(raw) != size or sha256(raw).hexdigest() != pin['sha256'] or sha1(blob).hexdigest() != pin['git_blob']:
            raise ValueError('Upstream source size or checksum does not match')
        path = output/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    (output/'source-manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', required=True, type=Path)
    args = parser.parse_args()
    stage = args.output_dir.resolve()
    stage.mkdir(parents=True, exist_ok=False)
    download_sources(stage/'source')
    wheel = stage/WHEEL_NAME
    build_runtime_wheel(stage/'source', wheel)
    with wheel.open('rb') as stream:
        measured = file_digest(stream, 'sha256').hexdigest()
    if measured != RUNTIME_WHEEL_SHA256:
        raise ValueError('Built neural runtime wheel checksum does not match')
    result = dict(upstream_commit=UPSTREAM_COMMIT, wheel_sha256=measured, wheel=wheel.name,
                  source_files=len(upstream_manifest()['files']), model_weights_downloaded=False)
    (stage/'provision.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
