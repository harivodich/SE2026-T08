"""Build an offline CPU copy of the verified VietDoc Qwen3-1.7B LoRA release."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from scripts.ci.acceptance import MAINTENANCE_BASELINE
from vietdoc.ml.compute_extractor import QwenComputeExtractor
from vietdoc.ml.model_provision import verify_snapshot
from vietdoc.ml.qwen_config import load_config


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def archived_v1(repo):
    """The input kit is always R5, even when a newer release qualifies."""
    data = (repo / "docs/reviews/v1-acceptance/index-r5.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != MAINTENANCE_BASELINE:
        raise ValueError("Unexpected R5 acceptance index")
    return json.loads(data)


def verify(kit, repo):
    pins = archived_v1(repo)["candidate_pins"]
    config = load_config(kit / "config.yaml", repo)
    base = kit / "base" / config.revision
    if (digest(kit / "config.yaml") != pins["config-sha256"]
            or digest(base / "manifest.json") != pins["snapshot-manifest-sha256"]):
        raise ValueError("Unexpected base snapshot or training configuration")
    verify_snapshot(base)
    extractor = QwenComputeExtractor(None, config=kit / "config.yaml", snapshot=base,
        config_sha256=pins["config-sha256"], snapshot_manifest_sha256=pins["snapshot-manifest-sha256"],
        run_dir=kit / "run", run_manifest_sha256=pins["run-manifest-sha256"])
    extractor._verify_adapter(config)
    return base, pins


def metadata(writer, base, cfg):
    import gguf
    writer.add_name("VietDoc Qwen3 1.7B LoRA")
    writer.add_context_length(cfg["max_position_embeddings"])
    writer.add_embedding_length(cfg["hidden_size"])
    writer.add_feed_forward_length(cfg["intermediate_size"])
    writer.add_block_count(cfg["num_hidden_layers"])
    writer.add_head_count(cfg["num_attention_heads"])
    writer.add_head_count_kv(cfg["num_key_value_heads"])
    writer.add_layer_norm_rms_eps(cfg["rms_norm_eps"])
    writer.add_rope_freq_base(float(cfg["rope_theta"]))
    writer.add_key_length(cfg["head_dim"])
    writer.add_value_length(cfg["head_dim"])
    writer.add_file_type(1)
    tok = json.loads((base / "tokenizer.json").read_bytes())
    vocab = tok["model"]["vocab"]
    tokens = [f"[PAD{i}]" for i in range(cfg["vocab_size"])]
    types = [gguf.TokenType.UNUSED] * len(tokens)
    for token, idx in vocab.items():
        tokens[idx], types[idx] = token, gguf.TokenType.NORMAL
    for token in tok["added_tokens"]:
        idx = token["id"]
        tokens[idx] = token["content"]
        types[idx] = gguf.TokenType.CONTROL if token["special"] else gguf.TokenType.USER_DEFINED
    writer.add_tokenizer_model("gpt2")
    writer.add_tokenizer_pre("qwen2")
    writer.add_token_list(tokens)
    writer.add_token_types(types)
    writer.add_token_merges([" ".join(m) for m in tok["model"]["merges"]])
    writer.add_eos_token_id(cfg["eos_token_id"])
    writer.add_bos_token_id(cfg["bos_token_id"])
    writer.add_pad_token_id(cfg["bos_token_id"])
    writer.add_add_bos_token(False)


def convert(base, adapter, dest):
    import gguf
    import numpy as np
    from safetensors.numpy import load_file

    cfg = json.loads((base / "config.json").read_bytes())
    opts = json.loads((adapter / "adapter_config.json").read_bytes())
    weights = load_file(adapter / "adapter_model.safetensors")
    mapping = gguf.get_tensor_name_map(gguf.MODEL_ARCH.QWEN3, cfg["num_hidden_layers"])
    writer = gguf.GGUFWriter(dest, "qwen3", use_temp_file=True)
    metadata(writer, base, cfg)
    merged = 0
    for shard in sorted(base.glob("model-*.safetensors")):
        with shard.open("rb") as stream:
            length = int.from_bytes(stream.read(8), "little")
            entries = json.loads(stream.read(length))
        for name, spec in entries.items():
            if name == "__metadata__":
                continue
            key = mapping.get_name(name, try_suffixes=(".weight",))
            if not key or spec["dtype"] != "BF16":
                raise ValueError(f"Unsupported tensor {name}")
            data = np.memmap(shard, mode="r", dtype="<u2", offset=8 + length + spec["data_offsets"][0],
                             shape=tuple(spec["shape"]))
            target = np.empty(data.shape, dtype=np.float32 if data.ndim == 1 else np.float16)
            prefix = "base_model.model." + name.removesuffix(".weight")
            a = weights.pop(prefix + ".lora_A.weight", None)
            if a is not None:
                b = weights.pop(prefix + ".lora_B.weight")
                merged += 1
            # Expand BF16 in slices, including the 600 MiB embedding table.
            for i in range(0, len(data), 1024):
                rows = (data[i:i+1024].astype(np.uint32) << 16).view(np.float32)
                if a is not None:
                    rows += (opts["lora_alpha"] / opts["r"]) * (b[i:i+1024] @ a)
                target[i:i+1024] = rows
            if not np.isfinite(target).all():
                raise ValueError(f"Nonfinite tensor {name}")
            writer.add_tensor(key, target)
            del data, target
    if weights or merged != 4 * cfg["num_hidden_layers"]:
        raise ValueError("Incomplete LoRA application")
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()
    return merged


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument("quantizer", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.suffix != ".gguf" or args.output.exists() or args.output.with_suffix(".json").exists():
        raise FileExistsError(args.output)
    base, pins = verify(args.kit, Path(__file__).resolve().parents[1])
    print("Base and checkpoint verified", flush=True)
    adapter = args.kit / "run/checkpoint/adapter"
    # GGUFWriter also creates a spool file. Keep it beside the output, off the system drive.
    tempfile.tempdir = str(args.output.parent.resolve())
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        fp16 = Path(tmp) / "merged.gguf"
        count = convert(base, adapter, fp16)
        print(f"Applied LoRA to {count} projections", flush=True)
        quant = Path(tmp) / "cpu.gguf"
        subprocess.run([args.quantizer, fp16, quant, "Q8_0", "6"], check=True)
        result = dict(training_pins=pins, adapter_sha256=digest(adapter / "adapter_model.safetensors"),
                      projections=count, quantization="Q8_0", gguf_sha256=digest(quant))
        quant.rename(args.output)
        args.output.with_suffix(".json").write_text(json.dumps(result, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
