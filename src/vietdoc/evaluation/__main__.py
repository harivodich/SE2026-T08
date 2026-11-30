"""Run: python -m vietdoc.evaluation --help."""
import argparse
import json
from pathlib import Path

from .scalar_ocr import evaluate_files, markdown


def main():
    parser = argparse.ArgumentParser(description='Offline scalar/OCR evaluator (no inference)')
    parser.add_argument('--root', type=Path, required=True, help='asset root (D1.2: repository root)')
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--gold-mode', choices=('renderer', 'annotated'), default='renderer',
                        help='renderer enforces semantic validation; annotated explicitly marks other sources unvalidated')
    parser.add_argument('--predictions', type=Path)
    parser.add_argument('--candidate', action='append', default=[], metavar='NAME=PATH',
                        help='D3.2 mode; repeat for B0/M0/M1 or fixture; cannot combine --predictions')
    parser.add_argument('--diagnostics', action='append', default=[], metavar='NAME=PATH',
                        help='optional AI2 OCR companion for a matching --candidate; retained as diagnostics only')
    parser.add_argument('--manifest-sha256', help='expected SHA-256 of the original dev manifest')
    parser.add_argument('--prediction-sha256', action='append', default=[], metavar='NAME=SHA256',
                        help='expected SHA-256 of each named --candidate')
    parser.add_argument('--dev-only', action='store_true', help='score only dev IDs in pinned candidate mode')
    parser.add_argument('--rehearsal-protocol', type=Path, help='preflight this protocol before scoring dev')
    parser.add_argument('--rehearsal-protocol-sha256', help='expected SHA-256 received separately')
    parser.add_argument('--output', type=Path, required=True, help='new output directory; never overwritten')
    args = parser.parse_args()
    rehearsal = args.rehearsal_protocol is not None or args.rehearsal_protocol_sha256 is not None
    if rehearsal and not (args.rehearsal_protocol and args.rehearsal_protocol_sha256
                          and args.candidate and args.dev_only and args.gold_mode == 'renderer'):
        parser.error('rehearsal requires both protocol options, --candidate, --dev-only and renderer gold mode')
    if args.candidate:
        from .extended import evaluate_files as extended_files, write_bundle
        import re
        candidates = {}
        for value in args.candidate:
            name, sep, path = value.partition('=')
            if not sep or not re.fullmatch(r'[A-Za-z0-9_-]+', name) or name in candidates:
                parser.error('candidate must be unique safe NAME=PATH')
            candidates[name] = Path(path)
        if args.predictions:
            parser.error('use --candidate OR --predictions')
        diagnostics = {}
        for value in args.diagnostics:
            name, sep, path = value.partition('=')
            if not sep or name not in candidates or name in diagnostics:
                parser.error('diagnostics must be unique NAME=PATH for an existing candidate')
            diagnostics[name] = Path(path)
        prediction_pins = {}
        for value in args.prediction_sha256:
            name, sep, digest = value.partition('=')
            if not sep or name not in candidates or name in prediction_pins:
                parser.error('prediction SHA-256 must be unique NAME=SHA256 for an existing candidate')
            prediction_pins[name] = digest
        if rehearsal:
            from .final_protocol import rehearse
            try:
                bundle = rehearse(
                    args.root, args.rehearsal_protocol, protocol_sha256=args.rehearsal_protocol_sha256,
                    manifest_path=args.manifest, manifest_sha256=args.manifest_sha256,
                    prediction_paths=candidates, prediction_sha256=prediction_pins or None,
                    diagnostics_paths=diagnostics,
                )
            except (OSError, ValueError) as error:
                parser.exit(1, f'{error}\n')
        else:
            bundle = extended_files(args.root, args.manifest, candidates, gold_mode=args.gold_mode,
                                    diagnostics_paths=diagnostics, manifest_sha256=args.manifest_sha256,
                                    prediction_sha256=prediction_pins or None, dev_only=args.dev_only)
        write_bundle(bundle, args.output)
        return
    if args.predictions is None:
        parser.error('--predictions or --candidate required')
    if args.diagnostics:
        parser.error('--diagnostics requires --candidate')
    if args.manifest_sha256 is not None or args.prediction_sha256 or args.dev_only:
        parser.error('development provenance options require --candidate')
    report = evaluate_files(args.root, args.manifest, args.predictions, gold_mode=args.gold_mode)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                                     allow_nan=False) + '\n', encoding='utf-8', newline='\n')
    (args.output / 'report.md').write_text(markdown(report), encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
