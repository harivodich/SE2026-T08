# Bản vá response API và ảnh minh họa thực tế — 03/12/2026

## Lỗi và thay đổi

Một mẫu DEV receipt có ba dòng hàng làm job trực tuyến trả `OUTPUT_INVALID`: nhánh khôi phục dòng hàng bổ sung `evidence_text` cho đánh giá offline, trong khi metadata của response API không cho phép trường này. Schema đã từ chối đúng; lỗi nằm ở chỗ đóng gói response.

Bản vá tạo bản sao metadata và chỉ bỏ `evidence_text` ở ranh giới API. Payload, giá trị thô, tọa độ, confidence, cảnh báo và metadata khác được giữ. Diagnostics vẫn chứa đầy đủ `evidence_text`. Metadata lạ vẫn bị từ chối; không nới shared schema, không huấn luyện lại hoặc sửa gold/ngưỡng.

## Kiểm chứng mới

- Regression trước sửa: hai ca `evidence_text` receipt/invoice thất bại đúng `OUTPUT_INVALID`; hai ca metadata lạ bị từ chối.
- Regression sau sửa bao cả baseline và extractor được truyền rõ: tám ca đạt, gồm `evidence_text` đi cùng metadata lạ.
- Bộ kiểm liên quan đạt 171 tests và 154 subtests; kiểm bổ sung gate sau cùng đạt năm tests và 18 subtests. CI chạy lại các suite bắt buộc khi xuất bản.
- OCR/Qwen thật → Java JAR đã kiểm → PostgreSQL với hai mẫu DEV synthetic chọn trước: cả receipt và invoice có ba dòng hàng, strict response hợp lệ, metadata/payload đối chiếu diagnostics, ảnh đã promote không đổi khi attempt bị sửa, duyệt/xuất và checksum xuất lặp đạt. Receipt đi qua nhánh có bốn `evidence_text`; invoice không cần nhánh này. [Receipt native](v1-acceptance/maintenance-native-20261203.json).
- Dịch vụ, DB test và file phiên của lượt kiểm riêng đã dừng/xóa sau kiểm. Không train lại, không mở lại final hoặc chạy lại restore/Docker không bị tác động.

## Tái sử dụng nghiệm thu gốc

[Index R5](v1-acceptance/index-r5.json) và các report đã pin giữ nguyên bytes, source và thời điểm đo. Không đổi chúng thành kết quả chạy trên source mới. [Chứng thư bản vá](v1-acceptance/maintenance-20261203.json) chỉ cho phép đúng chuyển đổi hash đã review của `service.py`, cộng file validator phát hành được bind với module thực thi. Mọi file runtime thêm/xóa/sửa khác, model/config/schema/evaluator/JAR thay đổi, receipt native cũ hoặc thiếu một loại chứng từ đều làm gate từ chối. Những kiểm về metric, quần thể, provenance, browser/restart/restore lịch sử vẫn chạy với định danh gốc.

Bằng chứng mới là kiểm tích hợp có giới hạn cho bản vá; không phải đánh giá lại chất lượng model hay nghiệm thu restart/restore trên source mới.

## Ảnh hóa đơn thật

Ảnh dùng suy luận lấy từ JPEG `content/images/00000002.jpg` từ nguồn ReceiptVQA do Thanh-Phong Le và cộng sự phát hành, giấy phép CC BY-NC-SA 4.0. Thông tin khách hàng trên ảnh để trống. Bản JPEG phát hành sau kiểm metadata đã gỡ EXIF/XMP chứa GPS; scan và toàn bộ pixel không đổi. Checksum input đã chạy và bản tải về được ghi riêng; không coi đây là một lượt suy luận mới. Screenshot PNG không có EXIF. [Nguồn/checksum](../../samples/receipt-real-source.json).

Ứng dụng đã đọc ảnh bằng OCR/Qwen thật; screenshot chụp trước mọi sửa/duyệt/xuất. Kết quả gốc nhận đúng tổng tiền 32.000 đồng nhưng bỏ sót tên quán và hai dòng hàng. Không có gold hoặc câu trả lời mẫu đưa vào model, không tự điền trường thiếu. Một mẫu này chưa đủ ước lượng độ chính xác trên dữ liệu thực. Kết quả R5 trên synthetic vẫn phải được đọc đúng phạm vi.

## Lịch sử Git

Đợt bảo trì riêng chỉ bỏ bốn trailer đồng tác giả công cụ trong ba thông điệp commit, theo phê duyệt của owner. Main giữ đủ 266 commit và cùng tree tại thời điểm bảo trì; 221 SHA trên main thay đổi, chữ ký không còn hợp lệ được bỏ. Đã kiểm toàn bộ quan hệ cha–con theo ánh xạ và khôi phục đúng ba ruleset sau atomic force-with-lease. [Bảng đối chiếu](history-rewrite-mapping-20261203.json). Team dùng clone mới để tránh đưa lịch sử cũ trở lại.
