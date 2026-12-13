# SPEC — src/vietdoc/evaluation

## Purpose và owner

Independent evaluator Owner: Data; hai AI/Lead review.

## Đặt gì ở đây?

Fields/rows/OCR/geometry/evidence/reports; đọc frozen artifacts không production API

`ocr_recognition.py` so sánh riêng whole-observation recognizers: NFC giữ nguyên
case/dấu, missing prediction tính deletion, CER micro và macro theo document;
paired bootstrap lấy mẫu document. Không thay D3.1/D3.2 policy hoặc tự duyệt model.

D3.1 implementation: `scalar_ocr.py`, `policy.py`, CLI `python -m vietdoc.evaluation`.
Input envelope/definitions/version/review points ở [README](README.md).
Policy `d31-canonical-nfc-v1-proposed` chưa được AI-1/AI-2 duyệt; không thay production normalization.
D3.2 implementation: `matching.py`, `tables.py`, `evidence.py`, `extended.py`;
CLI thêm `--candidate NAME=PATH`. Các tên version policy lịch sử được giữ nguyên;
trạng thái nghiệm thu không suy từ tên version, xem [D32](D32.md).
Pinned development replay checks the original manifest and one file hash per
candidate before scoring. `--dev-only` selects dev IDs before loading assets.
`final_protocol.py` checks the SHA-256 pins of a separate final-evaluation file
inventory, including the running evaluator source. It emits a preflight receipt.
The optional CLI rehearsal applies those pins before scoring dev fixture data.
Known-score tests: `tests/unit/test_evaluation.py`, `tests/unit/test_evaluation_tables.py`.
V3 file entrypoints share `gold_validation.py`: renderer consumer semantic checks
in the Data environment, explicit annotated mode marked unvalidated otherwise.
Scoring core remains stdlib-only; `test_evaluation_boundary.py` covers both CLI/API
paths and normal/-O. Gold validation metadata does not certify pixels or approval.
V4 D3.2 adds metric support/exclusions, excluded-status cell diagnostics,
split/partition accounting and optional hash-bound AI2 OCR diagnostics via
`diagnostics.py`. Tests in `test_evaluation_diagnostics.py` preserve partial/failure
records without changing scores. Policies/eligibility remain Proposed.

Ngưỡng V1 và quy mô final đã được owner chốt trong
`docs/team/v1-quality-policy.json`; điều này không chứng minh model đã đạt.
`final_only` chọn membership final trước đọc assets và bắt buộc manifest pin.
`verify_final` kiểm riêng protocol, quyết định freeze, custody và model/config
provenance. `evaluate_final` ghi `scored_frozen_final`, không tự cấp quality
acceptance hay quyền release. Source/evaluator/input thay đổi phải kiểm và chấm
lại đúng phần bị ảnh hưởng; không dùng final để chọn bản sửa.

## Ranh giới và dữ liệu

Không tune final test, bỏ failures hoặc dùng unlabeled như absent Scope chung: receipt/invoice tiếng Việt, chữ in một trang; prediction/revision bất biến, human approve trước export. File đích chưa có logic là task cần implement, không tự thêm fake implementation.

## Workflow và kết quả cần kiểm

1. Nhận một task nhỏ có input/version/output/acceptance từ Lead; xem [doc vai trò](../../../docs/team/data-engineer.md) khi cần task chi tiết.
2. Sửa đúng vùng này, báo affected consumer nếu contract/config/version đổi; không tự nhận phần module khác.
3. D3.1/D3.2/D5.1: tiny known-score cases, support/slices/duplicates/missing/F1/EM
4. Ghi commands/checks/output thật và limitations, peer review trước Lead duyệt; [Git Flow](../../../docs/git-flow.md), không direct push main/develop.

## Folder liên quan

[Folder cha](../SPEC.md). [Scope](../../../specs/scope.md).
Folder này không có subfolder làm việc cần spec riêng.

SPEC.md là hướng dẫn local, không chứng minh app/model/CI đang chạy. .git/verification tooling/caches và immutable design snapshot không phải folders để team viết application code.

Renderer wire format `vietdoc.holdout-source.v2` có thể khai báo physical layout
revision2/3; consumer phải resolve assets tương đối manifest và gọi producer
verify theo đúng plan. Không suy phiên bản layout chỉ từ tên format. Giữ nguyên
metric definitions và hash source tương ứng từng snapshot. Source đã đổi thì
replay lịch sử bằng source archive đã pin, không gắn nhãn lại lượt sinh cũ.
