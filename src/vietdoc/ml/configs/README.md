# Training configs

Runtime train dùng Pillow12.0.0 và PyYAML6.0.2 như native OCR (PaddleX yêu cầu đúng pin PyYAML này) để có thể cài chung khi kiểm
actual Qwen compute. Data renderer10.2.0 vẫn ở môi trường riêng; không rerender
hoặc đổi pin của các snapshot/evidence lịch sử theo thay đổi dependency này.

Cập nhật 26/11/2026: đã chạy D22 một epoch (24 eligible samples/6 updates),
checkpoint/reload và dev B0/M0/M1; xem [acceptance hiện hành](../../../../docs/team/AI-2/2026-11-26-model-dev-acceptance.md).
Model chưa đạt raw-schema/quality để bật serving. Các mô tả M1.2 dưới đây là
lịch sử 24/11, không dùng để kết luận training hiện chưa chạy.

Model đã được người dùng chọn ngày 23/11/2026: `Qwen/Qwen3-1.7B`
kết hợp PEFT (LoRA/QLoRA), theo [ADR-0005](../../../../docs/adr/0005-model-spike.md).

Config của experiment cần pin model/tokenizer revision, schema, dataset
manifest, seed, image/token budget và training settings; thêm target modules,
rank/alpha/dropout, precision/quantization và checkpoint rules. LoRA hay QLoRA cùng
GPU config cụ thể còn chờ G0 measured smoke; chưa có runnable training config
trong folder này. Không ghi token, máy cá nhân hoặc weights vào Git.

[qwen-g0.yaml](qwen-g0.yaml) dùng profile `ocr_text_layout_v1`: chỉ OCR text/layout từ AI-1 + instruction, không nhận ảnh. M1.2 đã có config consumer, OCR adapter, local verified loader và CLI `python -m vietdoc.ml.qwen_smoke --help`. Execution trong file vẫn tắt; native inference đã chạy trong Docker với artifact-local budget override (4/4 JSON/schema PASS), nhưng semantic extraction chưa nghiệm thu; training chưa chạy. YAML reader cần optional PyYAML; API `QwenConfig.from_mapping` không cần package này. Xem [handoff M1.2](../../../../docs/team/AI-2/2026-11-24-qwen3-inference-handoff.md).

Local training configs may explicitly select
`input.ocr_context.serialization_version: vietdoc_ocr_context_v2`; absent means
legacy v1. V2 uses prompt `qwen3-business-json.v3`, ordered arrays with unchanged
text and canonical normalized quads rounded half-up to integers /1000 (maximum
coordinate error 0.0005). Geometry is a prompt hint; original artifact hashes,
null reasons and unreadable diagnostics are retained. Original metadata and
strict business validators are unchanged. Dataset/prompt hashes differ from v1;
v1 adapters do not establish v2 parity. Use the same explicit serialization and
budgets for training and any later offline adapter evaluation; serving stays off.

For an opt-in prompt experiment, set `input.ocr_context.serialization_version`
to `vietdoc_ocr_context_v3` in a separate experiment config. This selects
`qwen3-business-json.v4` while retaining the v2 compact OCR projection and its
source hashes. It adds table-column, tender/total, missing-value and canonical
format instructions; it does not establish extraction quality. Start any
authorized comparison with the unadapted M0 model. Existing adapter checkpoints
remain bound to their original config, serialization and prompt pins and are
rejected with this selector; do not alter their pins to bypass compatibility.
Historical D22 generation also pins source hashes and requires its original
checkout; scoring-only replay remains separate. Default settings remain unchanged.

For a separate schema-output experiment, `vietdoc_ocr_context_v4` selects
`qwen3-business-json.v5`. It retains the compact OCR projection and v4's
extraction instructions, adding explicit date/decimal examples and concise
completion guidance. Existing prompt versions and checkpoint pins remain unchanged;
this instruction alone is not evidence of model quality or schema compliance.

`training_g0.require_full_epoch: true` requires enough optimizer-step budget and
visits every eligible sample exactly once without wrapping the last microbatch.
Loss accumulation takes the mean over supervised causal tokens in each update.
Run manifests record per-sample visits and exclusions. Checkpoints are verified
adapter snapshots with optimizer summaries, **not exact resumable training state**.
## Bounded V1 development profiles

`vietdoc_ocr_context_v5` selects prompt `qwen3-business-json.v6`. It retains
validated empty OCR as `no_detections`/`unreadable` input status and still requires
actual generation and strict raw schema validation. Earlier profiles retain their
empty-OCR rejection behavior. Empty OCR is excluded and counted in full-JSON
training; it never turns source gold into an all-null target.

G0 permits at most 400 optimizer updates per explicitly enabled run. The checked-in
configuration remains disabled. `require_full_epoch` runs exactly one epoch;
`max_optimizer_steps` is its cap, not an instruction to repeat that epoch. A
matched-update experiment must verify actual `steps_completed` for each arm.

The offline OCR producer keeps a 20-sample default, with an explicit maximum 1000
and a 4 MiB manifest cap. Explicit large bridge batches have a bounded aggregate
report; the reader accepts at most 1000 members in a 4 MiB index. Per-sample JSON
retains its 1 MiB cap. Neither setting removes hash, contract or provenance checks.

The optional `.[grammar]` extra pins XGrammar 0.2.9 and apache-tvm-ffi 0.1.11.
An explicitly selected `--decoding-profile xgrammar-json-schema.v1` constrains
token generation with the original receipt/invoice schemas. Its release must pin
the same `decoding_profile` in `extractor.json` and select extractor version
`qwen3-schema-guided-local.v1`. Historical releases keep `greedy.v1` and their
existing extractor version. No checkpoint or training-config identity is rewritten.

Each generation receives a fresh grammar matcher. Original strict JSON/schema
validation, evidence checks, deadlines and output-token limits still apply; there
is no output repair or retry. XGrammar 0.2.9 does not enforce every combination
of string pattern and length constraints, so constrained generation alone is not
schema acceptance or evidence of extraction quality. Record the decoder profile,
library versions and actual dev results before promoting a candidate.
Decoder loading also checks the native mask kernel before reporting readiness.
Linux CUDA execution needs a working C compiler and matching Python development
headers for Triton's JIT; installing the Python wheels alone does not establish
runtime readiness.

Source policy `schema-canonical-decimal-preserved.v2` adds the owner-approved
headerless model-role mode described in `pipeline/extraction/SPEC.md`. Candidate
`pipeline.json` must pin this new normalizer identity. Do not rewrite old release
manifests or reuse their acceptance: frozen historical v1 bundles retain their
original source. Numeric canonical values, source-row checks, mandatory review
and all quality floors remain enforced.
