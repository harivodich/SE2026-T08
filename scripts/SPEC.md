# SPEC — scripts

Scripts vận hành/build/test có logic, không là application services. Owner: Backend; Lead review.

- `offline_qwen_convert.py` ghép LoRA và chuyển đổi GGUF. `prepare_qwen_release.py` xác minh gói V1, tạo cấu hình riêng cho CPU hoặc GPU. `Mo-VietDoc.cmd`, `offline_qwen.py` và `offline_qwen_server.py` chạy bộ Windows qua loopback. [Hướng dẫn và phạm vi kiểm tra](../docs/offline-windows.md).

- [ci](ci/SPEC.md): CI checks và gate của increment hiện có.
- Không secrets, credential helpers, model weights, business DB writes hoặc deploy tự động trong scripts CI.
- `preserve_pr_history.py`: inventory và tạo một history-only merge trên **local release ref mới**, tree không đổi; nhận merged primary PRs hoặc feature-chain có integration witness. Lịch sử revert cần chọn explicit và ghi historical-only. Không push/overwrite refs/check out/sửa index, không nhận PR đang mở. Native E2E runner chỉ dùng DB test loopback/caller-owned, không business DB chung.
- Lệnh chạy và bằng chứng: [CI/CD](../docs/cicd.md). Mỗi script thay đổi phải chạy focused tests/lint phù hợp.
- `viesvtr_exploratory_pilot.py`: thí nghiệm OCR offline với bundle đã pin; các bước
  `--stage preflight|train|evaluate --root <folder-test>` kiểm parity PyTorch/ONNX,
  đóng băng CNN/BN, train đúng 200 update và kiểm các tập chẩn đoán/two-photo.
  Không tải model tự động, không đổi serving/UI và không tự promote. Nhóm sàng lọc
  chưa có lineage chứng từ gốc không được báo thành benchmark độc lập. Cần runtime
  nghiên cứu có CUDA, safetensors và ONNX Runtime; không thuộc CI/runtime mặc định.
- `paddle_recognition_probe.py`: so sánh recognizer Paddle đã pin bằng graph, weights,
  dictionary và từng ảnh; dùng đúng BGR/resize/CTC của runtime hiện có. Chỉ ghi kết quả
  thí nghiệm offline, không tải model, sửa nhãn, đổi serving/UI hoặc tự promote.
- `source_margin_probe.py`: một ablation lề ảnh gốc cố định 15% chiều cao dòng,
  so với envelope không mở rộng trên toàn bộ 44 vùng đã đóng băng; giữ nguyên
  pixel, ghi giao cắt polygon lân cận và chạy hai recognizer bất biến. Không chọn
  chữ tự động, không thêm phép trim/contrast, không đổi tọa độ canonical.
