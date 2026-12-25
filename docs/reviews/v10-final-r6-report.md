# VietDoc v10 trên GPU · Kết quả R6 ngày 13/12/2026

VietDoc đạt cả năm ngưỡng cho từng loại chứng từ. Điểm yếu nhất là khôi phục đầy đủ dòng hàng. Trong 2.760 dòng đủ nhãn của mỗi loại, có 307 dòng receipt và 255 dòng invoice bị thiếu hoặc sai ít nhất một ô.

## Kết quả theo loại chứng từ

| Chỉ số | Ngưỡng | Receipt | Invoice |
|---|---:|---:|---:|
| JSON gốc hợp lệ theo schema | 98% | 400/400 (100%) | 400/400 (100%) |
| Trường đơn hiện diện khớp sau chuẩn hóa | 85% | 1.191/1.191 (100%) | 2.061/2.061 (100%) |
| Tổng tiền hiện diện khớp | 95% | 260/260 (100%) | 260/260 (100%) |
| Ô đúng sau ghép dòng | 85% | 12.791/12.945 (98,81%) | 13.051/13.195 (98,91%) |
| Dòng đúng cả năm ô | 75% | 2.453/2.760 (88,88%) | 2.505/2.760 (90,76%) |

Mỗi loại có 140 tổng tiền bị che khuất và 920 dòng thiếu nhãn đầy đủ. Các trường hợp này nằm ngoài mẫu số của chỉ số tương ứng. Chỉ số ô sau ghép còn loại 855 ô receipt và 605 ô invoice có nhãn nhưng không ghép được. Vì vậy, khi đánh giá nguy cơ bỏ sót hàng, cần đọc cả chỉ số dòng.

[Ngưỡng đã chốt](v1-acceptance/r6/policy.json) · [Kiểm tra JSON gốc](v1-acceptance/r6/raw_schema.json) · [Tử số, mẫu số và các trường hợp loại trừ](v1-acceptance/r6/quality.json)

## Điều kiện đo và giới hạn

Nhóm chốt cấu hình trước khi tạo danh sách mẫu. Bộ R6 có 100 receipt và 100 invoice tổng hợp, mỗi loại gồm hai bố cục mới, mỗi bố cục 50 bản gốc. Mỗi bản gốc sinh bốn biến thể gồm bản rõ, nhiễu nhẹ, cắt ảnh và che nội dung. Bốn biến thể có liên quan với nhau. Số bản gốc độc lập là 200.

Nhóm kiểm tra trùng với mười danh sách đã dùng trước đó. Máy suy luận nhận ảnh và thông tin đầu vào, nhãn được giữ riêng để chấm sau khi có kết quả. Sau lần chấm này, [danh sách R6](../../datasets/manifests/v10-final-r6-exposure-20261213.json) dùng để loại trừ mẫu ở các lần kiểm định độc lập tiếp theo. [R5](v1-final-r5-report.md) và R6 dùng bố cục và mẫu khác nhau nên chênh lệch điểm không đo riêng tác động của bản sửa v10.

[Danh sách mẫu](v1-acceptance/r6/final_manifest.json) · [Bàn giao dữ liệu](v1-acceptance/r6/custody.json) · [Cấu hình chấm](v1-acceptance/r6/final_protocol.json) · [Kết quả](v1-acceptance/r6/final_scores.json)

## Ứng dụng và khả năng khôi phục

Trên Linux với RTX 3060, cấu hình `local-qwen3-lora-v10` dùng [OCR](v1-acceptance/r6/ocr_identity.json), Qwen3-1.7B cùng LoRA và bộ chuẩn hóa `schema-invoice-header-evidence.v10`. Java và PostgreSQL 16 đã xử lý một receipt và một invoice qua dịch vụ thật. Trên trình duyệt, bài thử kiểm tra tải lên, sửa, chạy lại giữ bản hiện tại, nhận bản mới, xem lịch sử chỉ đọc, chặn duyệt khi thiếu trường và duyệt để xuất.

Sau khi khởi động lại Java, cả hai bản đối chiếu đọc lại được. Lần khôi phục trên cơ sở dữ liệu riêng dùng cùng JAR, kiểm tra hai chứng từ và 26 tệp lưu trữ. Kết quả này chỉ áp dụng cho khôi phục cùng phiên bản.

[Hồ sơ R6](v1-acceptance/index-r6.json) gắn với mã nguồn `09a1aa9`, [203 tệp](v1-acceptance/r6/source_inventory.json) và [bài chạy ứng dụng](v1-acceptance/r6/candidate_e2e.json). Lần [CI sau khi sửa tải Maven](https://github.com/harivodich/SE2026-T08/actions/runs/49090109013) cho cùng mã SHA-256 của JAR. Tại mã nguồn R6, với đúng JAR tại `backend/target/vietdoc-backend-1.0.0.jar`, chạy `python -m scripts.ci.acceptance` từ gốc repo để kiểm tra hồ sơ.

Kết quả trên dữ liệu tổng hợp chưa cho biết độ chính xác trên hóa đơn chụp thực tế hay thời gian phản hồi ở phân vị 95. [Bản Windows Q8_0](../offline-windows.md) dùng cấu hình CPU khác và vẫn cần người dùng kiểm tra tên, dấu tiếng Việt và từng dòng hàng. Duyệt PR và kiểm tra phát hành trên GitHub là hai bước riêng.
