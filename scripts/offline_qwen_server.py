"""VietDoc CPU worker. Only the supervised loopback llama.cpp server receives OCR."""
import hashlib
import json
import os
import sys
import time
from urllib.request import build_opener, ProxyHandler, Request, HTTPRedirectHandler

from vietdoc.ml.compute_extractor import QwenComputeExtractor, NORMALIZER_VERSION
from vietdoc.ml.model_loading import Generation
from vietdoc.ml.ocr_adapter import build_prompt, business_schema
from vietdoc.ml.qwen_config import load_config, MLFailure

VERSION = "qwen3-lora-gguf-q8.v1"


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
        prompt = build_prompt(page, prepared, provenance, document_type, self.config, self.tokenizer)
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
                          time.monotonic() - start, dict(self.pins, ocr=prompt.provenance,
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
