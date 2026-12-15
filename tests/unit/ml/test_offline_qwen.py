"""CPU demo must fail closed without downloading models or returning fixtures."""
from io import BytesIO
from contextlib import ExitStack
import json
from pathlib import Path
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import offline_qwen as launcher
from scripts import offline_qwen_server as cpu


@pytest.mark.parametrize("busy", [8913, 8914, 8915])
def test_busy_port_stops_before_hashing_or_opening_another_demo(tmp_path, monkeypatch, busy):
    from unittest.mock import MagicMock

    def bind(addr):
        if addr == ("127.0.0.1", busy):
            raise OSError("in use")

    sock = MagicMock()
    sock.return_value.__enter__.return_value.bind.side_effect = bind
    monkeypatch.setattr(launcher, "socket", SimpleNamespace(socket=sock))
    monkeypatch.setattr("sys.argv", ["offline_qwen.py", str(tmp_path)])
    monkeypatch.setattr(launcher, "verify_bundle", Mock(side_effect=AssertionError))
    monkeypatch.setattr(launcher.webbrowser, "open", Mock(side_effect=AssertionError))
    with pytest.raises(SystemExit, match=str(busy)):
        launcher.main()
    assert not (tmp_path / "runtime").exists()


@pytest.mark.parametrize("ready_after", [207, None])
def test_ocr_startup_allows_cold_load_but_stops_waiting(tmp_path, monkeypatch, ready_after):
    elapsed = [0.0]
    def advance(seconds):
        elapsed[0] += seconds

    def probe(url, timeout):
        assert 0 < timeout <= 2
        if ready_after and elapsed[0] >= ready_after:
            return BytesIO(b'{"status":"READY"}')
        raise ConnectionRefusedError()

    child = Mock()
    child.poll.return_value = None
    monkeypatch.setattr(launcher.subprocess, "Popen", Mock(return_value=child))
    monkeypatch.setattr(launcher, "build_opener", lambda *_: SimpleNamespace(open=probe))
    monkeypatch.setattr(launcher, "time", SimpleNamespace(monotonic=lambda: elapsed[0], sleep=advance))
    with ExitStack() as stack:
        args = stack, tmp_path, "ocr", ["worker"], {}, "http://127.0.0.1:8914/health/ready", "READY"
        if ready_after:
            assert launcher.start(*args) is child
            assert elapsed[0] == ready_after
        else:
            with pytest.raises(RuntimeError, match="not ready"):
                launcher.start(*args)
            assert 207 < elapsed[0] <= 480
    child.terminate.assert_called_once()


def test_offline_model_disables_both_prompt_reuse_and_session_ram_cache(tmp_path):
    command = launcher.model_command(tmp_path)
    assert "--no-cache-prompt" in command
    assert command[command.index("--cache-ram") + 1] == "0"
    assert command[command.index("--host") + 1] == "127.0.0.1"
    assert command[command.index("--port") + 1] == "8915"
    assert "--offline" in command
    assert command[command.index("-ngl") + 1] == "0"


@pytest.mark.parametrize("kind", ["invoice", "receipt"])
def test_cpu_dense_prompt_preserves_partial_rows_and_original_evidence(kind):
    from test_qwen_evidence import page
    from vietdoc.contracts.ocr import ImageInfo, PreparedPage
    from vietdoc.ml.qwen_evidence import verify

    cols = (.05, .20, .45, .63, .80)
    headers = ("SL", "Tên hàng", "Đơn giá", "Đơn vị", "Thành tiền")
    blocks = [("Thông tin", .1, .01)] + [(v, x, .08) for v, x in zip(headers, cols)]
    for i in range(12):
        row = ("2", f"Mực {i}", "1000", "hộp", "2000")
        blocks.extend((v, x, .16 + i * .06) for x, v in zip(cols, row) if i != 2 or v != "hộp")
    original = page(*blocks, ("Tổng tiền: 24000", .45, .93))
    info = ImageInfo(100, 100, "RGB", "uint8")
    prep = PreparedPage(0, info, info, "test", "available", ((1,0,0),(0,1,0),(0,0,1)), None)
    reduced = cpu.prompt_page(original, prep, kind)
    assert [b.text for b in reduced.blocks] == [
        "Thông tin", *headers, "2", "Mực 2", "1000", "2000", "Tổng tiền: 24000"]
    payload, _, fields, issues, _ = verify({"items": []}, original, prep, document_type=kind)
    assert len(payload["items"]) == 12
    assert payload["items"][2]["unit"] is None
    assert any(i["code"] == "OCR_TABLE_RECOVERED" for i in issues)
    by_path = {f["path"]: f for f in fields}
    assert by_path["/items/0/quantity"]["source_regions"][0]["ocr_block_ids"] == ["b6"]
    assert cpu.prompt_page(reduced, prep, kind) is reduced
    no_header = page(*blocks[6:])
    assert cpu.prompt_page(no_header, prep, kind) is no_header

    # Six complete rows are enough. A partial row never counts toward the limit.
    short = page(*blocks[:6 + 6 * 5 - 1])
    assert cpu.prompt_page(short, prep, kind) is short
    medium = page(*blocks[:6 + 7 * 5 - 1])
    assert [b.text for b in cpu.prompt_page(medium, prep, kind).blocks] == [
        "Thông tin", *headers, "2", "Mực 2", "1000", "2000"]


@pytest.mark.parametrize("touching", [True, False])
def test_cpu_split_header_preserves_one_context_row_only_for_unresolved_values(touching):
    from test_qwen_evidence import page
    from vietdoc.contracts.ocr import ImageInfo, PreparedPage

    xs = (.03, .18, .34, .50, .65)
    blocks = [(v, x, .10) for v, x in zip(("Số", "Tên hàng", "Đơn giá", "Thành tiền", "Đơn vị"), xs)]
    blocks.append(("lượng", .03, .135))
    for i in range(10):
        row = ("4", f"Vở {i}", "3000", "12000", "cái")
        y = .171 if touching and not i else .18 + .06 * i
        blocks.extend((v, x, y) for v, x in zip(row, xs))
    original = page(*blocks)
    info = ImageInfo(100, 100, "RGB", "uint8")
    prep = PreparedPage(0, info, info, "test", "available", ((1,0,0),(0,1,0),(0,0,1)), None)
    reduced = cpu.prompt_page(original, prep, "receipt")
    assert reduced.blocks == original.blocks[:16 if touching else 6]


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
