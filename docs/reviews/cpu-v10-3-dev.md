# Kiểm tra VietDoc CPU v10.3 ngày 14/12/2026

Trên laptop Ryzen 7 8840HS, RAM 16 GB, 18 lần tải ảnh qua Chrome đều nhận được kết quả ở lượt đầu. Hai ảnh chụp có tổng tiền và số liệu của sáu dòng hàng khớp chứng từ. Cần đối chiếu lại dấu tên quán và tên hai mặt hàng cuối ở nhà sách. Một ảnh phát triển mất 176,3 giây, sát giới hạn xử lý.

## Vì sao cần hai cách đọc

Khi dùng riêng bộ đọc của GPU trên CPU, OCR của ảnh nhà sách trả về hai chuỗi `92.000d`. Qwen trả tổng bằng 0 và danh sách dòng rỗng. Bước đối chiếu đánh dấu nguồn mơ hồ và để trống tổng. HTTP 200 trong trường hợp này chỉ xác nhận dịch vụ đã chạy xong.

v10.3 dùng [hồ sơ 14](../../src/vietdoc/pipeline/ocr/SPEC.md) để chọn bộ đọc trước khi nhận dạng. Cả 16 trang phát triển dùng bộ đọc cùng trọng số và cách cắt lề với GPU. Hai ảnh chụp dùng bộ đọc kiểm chứng chữ số như v10.1. Kết quả dưới đây chưa cho biết quy tắc này sẽ chọn đúng trên bao nhiêu ảnh chụp khác.

| Ảnh thật | OCR | Qwen và đối chiếu | Từ tải lên tới kết quả | Dòng | Tổng tiền |
|---|---:|---:|---:|---:|---:|
| Quán ăn | 21,6 giây | 43,5 giây | 67,7 giây | 2/2 | 32.000 đồng |
| Nhà sách | 21,2 giây | 33,3 giây | 56,4 giây | 4/4 | 92.000 đồng |

Thời gian toàn luồng bao gồm tải ảnh, giải mã, xử lý và chờ trình duyệt nhận kết quả. Không tính thời gian khởi động. Kiểm tra đã đi qua đăng ký, đăng nhập, tải tệp và lấy kết quả từ Java. Mỗi kết quả được so với bản dự đoán gốc trước khi có thao tác chỉnh sửa. Trình duyệt chỉ cho phép địa chỉ ứng dụng cục bộ. Lượt thử dùng cổng 18923–18925 và H2 riêng để tránh ảnh hưởng phiên cũ. Bộ chạy thông thường dùng 8913–8915.

## Chênh lệch thời gian CPU và GPU

Hai lượt dùng cùng tệp ảnh, đã đối chiếu SHA-256. Bảng dưới cộng thời gian giải mã, OCR, trích xuất và đối chiếu từ nhật ký dịch vụ. Thời gian này không gồm tải tệp lên, chờ Java hoặc trình duyệt. Bản GPU là lượt đã lưu dùng CUDA, Qwen3-1.7B BF16 và hậu xử lý v9. Bản laptop dùng Q8_0 và hậu xử lý v10. Hai lượt có cùng nội dung OCR đã tuần tự hóa để gửi mô hình. Đây là số đo của từng hệ thống, chưa tách riêng tác động của phần cứng.

| Ảnh | CPU | GPU | Thời gian CPU / GPU |
|---|---:|---:|---:|
| Quán ăn | 66,02 giây | 14,45 giây | 4,57 lần |
| Nhà sách | 55,37 giây | 9,80 giây | 5,65 lần |
| Tổng hai ảnh | 121,39 giây | 24,25 giây | 5,01 lần |

Riêng bước OCR trên hai ảnh mất tổng cộng 42,83 giây ở CPU và 12,88 giây ở GPU. Phần trích xuất và đối chiếu mất 76,73 và 11,20 giây tương ứng. Mỗi ảnh chỉ có một lần đo cho mỗi bản, nên không dùng hệ số này để dự báo mọi hóa đơn.

