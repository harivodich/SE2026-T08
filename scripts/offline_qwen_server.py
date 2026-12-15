"""VietDoc CPU worker. Only the supervised loopback llama.cpp server receives OCR."""
from dataclasses import replace
import hashlib
import json
import os
import sys
import time
from urllib.request import build_opener, ProxyHandler, Request, HTTPRedirectHandler

from vietdoc.contracts.ocr import OcrPage
from vietdoc.ml.compute_extractor import QwenComputeExtractor, NORMALIZER_VERSION
from vietdoc.ml.model_loading import Generation
from vietdoc.ml.ocr_adapter import build_prompt, business_schema
from vietdoc.ml.qwen_config import load_config, MLFailure
from vietdoc.ml.qwen_inference import QwenInference
from vietdoc.ml.qwen_dense_table import ALTERNATE, MIN_ROWS, PROJECTION, _header, dense_grid
from vietdoc.ml.qwen_evidence import _equal, _role, verify
from vietdoc.ml.qwen_table_recovery import COLUMNS
from vietdoc.pipeline.extraction.evidence_adapter import BoundEvidence
from vietdoc.pipeline.extraction.ocr_input import snapshot_page
from vietdoc.pipeline.extraction.table import NUMBER

VERSION = "qwen3-lora-gguf-q8.v4"
# Six fully grounded rows already remove 30 blocks from the CPU prompt.
MIN_COMPLETE_ROWS = 6
RETRY_FINISH_RESERVE = 2.0


def prompt_page(page, prepared, document_type):
    """Only shorten the CPU prompt. Final verification still gets the original page."""
    if not isinstance(page, OcrPage) or len(page.blocks) < MIN_COMPLETE_ROWS * len(COLUMNS):
        return page
    page.validate_against(prepared)
    observed, raw, metadata, _, _ = verify({"items": []}, page, prepared, document_type=document_type)
    fields = {field["path"]: field for field in metadata}
    omit = set()
    context = set()
    for row in raw.get("item_recoveries", []):
        if row["method"] != "observed-five-header-ocr.v1" or set(row["fields"]) != set(COLUMNS):
            continue
        item = observed["items"][int(row["path"].rsplit("/", 1)[1])]
        ids = set()
        for key in COLUMNS:
            field = fields[row["path"] + "/" + key]
            regions = field["source_regions"]
            if (item[key] is None or "OCR_TABLE_RECOVERED" not in field["review_flags"]
                    or len(regions) != 1 or len(regions[0]["ocr_block_ids"]) != 1):
                break
            ids.add(regions[0]["ocr_block_ids"][0])
        if len(ids) == len(COLUMNS) and ids.isdisjoint(omit):
            if not omit:
                context = ids
            omit.update(ids)
    if len(omit) < MIN_COMPLETE_ROWS * len(COLUMNS):
        return page
    # A split heading can leave the first row alone in a shortened prompt.
    # Preserve one complete row as column context, never as a source of replacements.
    if len(omit) >= (MIN_COMPLETE_ROWS + 1) * len(COLUMNS):
        start = next(i for i, b in enumerate(page.blocks) if b.block_id in context)
        prefix = page.blocks[:start]
        if (not set(COLUMNS).issubset(_header(b) for b in prefix)
                and sum(bool(NUMBER.fullmatch(b.text.strip())) for b in prefix) >= 3):
            omit.difference_update(context)
    kept = tuple(b for b in page.blocks if b.block_id not in omit)
    if not kept or len(kept) + len(omit) != len(page.blocks):
        return page
    return replace(page, blocks=kept)


def prompt_projection(page, prepared, document_type, *, alternate=False):
    if not alternate:
        short = prompt_page(page, prepared, document_type)
        if short is not page:
            return short, "cpu-complete-ocr-rows.v1"
    if isinstance(page, OcrPage) and len(page.blocks) >= 4 * MIN_ROWS:
        grid = dense_grid(snapshot_page(page, prepared), BoundEvidence(page, prepared), _role,
                          alternate=alternate)
        if grid:
            omit = grid.omit
            kept = tuple(b for b in page.blocks if b.block_id not in omit)
            if kept and len(kept) + len(omit) == len(page.blocks):
                return replace(page, blocks=kept), ALTERNATE if alternate else PROJECTION
    return page, None


