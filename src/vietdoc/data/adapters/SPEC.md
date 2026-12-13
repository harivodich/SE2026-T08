# SPEC — src/vietdoc/data/adapters

## Purpose và owner

Public data adapter đã audit Owner: Data.

## Đặt gì ở đây?

Map source IDs/label coverage vào format chung sau license/provenance/PII audit.

`labels.py`: accessor `field_labels` và file adapter `load_training_labels`,
contract `vietdoc.field-labels.v1`; giữ business decimal strings, JSON pointers và
bốn statuses. Xem [contract/examples](../../../../docs/label-adapter.md).
File adapter dùng renderer consumer hiện có; không chọn mask/loss policy của AI2.

`records.py`: offline CLI xuất snapshot gold + label projection cùng relative
asset paths/hashes và manifest/schema pins cho consumer replay. Không inference,
không tokenization/masking và không coi Data self-run là AI2 acceptance.

## Ranh giới và dữ liệu

Không partial QA thành full JSON/transcript, không coi unlabeled là absent. Scope chung: receipt/invoice tiếng Việt, chữ in một trang; prediction/revision bất biến, human approve trước export. File đích chưa có logic là task cần implement, không tự thêm fake implementation.

## Workflow và kết quả cần kiểm

1. Nhận một task nhỏ có input/version/output/acceptance từ Lead; xem [doc vai trò](../../../../docs/team/data-engineer.md) khi cần task chi tiết.
2. Sửa đúng vùng này, báo affected consumer nếu contract/config/version đổi; không tự nhận phần module khác.
3. D4.1: terms/language/labels/source overlaps và data card.
4. Ghi commands/checks/output thật và limitations, peer review trước Lead duyệt; [Git Flow](../../../../docs/git-flow.md), không direct push main/develop.

## Folder liên quan

[Folder cha](../SPEC.md). [Scope](../../../../specs/scope.md).
Folder này không có subfolder làm việc cần spec riêng.

SPEC.md là hướng dẫn local, không chứng minh app/model/CI đang chạy. .git/verification tooling/caches và immutable design snapshot không phải folders để team viết application code.

## UIT receipt-line research adapter

`uit.py` reads the author's COCO `images`/`annotations` as source OCR labels,
not business gold. It rejects duplicate/unknown identities, unsafe filenames,
invalid/out-of-bounds `xywh`, unsupported polygons and invalid transcripts.
Literal `a` is this export's missing-transcript placeholder and is excluded with
its annotation ID retained. Original text/geometry is preserved. Callers must
verify actual dimensions, crop orientation, source permission, privacy and
group-disjoint splits before training; this reader grants none of those.

`uit.source_line_box` is an offline training-data suggestion only: dual ink
projections isolate one dominant central row, retaining full width and nearby
faint marks, or abstain. It never reads labels/OCR or changes source pixels.
Every suggested subcrop still requires source/transcription inspection and a
pinned local pixel box plus source transform; it is not wired into serving.

## CORD receipt OCR adapter

`cord.py` reads explicit `valid_line.words` text/quads from the original CORD
annotation, preserving characters and source corner order. It reuses `pixel_quad`
for finite, convex, in-bounds geometry and never derives OCR targets from
`gt_parse`. The caller verifies actual image dimensions, crop alignment,
source hashes, privacy and split independence. CORD is Indonesian receipt data;
its item labels do not establish Vietnamese-diacritic or merchant-name quality.