Trên 16 ảnh DEV, bước trích xuất và đối chiếu ở ứng dụng CPU mất trung bình 57,22 giây. Lượt đánh giá GPU đã lưu có thời gian suy luận trung bình 12,09 giây. Phép so này khác phạm vi đo giữa ứng dụng và công cụ đánh giá. Mười ảnh có cùng nội dung yêu cầu và số token đầu vào. Sáu ảnh có bảng dài được rút gọn riêng trên CPU. Nhật ký GPU chỉ lưu thời gian OCR gộp cho 80 ảnh, nên không thể suy ra chính xác thời gian toàn luồng của GPU cho riêng 16 ảnh.

## Đối chiếu với GPU trên DEV

Nhóm kiểm gồm 8 phiếu bán lẻ và 8 hóa đơn tổng hợp trong tập phát triển. Có 10 ảnh sạch, 2 ảnh giảm chất lượng nhẹ, 2 ảnh cắt và 2 ảnh che chữ. Kết quả GPU được lấy từ bản lưu trên cùng mã ảnh và cùng danh mục dữ liệu. Đã kiểm mã băm ảnh và nhãn trước khi so sánh. Nhãn chỉ dùng để chấm sau suy luận.

| Chỉ số | Phiếu bán lẻ | Hóa đơn | Cộng cả hai |
|---|---:|---:|---:|
| Trường đơn đúng | 25/25 | 47/47 | 72/72 |
| Tổng tiền có thể chấm | 6/6 | 6/6 | 12/12 |
| Dòng đúng cả năm ô | 65/76 | 69/76 | 134/152 |
| Ô đúng trên dòng ghép được | 357/365 | 365/370 | 722/735 |
| Ô đúng kể cả dòng mất | 357/392 | 365/392 | 722/784 |

Hai bản đạt cùng số đếm ở từng chỉ số trên từng ảnh. Văn bản OCR khớp 16/16. Dữ liệu trích xuất khớp nguyên dạng trên 10 ảnh và khớp cả 16 khi so số dưới dạng thập phân, ví dụ `357500.0` và `357500`. Cờ nguồn có thể khác vì CPU khôi phục một số ô trực tiếp từ OCR.

Trong 152 dòng đủ nhãn, cả hai bản bỏ sót dòng đầu ở bốn bảng 30 dòng và một bảng 12 dòng. Trên các dòng ghép được, 12 ô số lượng và một ô thành tiền bị bỏ trống. Không có dòng thừa. Hai ảnh cắt còn 24 ô được chấm dù không có dòng đủ năm nhãn. Cả 24 ô đó đều thiếu, nên điểm tính trên tất cả các ô thấp hơn điểm chỉ tính trên dòng đã ghép.

## Thời gian và giới hạn

Trung vị toàn luồng DEV là 66,4 giây. Hai lượt chậm nhất mất 176,3 và 163,9 giây. Khi phát lại riêng Qwen và bước đối chiếu trên đúng đầu vào đã kiểm mã băm, thời gian của bước này giảm từ 166,0 xuống 34,4 giây và từ 141,5 xuống 53,9 giây. JSON gốc và dữ liệu sau đối chiếu không đổi. Chưa tách được ảnh hưởng của tải máy, bộ nhớ và chế độ nguồn. Không dùng thời gian phát lại thay cho thời gian toàn luồng.

Với hai bảng 12 dòng, thử nghiệm riêng giữ cố định OCR và hạ ngưỡng rút gọn từ 10 xuống 6 dòng đã kiểm chứng. Số token đầu vào giảm từ 3.566 xuống 2.148 và từ 3.862 xuống 2.042. Các vùng nguồn và giá trị sau chuẩn hóa số được giữ nguyên. Bộ đối chiếu đánh dấu thêm các ô lấy từ OCR. Đây là phép thử trên tập phát triển.

### Chọn số luồng trên laptop

