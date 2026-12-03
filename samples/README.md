# Chứng từ dùng thử

- `receipt-real-00000002.jpg`: ảnh chụp hóa đơn thật từ ReceiptVQA, dùng cho demo học thuật phi thương mại với OCR/model thật. Chỉ gỡ metadata EXIF/XMP chứa GPS; pixel và nội dung không đổi, khách hàng để trống. Tác giả: Thanh-Phong Le, Trung Le Chi Phan, Nghia Hieu Nguyen, Kiet Van Nguyen. [Nguồn và checksum](receipt-real-source.json), [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
- `receipt-demo.*`, `invoice-demo.*`: fixture hư cấu nhỏ phục vụ kiểm thử xác định và profile demo giao diện. Không là ảnh hóa đơn thực hoặc benchmark độ chính xác.

Ảnh thật không được đưa vào bộ final R5 hay dùng để chọn/huấn luyện model trong bản vá này. Kết quả đọc thử và giới hạn được ghi trong [báo cáo bản vá](../docs/reviews/v1-maintenance-20261203.md). Không dùng model prediction làm gold.