def local_only(event, args):
    if event in ("socket.connect", "socket.getaddrinfo"):
        host = args[1][0] if event == "socket.connect" else args[0]
        if host not in ("127.0.0.1", "::1", "localhost", None):
            raise OSError("Offline mode requires loopback")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def grammar(schema):
    """Use the training key order. Never let nullable leaves become nested objects."""
    definitions = schema["$defs"]

    def object_rule(name):
        obj = definitions[name]
        fields = []
        for key in obj["required"]:
            ref = obj["properties"][key]["$ref"].split("/")[-1]
            rule = {"NullableText": "text", "NullableDecimal": "decimal",
                    "NullableTime": "clock", "NullableDate": "date", "Items": "items"}[ref]
            fields.append(json.dumps(json.dumps(key) + ":") + " " + rule)
        return '"{" ' + ' "," '.join(fields) + ' "}"'

    maximum = definitions["Items"]["maxItems"]
    return "\n".join([
        "root ::= " + object_rule(schema["$ref"].split("/")[-1]),
        "row ::= " + object_rule("LineItem"),
        'items ::= "[" (row ("," row){0,' + str(maximum - 1) + '})? "]"',
        r'text ::= "null" | "\"" ([^"\\\x00-\x1F] | "\\" ["\\/bfnrt])* "\""',
        r'decimal ::= "null" | "\"" ("0" | [1-9] [0-9]*) ("." [0-9]+)? "\""',
        r'date ::= "null" | "\"" [0-9]{4} "-" [0-9]{2} "-" [0-9]{2} "\""',
        r'clock ::= "null" | "\"" [0-9]{2} ":" [0-9]{2} (":" [0-9]{2})? "\""',
    ])


class PinnedTokenizer:
    def __init__(self, root):
        from jinja2.sandbox import ImmutableSandboxedEnvironment
        from tokenizers import Tokenizer
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        cfg = json.loads((root / "tokenizer_config.json").read_bytes())
        self.all_special_tokens = [v["content"] for v in cfg["added_tokens_decoder"].values() if v["special"]]
        self.template = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True).from_string(
            cfg["chat_template"])

    def encode(self, text, *, add_special_tokens=False):
        return self.tokenizer.encode(text, add_special_tokens=add_special_tokens).ids

    def apply_chat_template(self, messages, *, tokenize, add_generation_prompt, enable_thinking, return_dict):
        if not (tokenize and add_generation_prompt) or enable_thinking or return_dict:
            raise ValueError("Unsupported prompt settings")
        return self.encode(self.template.render(messages=messages, add_generation_prompt=True,
                                                enable_thinking=False))


