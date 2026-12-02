# Bàn giao runtime source28

Candidate: `v1-r3-inline-scalar-dev`, OCR artifact2/profile7 và normalizer
`schema-canonical-inline-ocr-recovery.v4`. Final R3 đang chạy; gói runtime này
chưa xác nhận chất lượng V1 hoặc quyền kích hoạt production.

## Hai gói cần giữ ngoài Git

| Gói | Dung lượng bytes | SHA-256 |
|---|---:|---|
| `VietDoc-V1-candidate-runtime-kit.tar.gz` | 3310502628 | `731a99a4a814f06e26c5dfea1e3049ad4bcad7fc8833cd0742d96560e086af33` |
| `VietDoc-V1-source28-runtime-overlay-r2.tar.gz` | 189888635 | `27681aca4697b8fe93aa5b4fff90fc3dfc195038acf566c08b1a2e098e7ef5b1` |

Gói đầu giữ base Qwen/tokenizer và adapter 400 updates. Overlay revision2 giữ
release OCR hiện tại, config, wheel source28, Java JAR đã nghiệm thu, source
archive/receipt, giấy phép VietOCR và inventory của base. Lead cung cấp hai gói
private theo đúng hash; weights và dữ liệu runtime không nằm trong repository.

Gói đầu từng bỏ sót `inventory.json` dù manifest gốc đã khai file này. Lượt
khôi phục thực tế bị strict loader từ chối. Overlay revision2 bổ sung đúng
4.071 bytes gốc, SHA-256
`7c804d6b116967d21de78dd6ce234bc1887b59e07afdcf9028c564415f700a85`.
Không thay model manifest, weights, checkpoint, source hoặc chính sách chấm.
Gói overlay revision1 được giữ làm lịch sử, không dùng riêng để khôi phục.

## Bố trí khi khôi phục vào thư mục mới

1. Kiểm hash hai archive và từng member theo manifests; từ chối link, đường
   dẫn thoát thư mục, member lặp/không khai báo và ghi đè file đã có.
2. Từ gói đầu, đặt nội dung `base/` vào
   `base/70d244cc86ccca08cf5af4e1e306ecf908b1ad5e/`. Giữ `run/` và `notices/`.
   Strict pretrained loader yêu cầu tên thư mục khớp revision đã pin.
3. Giải overlay revision2 vào cùng root. File inventory bổ sung nằm đúng
   `base/<revision>/inventory.json`; config hiện tại ở `config.yaml`, OCR release
   ở `models/v1-r3-inline-scalar-dev/`, adapter ở `run/checkpoint/adapter/`.
4. Dựng checkout từ `source/source-v28.tar.gz`, đối chiếu đủ 391 file với receipt;
   cài wheel `python/vietdoc-0.0.1-py3-none-any.whl` vào môi trường riêng.
   Shared schemas ở `source/checkout/specs/contracts` phải được cấu hình rõ.
5. Kiểm snapshot, checkpoint và OCR release bằng các loader của wheel đã cài;
   đối chiếu 194 runtime files cùng Java JAR với manifest.

Các bước trên đã thực thi trong một root mới: kiểm đủ bytes của hai archive,
119 payload của wheel, 391 file nguồn, base/tokenizer, adapter, OCR và JAR.
Snapshot verifier, adapter verifier và profile loader đều đạt. Chi tiết:

- [Wheel source28](v1-development-evidence/r3/source28-wheel-verification.json).
- [Manifest overlay revision2](v1-development-evidence/r3/source28-runtime-overlay-manifest.json).
- [Receipt đóng gói](v1-development-evidence/r3/source28-runtime-overlay-export.json).
- [Khôi phục root mới](v1-development-evidence/r3/source28-runtime-fresh-root.json).

Wheel SHA-256:
`fd5c4be27ac3caacdd4e93198b676612731f806372037b04a212594a9c97a504`.
JAR SHA-256:
`d5356dd66f6c0b25967b05cbad976e74c333987da2070422899e4a36cd791a6a`.
119 payload của wheel bằng nguyên bytes source28. Source archive giữ snapshot
trước freeze; Git có thêm hai sửa test Windows và tài liệu bàn giao. Toàn bộ
194 runtime/evaluator/CI files vẫn bằng snapshot đã nghiệm thu.

## Phạm vi kiểm và bước chạy ứng dụng

Lượt khôi phục chỉ kiểm integrity, Safetensors metadata, loader và import từ wheel;
`torch_weights_verified=false`, không chạy một lượt model mới. Native Linux
Java/PostgreSQL/OCR/Qwen/browser/restart/restore có evidence riêng trong
[báo cáo phát triển](v1-development-report.md). Môi trường Linux gốc dùng Python
3.12, Torch CUDA12.6, RTX3060 12GB; CPU/RAM16GB và GPU container chưa được nghiệm thu.

Khi đã có môi trường dependency tương ứng, dùng entrypoint
`scripts/serve_compute_candidate.py` của checkout source28 với extractor
`qwen-local`, artifact2, decoding `xgrammar-json-schema.v1`, config/base/run paths
và các hash trong manifest. Cấu hình models/attempts/contracts và service token
qua môi trường theo [Python README](../../src/vietdoc/README.md); token mới phải
được tạo tại môi trường nhận. Java dùng [Backend README](../../backend/README.md),
PostgreSQL riêng và đúng tested JAR. Gói không chứa credential, DB hoặc ảnh/gold.

Chỉ dọn thư mục task trên host sau khi đã tải đủ runtime và replay cần giữ,
đối chiếu hash và hoàn tất nghiệm thu. Không dùng lệnh prune hoặc xóa toàn host.