Phát lại đầu vào Qwen của hai ảnh thật và hai ca DEV chậm nhất. Mỗi lần đều kiểm tra mã băm của dãy token trước khi chạy. Thử 6 luồng trước trên cặp đầu, 8 luồng trước trên cặp sau. Không tính thời gian khởi động, đọc ảnh và OCR.

| Đầu vào | 6 luồng | 8 luồng |
|---|---:|---:|
| Hóa đơn bị cắt | 33,44 giây | 32,82 giây |
| Quán ăn | 36,83 giây | 34,87 giây |
| Phiếu bán lẻ 12 dòng | 47,77 giây | 47,20 giây |
| Nhà sách | 28,21 giây | 28,43 giây |
| Tổng theo số đo chưa làm tròn | 146,25 giây | 143,31 giây |

Chênh lệch khoảng 2% trong một lượt thử cho mỗi cấu hình. Khi dùng 8 luồng, JSON gốc của hóa đơn bị cắt thay đổi. Dữ liệu sau đối chiếu ở cả bốn ca vẫn khớp. Giữ 6 luồng để dùng cùng cấu hình đã kiểm qua trình duyệt. Khi demo, tạm dừng các tác vụ chấm hàng loạt và chỉ mở một bộ chạy.

### Cách nạp mô hình vào bộ nhớ

Giữ 6 luồng, cùng trọng số Q8_0 và cùng dãy token đầu vào ở bốn ca trên. Lượt này đổi thứ tự thử giữa hai cặp ảnh, so sánh hai chế độ nạp của llama.cpp. Bảng tính thời gian Qwen và đối chiếu, không gồm nạp mô hình.

| Đầu vào | `--load-mode auto` | `--load-mode none` |
|---|---:|---:|
| Hóa đơn bị cắt | 27,194 giây | 27,186 giây |
| Quán ăn | 29,814 giây | 30,460 giây |
| Phiếu bán lẻ 12 dòng | 39,224 giây | 40,707 giây |
| Nhà sách | 22,335 giây | 23,993 giây |
| Tổng | 118,567 giây | 122,346 giây |

Cả tám lượt đều khớp JSON gốc và dữ liệu sau đối chiếu của bản đã kiểm. Chế độ `none` dùng thêm 3,2% thời gian trong lần đo này, nên giữ cấu hình mặc định. Mỗi cặp chỉ đo một lần. Không so trực tiếp hai bảng thử nghiệm để kết luận tốc độ tăng do đổi số luồng.

### Cách đọc kết quả R7

v10.1 đã lưu 47 ảnh trước khi dừng. v10.3 chạy lại cả 800 ảnh trong thư mục riêng, với cùng giới hạn 180 giây cho xử lý ảnh, OCR và suy luận. Chấm riêng 720 ảnh thuộc 180 chứng từ chưa từng chạy, cân bằng theo bố cục, số dòng và biến thể. Nhóm 80 ảnh còn lại bao gồm cả bốn biến thể của 20 chứng từ đã chạy một phần trên v10.1. Báo cáo cả bộ dùng riêng dự đoán v10.3. GPU R6 dùng bộ khác, nên so sánh điểm R6 với R7 chỉ mang tính tham khảo.

## Phiên bản đối chiếu

- Mã nền `d33d8673608c653b338c8365431ab187bbea24c8` cùng thay đổi CPU cục bộ. JAR giữ nguyên mã băm của bản đã nghiệm thu.
- Bộ chạy `local-qwen3-lora-cpu.v10.3`, Qwen3-1.7B LoRA Q8_0, `bundle.json` SHA-256 `69f13ac86b664e6593c88df49ddbae11a8b5dd9ccf33df409cd46246e95565e7`.
- Manifest mô hình SHA-256 `29f0750fd1348b55b5b34a20159ce013a6f51b1469b33931a0a44548be069fec`.
- [Đối chứng v10.1](cpu-v10-1-evaluation.md) và [R6 trên GPU](v10-final-r6-report.md) thuộc các bản khác. Hai tệp nguồn OCR và cấu hình của v10.3 khác bản đã nghiệm thu, nên cần kiểm định riêng trước khi dùng kết quả để phát hành.
