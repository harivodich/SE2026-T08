# Bàn giao runtime source31

Candidate `v1-r4-observed-header-dev`, OCR artifact2/profile7, normalizer
`schema-canonical-header-ocr-recovery.v5`. Tên candidate được giữ nguyên vì model,
weights và cấu hình suy luận không đổi qua các sửa công cụ Data và ngân sách CI.
Source31 đã qua native integration và Docker build/import. [Final R5](v1-final-r5-report.md) đã đạt 10/10 ngưỡng và packetvalidator;
quyền nhận/merge/deploy vẫn là bước riêng.

## Cập nhật code sau mốc source31

Hai archive bên dưới giữ nguyên để tái lập nghiệm thu gốc. Bản vá 03/12/2026 sửa ranh giới metadata của response API; khi vận hành bản hiện tại, cài package Python từ checkout hiện tại sau khi khôi phục các archive. Không dùng wheel source31 cũ rồi coi đó là bản đã sửa. Xem [hướng dẫn cài](../../backend/README.md#2-cài-môi-trường-python-riêng) và [báo cáo bản vá](v1-maintenance-20261203.md). Model/config/evaluator và kết quả final không thay đổi.

## Hai archive private cần giữ

| Archive | Bytes | SHA-256 |
|---|---:|---|
| `VietDoc-V1-candidate-runtime-kit.tar.gz` | 3310502628 | `731a99a4a814f06e26c5dfea1e3049ad4bcad7fc8833cd0742d96560e086af33` |
| `VietDoc-V1-source31-runtime-overlay.tar.gz` | 189963361 | `9a58d63bc516d4d6aa29f3d3bdb34f489d7ac11bffcbb3acec064ee7cbc2f31c` |

Base kit giữ Qwen/tokenizer và adapter đã fine-tune 400 updates. Overlay có 18
payload: release OCR hiện tại, config, source archive/receipt, wheel, JAR đã kiểm,
giấy phép và đúng inventory gốc 4071 bytes mà base kit từng thiếu. Hai archive
không chứa DB, credential, phiên đăng nhập hoặc ảnh/gold. Không đưa weights vào Git.

## Khôi phục vào root mới

1. Kiểm SHA-256 archive và từng member theo manifest. Từ chối link, đường dẫn thoát
   root, member lặp/không khai báo hoặc ghi đè file đã có. Không giải vào runtime đang phục vụ.
2. Từ base kit, đặt `base/` vào
   `base/70d244cc86ccca08cf5af4e1e306ecf908b1ad5e/`; giữ `run/` và `notices/`.
   Strict loader yêu cầu đúng revision directory đã pin.
3. Giải overlay vào cùng root; giữ nguyên `config.yaml`,
   `models/v1-r4-observed-header-dev/`, `run/checkpoint/adapter/` và inventory bổ sung.
4. Dựng checkout từ `source/source-v31.tar.gz`, kiểm 396 file với receipt;
   cài `python/vietdoc-0.0.1-py3-none-any.whl` vào môi trường riêng, không tự thay model hoặc dependency.
5. Cấu hình `VIETDOC_CONTRACTS_DIR` tới `source/checkout/specs/contracts` và kiểm
   snapshot/checkpoint/release bằng loader của wheel vừa cài. Đối chiếu 195 runtime
   files cùng JAR trước khi dùng. Service token phải được tạo mới ở môi trường nhận.

Các bước này đã thực thi trong một root mới, gồm toàn bộ member/hash, installed-wheel
imports và strict loaders; không chỉ kiểm file manifest tồn tại. Lượt kiểm root mới
source31 mất 45,205 giây. Đây là integrity/loader verification, không phải lượt model inference mới.

## Các pin chính

- Source archive: `e8848032c2384c8361692f56c59f72265e34f7911fd499731619d1ebc2eec367`.
- Wheel: `87437433539c9fbdd790a549dfa92bc94060ba980b3463ef6be23e5d4b06376d`;
  đủ 120 package payload khớp source31. Source31 chỉ sửa CI từ source30, nên giữ
  nguyên wheel sau khi kiểm toàn bộ 120 payload, không build lại wheel không đổi.
- Java JAR: `d5356dd66f6c0b25967b05cbad976e74c333987da2070422899e4a36cd791a6a`.
- Release manifest: `f21cbc16f7358c7d62f1d23841f1196bf8e6ec04cbaed32a90dc2fc1018e18ad`.
- Base revision: `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`.
- Adapter checkpoint manifest:
  `517e46d2195a738c161e033fc6e26f50a5b453f5a2f0b9a26138666a6ebb076e`.

## Phạm vi đã kiểm và giới hạn

Native source31 chạy Java → PostgreSQL → OCR/Qwen → browser review/approve/export
cho cả receipt/invoice, restart/replay và backup/restore. JAR cũ đọc được hai
approved head/canonical/export từ bản sao DB/storage mới; chưa xác nhận old-write/compute.
Sáu ca DEV dài nhất khi cùng nạp OCR/Qwen khớp raw output đã đo. Các phép đo DEV
không đổi source/config/data được tái sử dụng theo đúng dependency hashes, không gọi là generation mới.

Docker image source31 đã build/import/dependency smoke và dọn daemon/containerd
riêng. Full-model inference trong GPU container chưa chạy vì host chưa có NVIDIA
container runtime. Không suy ra khả năng chạy CPU/RAM16 GB hoặc p95 toàn pipeline
≤5 giây. Confidence giữ null/flags; người dùng vẫn phải kiểm giá trị/cảnh báo trước duyệt.

Chỉ dọn thư mục task trên host sau khi đã export và kiểm đủ runtime/replay cần giữ,
hoàn tất nghiệm thu và xác nhận phạm vi cần xóa. Không prune hoặc xóa tài nguyên toàn host.

Các gói source28/source30 và các lần final thất bại được giữ làm lịch sử; không trộn
config, wheel hoặc receipt của chúng vào source31 mà bỏ kiểm hash/version.

## Bằng chứng đi kèm

- [Kiểm wheel source31](v1-development-evidence/r5/source31-wheel-verification.json).
- [Receipt đóng gói overlay](v1-development-evidence/r5/source31-runtime-overlay-export.json): trạng thái lúc vừa đóng gói; kiểm độc lập sau đó nằm ở liên kết tiếp theo.
- [Khôi phục và kiểm toàn bộ member tại root mới](v1-development-evidence/r5/source31-runtime-fresh-root.json).
- [CI đúng commit c3 f95 a0](v1-development-evidence/r5/source31-CI-qualified.json).
- [Tổng hợp phạm vi native/Docker và bằng chứng tái sử dụng](v1-development-evidence/r5/source31-controller-verification.json).

Các receipt giữ nguyên bytes và thời điểm quan sát gốc. Kết quả final R5 nằm trong báo cáo riêng; không đổi các receipt integrity này thành bằng chứng quality.
