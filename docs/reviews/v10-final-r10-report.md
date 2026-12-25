# Nghiệm thu GPU R10 ngày 16/12/2026

[Bản phát hành](v1-acceptance/index.json) đạt cả 10 ngưỡng đã chốt. Phần còn dễ sai nhất là dòng hàng. Trong 2.760 dòng đủ nhãn của mỗi loại, 270 dòng phiếu bán lẻ và 249 dòng hóa đơn bị thiếu hoặc sai ít nhất một ô.

| Chỉ số | Ngưỡng | Phiếu bán lẻ | Hóa đơn |
|---|---:|---:|---:|
| JSON gốc đúng cấu trúc | 98% | 400/400 | 400/400 |
| Trường đơn hiện rõ, sau chuẩn hóa | 85% | 1.160/1.160 | 2.114/2.114 |
| Tổng tiền hiện rõ | 95% | 260/260 | 300/300 |
| Ô đúng trong dòng ghép được | 85% | 12.954/13.100 (98,89%) | 13.131/13.295 (98,77%) |
| Dòng đúng đủ năm ô | 75% | 2.490/2.760 (90,22%) | 2.511/2.760 (90,98%) |

Mỗi loại có 920 dòng thiếu nhãn đầy đủ. Tỷ lệ ô đúng trong dòng ghép được loại 700 ô phiếu bán lẻ và 505 ô hóa đơn thuộc những dòng chưa ghép được. Khi tính đủ 13.800 ô có nhãn mỗi loại, tỷ lệ đúng lần lượt là 93,87% và 95,15%. Xem [kết quả chi tiết](v1-acceptance/r10/quality.json) và [thống kê JSON gốc](v1-acceptance/r10/raw_schema.json).

## Phạm vi

Sau khi hợp nhất PR #127, nhóm kiểm tra [204 tệp nguồn](v1-acceptance/r10/source_inventory.json) tại `3ce585c` và JAR của [CI develop](https://github.com/harivodich/SE2026-T08/actions/runs/49546188599). Ba nhóm DEV, mỗi nhóm 80 ảnh, được chấm lại từ đầu ra OCR và Qwen đã lưu. Cả ba đạt đủ ngưỡng trước khi tạo bộ R10.

R10 dùng 200 chứng từ gốc tổng hợp, mỗi loại 100 chứng từ. Bốn bố cục h17 và h18 của hai loại có 50 bản gốc mỗi bố cục. Bốn biến thể của cùng bản gốc có liên quan với nhau. [Bộ kiểm tra nguồn](v1-acceptance/r10/custody.json) đối chiếu 14 danh sách loại trừ đến hết R9, kiểm tra bố cục và dựng lại ảnh để xác minh. Nhãn trống của 200 ảnh không đọc được có thể trùng mã băm, nên bộ kiểm tra đối chiếu cả nguồn trước khi che.

Đã khóa [bộ mẫu](v1-acceptance/r10/final_manifest.json), [quy trình](v1-acceptance/r10/final_protocol.json) và [điều kiện chấm](v1-acceptance/r10/final_controls.json) trước khi suy luận. Bước kiểm tra máy chủ ban đầu còn yêu cầu phiên bản bố cục 5 của R6. Bộ chạy đã dừng trước khi mở lượt suy luận. Sau khi sửa kiểm tra cho đúng phiên bản 9 của R10, máy chủ xác minh lại toàn bộ gói và chạy một lượt. Không thay đổi mẫu, seed, nguồn ứng dụng hay ngưỡng. Nhãn được giữ riêng và chấm tại máy tạo dữ liệu.

[Bản lưu công cụ tạo và kiểm dữ liệu](v1-acceptance/r10-generator/) giữ bốn tệp dưới dạng văn bản. Hai tệp tạo ảnh tương ứng với `generator/holdout_source.py` và `generator/holdout_rendering.py` trong danh sách mã băm của bộ mẫu. Việc tái tạo đầy đủ còn cần môi trường kết xuất, phông chữ và các danh sách loại trừ gốc. Kho mã chỉ lưu bằng chứng tổng hợp và định danh mẫu.

## Kiểm tra ứng dụng

[Biên bản ứng dụng](v1-acceptance/r10/candidate_e2e.json) ghi nhận Java, PostgreSQL 16, OCR và Qwen3-1.7B LoRA trên RTX 3060 xử lý thành công cả hai loại chứng từ. Trình duyệt đã kiểm tra tải lên, sửa, chạy lại giữ bản đang dùng, nhận bản mới, xem lịch sử chỉ đọc, chặn duyệt khi thiếu trường và duyệt để xuất JSON. Sau khi khởi động lại Java, hệ thống đọc lại được hai bản đối chiếu. Bản sao cơ sở dữ liệu và kho lưu trữ khôi phục được hai chứng từ cùng 26 tệp với cùng JAR.

Chạy `python -m scripts.ci.acceptance` trên bản Git sạch với đúng JAR ở `backend/target/vietdoc-backend-1.0.0.jar` để kiểm tra hồ sơ. R10 dùng dữ liệu tổng hợp và cấu hình GPU. [Bản Windows v10.5.4](../offline-windows.md) dùng CPU và có kết quả thử riêng. [R6](v10-final-r6-report.md) dùng bố cục khác nên không thể quy chênh lệch điểm cho riêng thay đổi mã nguồn.
