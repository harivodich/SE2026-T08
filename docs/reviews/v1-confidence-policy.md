# Chính sách confidence và giới hạn kiểm định V1

Liên quan [Issue #58](https://github.com/harivodich/SE2026-T08/issues/58).

Giữ `confidence=null`, `confidence_method=null` và cờ
`CONFIDENCE_UNCALIBRATED` cho giá trị do Qwen đề xuất. `ocr_score` chỉ phản ánh
recognizer đọc chữ, không phải xác suất trường nghiệp vụ đúng. Giá trị được đối
chiếu với chữ và vị trí OCR vẫn cần người dùng kiểm tra trước khi approve.

Chưa phát hành calibrator: phép đo dev hiện dùng để chọn candidate và sửa lỗi,
không có population calibration độc lập với protocol đã đóng băng. Số bản ghi
đủ điều kiện calibration hiện bằng 0. Không suy ra độ tin cậy 100%, ECE hoặc
Brier score từ population này; các chỉ số không có mẫu số hợp lệ phải là null.

Báo cáo dev lưu riêng số trường `present`, đúng, sai giá trị, thiếu/null;
`false_fill` chỉ tính khi điền vào trường có gold `absent`. Trường `obscured`
và `unlabeled` giữ nguyên trạng thái và được báo riêng. Dòng dự đoán thừa không
trở thành negative gold tự động: correctness phải chưa xác định và bị loại khỏi
calibration. Không đưa correction của người dùng hoặc prediction trở lại train
nếu chưa qua quy trình gán nhãn độc lập.

`v1-quality-policy.json` quy định các ngưỡng chất lượng; việc giữ confidence null
không miễn các ngưỡng đó. Kết quả dev chưa đạt không được gọi là nghiệm thu V1.
Final holdout được giữ kín đến khi candidate, evaluator và protocol đóng băng.

Bằng chứng thực thi hiện có nằm trong task `VIETDOC-V1-COMPLETION-20261130`:
`v6-expanded-score/per-type.json` chứa coverage, missing/false-fill, nhãn
correctness và các lý do loại mẫu; `v6-expanded-score/provenance.json` ghi hash
prediction, manifest và evaluator. Đây là kết quả dev trước bản sửa alias của
evidence matcher, không phải kết quả final hoặc bản deploy. Chạy lại evaluation
với source/candidate mới trước khi cập nhật model card và release acceptance.

Lượt dev mới `bilingual-score-verified/per-type.json` dùng actual native OCR
profile 4 và Qwen LoRA đã kiểm checkpoint, giải mã có ràng buộc schema. Không có
false-fill scalar trên cả hai loại; receipt có 73/82 scalar present đúng,
invoice 143/154. Các số này là dev dùng để chọn candidate, không phải calibration
độc lập hoặc final. Confidence vẫn null; không suy ra xác suất đúng từ mức tăng
chất lượng OCR hoặc từ việc raw JSON đạt schema.
