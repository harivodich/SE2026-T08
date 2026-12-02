# SPEC — src/vietdoc/data

## Purpose và owner

Data/gold/lineage/splits Owner: Data Engineer.

## Đặt gì ở đây?

Generator/adapters/manifest.py/validation.py/splits.py; assets lớn ở datasets/

`benchmark.py`: bounded local D2.1 render/strict validate/consumer load/evaluate
cost measurements; xem [BENCHMARK.md](BENCHMARK.md). Không nhận final holdout,
không tăng base-limit trên 40, không inference hoặc tự approve capacity.
Measurements chỉ trên Linux Data environment; import/guard tests portable,
unsupported runtime fail rõ và không tạo measurements giả.

`pilot.py`: model-neutral D2.2 membership preparation from a hash-bound review;
confirmed source/family/base/duplicate unions and unresolved risk components stay
separate. Whole-component quarantine, original train/dev only, per-type support
and exclusions; no resplit, final access or training/Lead acceptance claim.
Duplicate screening requires exactly one `quality == 'clean'` representative
for every base present in the supplied inventory, including metadata-only callers.
Valid subsets must retain that representative and their declared variants.

`review_batches.py`: prepares cross-split-first inspection queues from the pinned
review and a byte-identical local asset manifest, using the existing whole-source
records validation boundary. Mechanical comparisons never become dispositions;
image/content/lineage inspection and peer verdict remain explicit.

`pilot_records.py`: prepares a versioned companion selection and compatible
`training-records.v1` payload from a recomputed plan and fully validated source.
Rejects zero type/split support and plan drift; never edits/cuts the canonical
source manifest or exports historical final records. Preparation still requires
membership acceptance, asset archive/QA and actual consumer ACK before training.

`exposure.py`: records validated integration identities/hashes and known lineage;
metadata-only holdout preflight rejects known exposure even after ID renaming.
Unknown legacy lineage stays null. No final asset access, independence certification,
per-person access authentication or final-open authority.
Optional `check --layouts` binds each family profile to source and document type
and rejects exact structural reuse from exposed D12/D22 families. Supply one
`--ledger-sha256` for each `--ledger`, in the same order. Profiles are a JSON
object keyed by candidate family ID, with `document_type`, `source_group`,
`header`, `totals` and ordered business `columns`. Manual source and structural
review remains necessary for near matches and unprofiled families.

`pilot_packet.py`: bounded non-final D22 inputs with unchanged canonical manifest
and `training-records.v1`, exact producer rerender, pending duplicate review and
fresh-root receiver with transfer pin, population, quad and PNG/PDF raster checks.
Explicit family selection
in D22 config is optional; omitted means the original 20-family generation.
Packet contains quarantined inputs for OCR/QA work and never grants training
clearance or human/Lead approval. See [pilot packet commands](PILOT-PACKET.md).

`holdout_packet.py` prepares a local #102 custody bundle from a rendered snapshot.
Stage `dataset/manifest.json` with its six assets per sample, the business schema
at `specs/contracts/business.schema.json`, `layouts.json` in the exposure profile
format, and `review.json` with `sample_ids`, `source_reference` and `ledgers`
(relative paths mapped to their expected SHA-256 hashes). The manifest carries
the producer's renderer, environment and font metadata. Keep the source and output
under the storage access granted by the custodian.

```sh
PYTHONPATH=src python -m vietdoc.data.holdout_packet pack \
  --root STAGED_SNAPSHOT --purpose rehearsal --output NEW_PACKET
PYTHONPATH=src python -m vietdoc.data.holdout_packet verify \
  --bundle NEW_PACKET --transfer-sha256 TRANSFER_PIN --output NEW_RECEIVER
```