class CpuLoader:
    def __init__(self, root, pins):
        self.config = load_config(root / "config.yaml")
        if not self.config.execution_enabled:
            raise ValueError("Disabled model")
        self.tokenizer = PinnedTokenizer(root)
        self.pins = pins
        self.client = build_opener(ProxyHandler({}), NoRedirect())
        self.ready = True

    def close(self):
        self.ready = False

    def generate(self, page, prepared, provenance, document_type, *, deadline):
        started = time.monotonic()
        projected, projection = prompt_projection(page, prepared, document_type)
        first = self._generate(page, prepared, provenance, document_type, projected, projection, deadline)
        if projection != PROJECTION:
            return first
        grid = dense_grid(snapshot_page(page, prepared), BoundEvidence(page, prepared), _role)
        if not grid or not grid.anchors:
            return first
        # Only retry a schema-valid but unconfirmed role assignment. Both
        # attempts share one deadline. Keep the entire winning output intact.
        validator = QwenInference(self)
        schema = business_schema(self.config, document_type)

        def candidate(generation):
            result = validator.validate_generation(generation, document_type, schema)
            return json.loads(generation.raw) if result.error is None else None

        original = candidate(first)
        if not original:
            return first
        columns_ok, first_ok = grid.confirmation(original["items"], _equal)
        if columns_ok and first_ok:
            return first
        # A confirmed table may still lack the first row. Leave time to return
        # its existing OCR evidence if the optional second request times out.
        retry_deadline = deadline - RETRY_FINISH_RESERVE if columns_ok else deadline
        now = time.monotonic()
        if now >= deadline:
            raise MLFailure("TIMEOUT", "generation")
        if retry_deadline - now < 1.25 * (now - started):
            return first
        tail, mode = prompt_projection(page, prepared, document_type, alternate=True)
        if mode != ALTERNATE:
            return first
        try:
            second = self._generate(page, prepared, provenance, document_type, tail, mode, retry_deadline)
            revised = candidate(second)
            if not revised and columns_ok:
                raise MLFailure("MODEL_OUTPUT_INVALID", "generation")
        except MLFailure as exc:
            if not columns_ok or exc.code not in ("TIMEOUT", "MODEL_OUTPUT_INVALID"):
                raise
            finished = time.monotonic()
            if finished >= deadline:
                raise MLFailure("TIMEOUT", "generation") from exc
            return replace(first, seconds=finished - started,
                           provenance=dict(first.provenance, retry_error=exc.code))
        if not revised:
            if time.monotonic() >= deadline:
                raise MLFailure("TIMEOUT", "generation")
            return first
        old = verify(original, page, prepared, document_type=document_type, projection=projection)[0]
        new, _, _, issues, _ = verify(revised, page, prepared, document_type=document_type, projection=mode)
        finished = time.monotonic()
        if finished >= deadline:
            raise MLFailure("TIMEOUT", "generation")
        if (any(i["code"] == "TABLE_PROJECTION_UNCONFIRMED" for i in issues)
                or len(new["items"]) < len(old["items"])
                or any(new.get(k) != v for k, v in old.items() if k != "items" and v is not None)):
            if columns_ok:
                return replace(first, seconds=finished - started,
                               provenance=dict(first.provenance, retry_error="RETRY_REJECTED"))
            return first
        return replace(second, seconds=finished - started,
                       provenance=dict(second.provenance, first_prompt_sha256=first.provenance["prompt_sha256"],
                                       first_input_tokens=first.input_tokens, first_output_tokens=first.output_tokens))

    def _generate(self, page, prepared, provenance, document_type, projected, projection, deadline):
        prompt = build_prompt(projected, prepared, provenance, document_type, self.config, self.tokenizer)
        source = dict(prompt.provenance)
        if projected is not page:
            source["projection"] = projection
            source["projected_page_sha256"] = source.get("original_ocr_sha256")
            source["original_ocr_sha256"] = hashlib.sha256(json.dumps(
                page.to_dict(), ensure_ascii=False, allow_nan=False, separators=(",", ":"),
                sort_keys=True).encode()).hexdigest()
            source["omitted_blocks"] = len(page.blocks) - len(projected.blocks)
        body = dict(prompt=list(prompt.input_ids), n_predict=self.config.max_new_tokens,
                    temperature=0, stream=False, cache_prompt=False,
                    grammar=grammar(business_schema(self.config, document_type)))
        request = Request("http://127.0.0.1:8915/completion", data=json.dumps(body).encode(),
                          headers={"Content-Type": "application/json",
                                   "Authorization": "Bearer " + os.environ["LLAMA_API_KEY"]})
        start = time.monotonic()
        if start >= deadline:
            raise MLFailure("TIMEOUT", "generation")
        try:
            with self.client.open(request, timeout=deadline - start) as response:
                result = json.loads(response.read(1024 * 1024))
            if time.monotonic() >= deadline:
                raise MLFailure("TIMEOUT", "generation")
            if (not isinstance(result, dict) or result.get("truncated") is not False
                    or result.get("stop_type") != "eos"
                    or not isinstance(result.get("content"), str)
                    or type(result.get("tokens_predicted")) is not int
                    or not 0 < result["tokens_predicted"] <= self.config.max_new_tokens):
                raise MLFailure("MODEL_OUTPUT_INVALID", "generation")
        except MLFailure:
            raise
        except TimeoutError:
            raise MLFailure("TIMEOUT", "generation") from None
        except (OSError, ValueError, KeyError, TypeError):
            raise MLFailure("GENERATION_FAILED", "generation") from None
        return Generation(result["content"], "stop", len(prompt.input_ids), result["tokens_predicted"],
                          time.monotonic() - start, dict(self.pins, ocr=source,
                          prompt_sha256=hashlib.sha256(json.dumps(prompt.input_ids).encode()).hexdigest(),
                          device="cpu", decoder="llama.cpp-gbnf-v1"))


class CpuExtractor(QwenComputeExtractor):
    """Preserve the same strict raw JSON checks and evidence matching as Qwen on CUDA."""
    version = VERSION

    def __init__(self, release):
        self.release = release
        self.loader = None

    def load(self):
        pins = json.loads(self.release.file("extractor.json").read_bytes())
        if (pins["gguf_sha256"] != os.environ["VIETDOC_GGUF_SHA256"]
                or pins["quantization"] != "Q8_0" or pins["projections"] != 112
                or pins["training_pins"]["config-sha256"] != hashlib.sha256(
                    self.release.file("config.yaml").read_bytes()).hexdigest()):
            raise ValueError("Mismatched CPU model")
        self.loader = CpuLoader(self.release.root, pins)


if __name__ == "__main__":
    sys.addaudithook(local_only)
    import uvicorn
    from vietdoc.entrypoints.api.app import create_app
    from vietdoc.entrypoints.api.settings import Settings
    from vietdoc.pipeline.composition import ManagedPipeline
    settings = Settings.from_env()
    pipeline = ManagedPipeline(os.environ["VIETDOC_PIPELINE_MANIFEST_ID"],
                               extractor_factory=CpuExtractor, extractor_version=VERSION,
                               ocr_artifact_version=2, normalizer_version=NORMALIZER_VERSION)
    uvicorn.run(create_app(settings, pipeline), host="127.0.0.1", port=8914, access_log=False)
