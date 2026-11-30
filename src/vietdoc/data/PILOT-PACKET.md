# Non-final pilot input packet

Requires existing Data dependencies and a licensed local Vietnamese font; no
downloads/installations. This command accepts only train/dev families, at most
40 bases/200 variants. D22 keeps its tiny default and optional `family_ids`
config selects existing catalog families without rewriting manifest metadata.

```powershell
$env:PYTHONPATH='src'
python -m vietdoc.data.pilot_packet build --root . --output output/pilot-working --config src/vietdoc/data/generator/d22-pilot-20261126.json --font C:/Windows/Fonts/arial.ttf --seed 20261126 --base-limit 40
python -m vietdoc.data.pilot_packet verify --bundle output/pilot-working/packet --transfer-sha256 TRANSFER_SHA256 --output output/pilot-received
```

Outputs must be fresh. `snapshot/dataset/manifest.json` is the full canonical
manifest for that explicit config; all six assets per member remain referenced.
`snapshot/records.json` uses `vietdoc.training-records.v1` unchanged. Review/plan
retain unresolved candidates and quarantine; packet still ships these real
inputs for development, never as approved training examples.

Use the `transfer.json` SHA-256 received separately from the packet as
`TRANSFER_SHA256`. This pin binds the archive digest, manifest and member
inventory. The receiver checks archive byte/member bounds, links and portable
paths, recomputes grouped membership and exclusions, and uses the records
adapter to check schema, labels, PNG dimensions and transcript order. It also
checks renderer-local quads and compares the lossless raster embedded in each
single-page D22 PDF with the corresponding RGB PNG.

`verify` returns JSON on stdout. Exit 0 publishes the fresh root and reports
`verified: true`. Exit 1 reports `verified: false` and an error, with staged
files cleaned up. An existing output root is rejected. Exact rerender QA still
uses the producer's pinned renderer environment. The 26 November packet uses
Pillow 12.0.0 and the Arial font hash in its manifest. The receiver needs no
producer font.

The checked-in config pins the actual Arial font hash. Use the verified input
archive on another platform; do not silently substitute a font/runtime and call
the resulting bytes the same dataset. A new renderer requires a new snapshot.

For D22, OCR's `--root` is the directory holding the declared PNG paths:

```sh
PYTHONPATH=src python -m vietdoc.pipeline.ocr.handoff --root RECEIVER/dataset --manifest RECEIVER/dataset/manifest.json --output-dir NEW_OCR --model-root LOCAL_OCR_MODELS --max-manifest-samples 160 --artifact-version 2
```

Current token profile is OCR 6784 / input 7424 / output 1280 / sequence 8704;
measure the actual population, especially 30-row cases. Training clearance, consumer
ACK, independent image/content/lineage review and Lead approval stay separate.