Use `rehearsal` for dev fixtures. `holdout` requires a final-only manifest
and all four exact exposure-ledger pins from #102 for source revision 1.
Source revision 2 requires those four plus the pinned opened-first-final and
exposed-rehearsal ledgers. It rejects unresolved exposed physical definitions
and rebuilds the source from its plan during both pack and fresh-root verify.
An annotation-only gold-hash alias is allowed for fully masked `unreadable` or
`content-loss` crop variants only after exact clean-source/policy/seed replay of
pixels, gold, labels, regions and transcript. The replayed status counts must
match the manifest, with no present or unlabeled fields and positive obscured
support. Known image, original content/source, lineage or exposed-family overlap
is still rejected. This narrow crop exception was explicitly approved by the
repository owner on 01/12/2026; it grants neither final-open nor model acceptance.
The matching font and producer environment are required; differing renderer
binaries must not be called an asset-validator bug or silently accepted replay.
Packet creation reruns
QA against the archived bytes before publishing. The receiver checks the
separately supplied transfer pin, archive and member hashes, then reruns
membership, exposure, label/schema, geometry and raster QA in a fresh root.
The ZIP is plaintext. Visual layout/content review, source approval, access
control and the final-open decision remain with the custodian and Lead.

## Ranh giới và dữ liệu

Scanner exposure mặc định vẫn từ chối mọi identity/hash đã lộ. Riêng custody có
thể nhận hash annotation toàn null trùng nhau sau khi kiểm đủ assets, định danh
clean và tái tạo chính xác ảnh/sidecars của biến thể unreadable từ bản clean.
Ngoại lệ chỉ áp dụng hash gold đã che; trùng nguồn, PNG, content hoặc lineage vẫn
bị chặn. Mọi alias được ghi riêng, không được gọi là không có overlap hay quyền
mở final. `test_data_exposure.py` và `test_data_holdout_source.py` kiểm các biên này.

Không predictions làm gold hoặc random variant splits qua tập Scope chung: receipt/invoice tiếng Việt, chữ in một trang; prediction/revision bất biến, human approve trước export. File đích chưa có logic là task cần implement, không tự thêm fake implementation.

## Workflow và kết quả cần kiểm

1. Nhận một task nhỏ có input/version/output/acceptance từ Lead; xem [doc vai trò](../../../docs/team/data-engineer.md) khi cần task chi tiết.
2. Sửa đúng vùng này, báo affected consumer nếu contract/config/version đổi; không tự nhận phần module khác.
3. D1–D5: render-label QA/schema/Unicode/duplicates/family grouping/PII
4. Ghi commands/checks/output thật và limitations, peer review trước Lead duyệt; [Git Flow](../../../docs/git-flow.md), không direct push main/develop.

## Folder liên quan

[Folder cha](../SPEC.md). [Scope](../../../specs/scope.md).
- [adapters](adapters/SPEC.md)
- [generator](generator/SPEC.md)

SPEC.md là hướng dẫn local, không chứng minh app/model/CI đang chạy. .git/verification tooling/caches và immutable design snapshot không phải folders để team viết application code.

Custody cho layout revision3 phải pin đủ tám exposure ledgers: bốn nguồn ban
đầu, final đầu đã mở, rehearsal H01/H02, final R2 đã mở và DEV H03/H04 mới dùng
để phát triển R3. Thiếu/thay một ledger phải bị từ chối. Ledger mới chỉ chứa
identity/hash; không đưa ảnh/gold vào Git. Giữ nguyên bộ ledger của protocol
lịch sử để replay đúng snapshot, không sửa lịch sử hoặc coi dữ liệu đã lộ là
untouched. Kiểm structural metadata không thay visual/source QA và quyền mở
final sau khi candidate/protocol đã khóa.

## Holdout layout revision4
Revision4 tạo h07/h08 cho mỗi loại: panel metadata giữa/trên và totals footer hai cột; hoặc metadata footer ba cột, totals rail trái và bảng phía trên bên phải. Font18/page/vocabulary/row strata/variants/recipe2 giữ nguyên; revisions1-3 không đổi cách render. Khác luồng bố cục và thứ tự cột, không chỉ đổi tên family. Không dùng fixture bố cục mới để tune/OCR/model trước freeze candidate.
Custody revision4 bắt buộc chín ledger đã pin: tám ledger R3 cộng ledger của final R3 đã mở. Giữ nguyên bộ ledger/protocol lịch sử để replay các lượt cũ; thiếu/thay ledger mới bị từ chối. QA tiny fixtures không phải final membership, quyền mở final hoặc chứng minh model đạt. Final200gốc chỉ sinh một lần sau candidate+protocol freeze; không reroll/drop hoặc đổi ngưỡng sau khi xem điểm.
