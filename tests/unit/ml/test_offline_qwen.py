"""CPU demo must fail closed without downloading models or returning fixtures."""
from io import BytesIO
import json
from pathlib import Path
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import offline_qwen as launcher
from scripts import offline_qwen_server as cpu


def test_kit_pins_are_bound_to_the_original_r5_archive(tmp_path):
    from scripts.offline_qwen_convert import archived_v1

    root = Path(__file__).resolve().parents[3]
    relative = Path("docs/reviews/v1-acceptance/index-r5.json")
    archive = tmp_path / relative
    archive.parent.mkdir(parents=True)
    archive.write_bytes((root / relative).read_bytes())
    assert archived_v1(tmp_path)["candidate_id"] == "v1-r4-observed-header-dev"

    archive.write_bytes(archive.read_bytes() + b" ")
    with pytest.raises(ValueError, match="R5"):
        archived_v1(tmp_path)


def test_bundle_requires_all_pins_and_rejects_mutations(tmp_path):
    manifest = tmp_path / "bundle.json"
    manifest.write_text("{}")
    with pytest.raises(ValueError, match="Missing"):
        launcher.verify_bundle(tmp_path)
    pins = {}
    for name in launcher.REQUIRED:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(b"test")
        pins[name] = launcher.sha(path)
    manifest.write_text(json.dumps(pins))
    assert launcher.verify_bundle(tmp_path) == pins
    (tmp_path / "vietdoc.gguf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="vietdoc.gguf"):
        launcher.verify_bundle(tmp_path)


@pytest.mark.parametrize("change", [
    {"gguf_sha256": "b" * 64}, {"quantization": "Q4_0"}, {"projections": 111},
    {"training_pins": {"config-sha256": "c" * 64}},
])
def test_reject_incompatible_cpu_release_before_loading(tmp_path, monkeypatch, change):
    config = tmp_path / "config.yaml"
    config.write_bytes(b"example")
    pins = dict(gguf_sha256="a" * 64, quantization="Q8_0", projections=112,
                training_pins={"config-sha256": launcher.sha(config)})
    (tmp_path / "extractor.json").write_text(json.dumps(pins | change))
    monkeypatch.setenv("VIETDOC_GGUF_SHA256", pins["gguf_sha256"])
    loader = Mock()
    monkeypatch.setattr(cpu, "CpuLoader", loader)
    extractor = cpu.CpuExtractor(SimpleNamespace(root=tmp_path, file=tmp_path.joinpath))
    with pytest.raises(ValueError, match="Mismatched CPU model"):
        extractor.load()
    loader.assert_not_called()
    assert extractor.ready_reasons() == ["MODEL_LOAD_FAILED"]


@pytest.mark.parametrize("event,args", [
    ("socket.connect", (None, ("192.0.2.1", 443))),
    ("socket.getaddrinfo", ("example.invalid", 443)),
])
def test_local_only(event, args):
    with pytest.raises(OSError):
        cpu.local_only(event, args)
    cpu.local_only("socket.connect", (None, ("127.0.0.1", 8915)))


@pytest.mark.parametrize("kind", ["Receipt", "Invoice"])
def test_grammar_matches_selected_schema(kind):
    schema = json.loads(Path("specs/contracts/business.schema.json").read_bytes())
    schema["$ref"] = "#/$defs/" + kind
    root, row, items, *_ = cpu.grammar(schema).splitlines()
    for name, rule in [(kind, root), ("LineItem", row)]:
        keys = schema["$defs"][name]["required"]
        assert sorted(keys, key=rule.index) == keys
    assert "{0,29}" in items
    assert ("merchant_name" in root) == (kind == "Receipt")


@pytest.mark.parametrize("change,code", [
    ({}, None), ({"truncated": True}, "MODEL_OUTPUT_INVALID"),
    ({"tokens_predicted": True}, "MODEL_OUTPUT_INVALID"),
    ({"tokens_predicted": 11}, "MODEL_OUTPUT_INVALID"),
    ({"stop_type": "limit"}, "MODEL_OUTPUT_INVALID"),
])
def test_cpu_generation(monkeypatch, change, code):
    loader = object.__new__(cpu.CpuLoader)
    loader.client, loader.pins, loader.tokenizer = Mock(), {}, None
    loader.config = SimpleNamespace(max_new_tokens=10)
    prompt = SimpleNamespace(input_ids=(1, 2), provenance={})
    monkeypatch.setattr(cpu, "build_prompt", lambda *args: prompt)
    monkeypatch.setattr(cpu, "business_schema", lambda *args: {})
    monkeypatch.setattr(cpu, "grammar", lambda schema: "rule")
    monkeypatch.setenv("LLAMA_API_KEY", "unused")
    response = dict(tokens_predicted=2, truncated=False, stop_type="eos", content="{}")
    loader.client.open.return_value = BytesIO(json.dumps(response | change).encode())
    args = (None, None, None, "receipt")
    with pytest.raises(cpu.MLFailure, match="TIMEOUT"):
        loader.generate(*args, deadline=0)
    loader.client.open.assert_not_called()
    if code:
        with pytest.raises(cpu.MLFailure, match=code):
            loader.generate(*args, deadline=time.monotonic() + 10)
    else:
        loader.generate(*args, deadline=time.monotonic() + 10)
        request = loader.client.open.call_args.args[0]
        assert request.full_url == "http://127.0.0.1:8915/completion"
        assert json.loads(request.data)["prompt"] == [1, 2]
