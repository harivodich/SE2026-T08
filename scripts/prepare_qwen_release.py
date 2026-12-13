"""Build a separate CPU or CUDA release from the archived V1 kit. No downloads."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

from scripts.offline_qwen import RELEASE, REQUIRED, sha
from scripts.offline_qwen_convert import verify
from scripts.offline_qwen_server import VERSION
from vietdoc.ml.compute_extractor import NORMALIZER_VERSION, SCHEMA_VERSION
from vietdoc.ml.release_manifest import load_release
from vietdoc.pipeline.composition import checked_profile
from vietdoc.pipeline.ocr.paddle_adapter import CPU_NUMERIC_RECOGNITION, model_specs

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = "v1-r4-observed-header-dev"
CUDA = "local-qwen3-lora-v10"


def build(kit, output, *, cpu=False):
    base, pins = verify(kit, ROOT)
    index = json.loads((ROOT / "docs/reviews/v1-acceptance/index.json").read_bytes())
    if sha(kit / "models" / ORIGINAL / "manifest.json") != index["release_manifest_sha256"]:
        raise ValueError("Unexpected V1 model release")
    old = load_release(kit / "models", ORIGINAL)
    profile = json.loads(old.file("pipeline.json").read_bytes())
    profile["normalizer_version"] = NORMALIZER_VERSION
    selected = RELEASE if cpu else CUDA
    models = output / "models"
    target = models / selected
    models.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory(dir=models) as tmp:
        dest = Path(tmp) / selected
        dest.mkdir()
        if cpu:
            conversion = json.loads((output / "vietdoc.json").read_bytes())
            if (conversion["training_pins"] != pins or conversion["quantization"] != "Q8_0"
                    or conversion["projections"] != 112
                    or conversion["adapter_sha256"] != sha(kit / "run/checkpoint/adapter/adapter_model.safetensors")
                    or conversion["gguf_sha256"] != sha(output / "vietdoc.gguf")):
                raise ValueError("Unexpected LoRA conversion")
            profile.update(profile_version=12, recognition_profile=CPU_NUMERIC_RECOGNITION,
                           extractor_version=VERSION)
            shutil.copyfile(output / "vietdoc.json", dest / "extractor.json")
            shutil.copyfile(kit / "config.yaml", dest / "config.yaml")
            for name in ("tokenizer.json", "tokenizer_config.json"):
                shutil.copyfile(base / name, dest / name)
        else:
            shutil.copyfile(old.file("extractor.json"), dest / "extractor.json")
        for model, spec in model_specs(profile["recognition_profile"]).items():
            for name, expected in spec["files"].items():
                rel = f"ocr/{model}_infer/{name}"
                source = output / name if cpu and name in ("transformer.pth", "vgg-transformer.yml") else old.file(rel)
                (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, dest / rel)
                if sha(dest / rel) != expected:
                    raise ValueError(f"OCR checksum mismatch: {rel}")
        (dest / "pipeline.json").write_text(json.dumps(profile, sort_keys=True), encoding="utf8")
        files = [dict(path=p.relative_to(dest).as_posix(), size_bytes=p.stat().st_size, sha256=sha(p))
                 for p in sorted(dest.rglob("*")) if p.is_file()]
        manifest = dict(manifest_version=1, pipeline_manifest_id=selected, files=files)
        (dest / "manifest.json").write_text(json.dumps(manifest, sort_keys=True), encoding="utf8")
        checked_profile(load_release(Path(tmp), selected), extractor_version=VERSION if cpu else SCHEMA_VERSION,
                        ocr_artifact_version=2, normalizer_version=NORMALIZER_VERSION)
        dest.rename(target)
    return target


def install_cpu(output):
    files = set(REQUIRED)
    files.update(p.relative_to(output).as_posix() for p in (output / "llama").glob("*.dll"))
    for folder in ("src/vietdoc", "specs/contracts"):
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and path.suffix in (".py", ".json", ".yaml", ".yml", ".txt"):
                files.add(path.relative_to(ROOT).as_posix())
    files.add("scripts/offline_qwen.py")
    for relative in sorted(files):
        if relative.startswith(("scripts/", "specs/", "src/")):
            target = output / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as handle:
                handle.write((ROOT / relative).read_bytes())
    pins = {name: sha(output / name) for name in sorted(files)}
    with (output / "bundle.json").open("x", encoding="utf8") as stream:
        json.dump(pins, stream, indent=2)
    with (output / "Mo-VietDoc.cmd").open("xb") as stream:
        stream.write((ROOT / "scripts/Mo-VietDoc.cmd").read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cpu", action="store_true")
    args = parser.parse_args()
    if args.cpu:
        for name in ("src", "specs", "scripts", "Mo-VietDoc.cmd", "bundle.json"):
            if (args.output / name).exists():
                raise FileExistsError(name)
    release = build(args.kit, args.output, cpu=args.cpu)
    if args.cpu:
        install_cpu(args.output)
    print(release.name, sha(release / "manifest.json"))
