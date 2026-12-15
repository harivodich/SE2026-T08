# V10.4 trên CPU khi bảng dài bị cắt

## Kiểm tra lại sau khi sửa dòng đầu

Trên hóa đơn từng chỉ có 29 dòng, OCR và Qwen đều đọc được dòng đầu. Mép trên của các ô giao với phần cuối của tiêu đề. Bộ lọc cũ lấy cả một phần dòng thứ hai khi kiểm tra vùng này, nên không xác định được năm ô duy nhất. Bản sửa tách dòng theo vị trí thực tế và đo độ chồng lấn theo từng cột. Chỉ chấp nhận trường hợp mới khi đúng một dòng Qwen khớp đủ năm ô OCR. Giữ ngưỡng tối đa 15% và không thay đổi tọa độ.

Đã chạy lại từ ảnh gốc qua Chrome, Java, OCR và Qwen ngoại tuyến. Cả bốn bảng giữ nguyên 29 dòng cũ và các trường đơn. Mỗi dòng được nhận lại có năm ô khớp nhãn và năm vùng nguồn riêng.

| Ảnh DEV | Số dòng | Ô đúng | Dòng đúng đủ năm ô | Thời gian toàn luồng |
|---|---:|---:|---:|---:|
| Hóa đơn, ảnh sạch | 30/30 | 147/150 | 27/30 | 74,7 giây |
| Phiếu bán lẻ, ảnh sạch | 30/30 | 148/150 | 28/30 | 51,6 giây |
| Hóa đơn, ảnh giảm chất lượng nhẹ | 30/30 | 150/150 | 30/30 | 52,3 giây |
| Phiếu bán lẻ, ảnh giảm chất lượng nhẹ | 30/30 | 150/150 | 30/30 | 40,9 giây |

Tổng cộng 595/600 ô đúng. Cả năm ô còn thiếu đều là số lượng ở các dòng khác trên hai ảnh sạch. Không tự tính số lượng từ đơn giá và thành tiền.

Hai ảnh thật giữ nguyên dữ liệu so với bản trước. Quán ăn có hai dòng, 32.000 đồng trong 55,9 giây. Nhà sách có bốn dòng, 92.000 đồng trong 43,1 giây. Còn lỗi dấu tên quán và hai tên hàng cuối. Không sửa tay dữ liệu.

Khi phát lại kết quả mô hình trên 16 ảnh DEV, số ô đúng tăng từ 722 lên 748 trên 784 ô. Số dòng đúng đủ năm ô tăng từ 134 lên 140 trên 152 dòng. Phép kiểm riêng trên 240 đầu ra DEV đã lưu có 32 kết quả thay đổi, thêm 123 ô đúng và 33 dòng đúng đủ năm ô. Không phát hiện mất ô từng đúng hay thêm dòng thừa. Các nhóm DEV có phần giao nhau nên không cộng gộp.

Bản sửa có SHA-256 của `bundle.json` là `ab97a92d8276ed8492768f9e17e31221915295e3cf4c14523415a3efad5373ce`. R7 v10.3 dừng ở 169/800 ảnh. R8 dùng 200 chứng từ gốc mới, bốn bố cục, bốn biến thể mỗi chứng từ và loại trừ toàn bộ R7. Các phép thử DEV không thay thế kết quả kiểm định R8.

## Các phép đo trước khi sửa dòng đầu

### Vì sao v10.3 hết giờ

Với một hóa đơn DEV 30 dòng bị cắt tiêu đề, v10.3 không xác nhận được năm cột nên gửi toàn bộ 158 khối chữ cho Qwen. Việc đọc 7.209 token đầu vào mất 80,0 giây. Việc sinh 1.263 token JSON mất thêm 215,7 giây ở tốc độ 5,85 token/giây. Riêng thời gian sinh đã vượt giới hạn 180 giây của cả chứng từ.

Lượt chẩn đoán cho phép Qwen chạy tới khi trả kết quả để đo hai giai đoạn. Cả hai bản ứng dụng vẫn áp dụng giới hạn 180 giây. Phép đo dưới đây phát lại đúng cùng dữ liệu OCR của ảnh `v1-r2-rehearsal-20261201-invoice-h01-b0004-crop` trên CPU. Không tính thời gian tải ảnh, giải mã và OCR.

| Chỉ số | v10.3 | v10.4 |
|---|---:|---:|
| Khối chữ gửi Qwen | 158 | 38 |
| Token đầu vào | 7.209 | 2.281 |
| Token sinh ra | 1.263 | 337 |
| Thời gian bước Qwen | 295,8 giây | 56,7 giây |
| Ô đúng trên 150 ô | 148 | 149 |

Trên ảnh này, một hàng có số lượng không khớp với hai số tiền quan sát được. Bản mới giữ hai khoản tiền theo ảnh, để trống số lượng và yêu cầu đối chiếu. Tốc độ phụ thuộc tài nguyên máy. Không dùng tỷ lệ của một hóa đơn để dự báo mọi tài liệu.

### Điều kiện rút gọn

Nếu không thể dùng quy tắc cũ cho năm cột, VietDoc kiểm tra hàng và cột trên toàn bộ ảnh. Bảng phải có 10–30 dòng, các ô tách biệt, thẳng cột và có nguồn OCR duy nhất. Bản mới không dùng tên tệp, mã mẫu hoặc nhãn để chọn cách xử lý.

- Nếu bốn cột còn tiêu đề rõ ràng, chỉ lấy giá trị từ những cột đó. Cột bị cắt để trống.
- Nếu mất tiêu đề, chỉ xem xét bảng có hai cột tiền tệ và cấu trúc nhất quán. Qwen cần xác nhận đủ năm ô trên ít nhất hai dòng khác nhau. Nếu không đủ, chỉ thử thêm một nhóm dòng khi thời hạn còn cho phép. Nếu vẫn không xác nhận được, không khôi phục nguyên bảng và hiển thị cảnh báo.
- Lúc đối chiếu, hệ thống dùng toàn bộ OCR ban đầu. Phép tính kiểm tra mâu thuẫn không tạo ra giá trị mới. Người dùng phải xem lại các cảnh báo trước khi duyệt.

### Kiểm tra chất lượng trên DEV

18 bảng bị cắt thuộc ba nhóm dữ liệu phát triển đã dùng trước đây. Đầu vào là OCR đã lưu. Bộ chấm kiểm mã băm ảnh, nhãn và tài liệu chuẩn, rồi ghép hàng theo cùng quy tắc cho hai bản. So sánh này dùng kết quả GPU lưu trước làm đối chứng về chất lượng. Không quy toàn bộ chênh lệch cho phần cứng.

| Chỉ số | Đối chứng GPU | CPU v10.4 |
|---|---:|---:|
| Trường đơn đúng | 48/48 | 48/48 |
| Ô đúng kể cả dòng mất | 1.032/1.722 | 1.720/1.722 |
| Dòng đủ năm ô đúng | 198/210 | 208/210 |

Không mất ô nào trước đó đúng. Không có dòng thừa hoặc giá trị tự điền vào ô bị che. Hai lỗi còn lại là một dấu tiếng Việt sai trong tên hàng và một số lượng để trống vì mâu thuẫn. Các dòng chỉ còn bốn cột được chấm theo những ô có nhãn, không cộng vào mẫu số dòng đủ năm ô.

Thời gian trung vị khi phát lại bước trích xuất là 39,9 giây. Ca cần nhóm dòng thứ hai dùng tổng cộng 90,9 giây trong hai lượt đo riêng. Đầu ra thô đã được đối chiếu lại bằng mã xử lý cuối cùng trên cùng mã băm đầu vào. Với 16 ảnh DEV của v10.3 và hai ảnh thật, phát lại cho cùng dãy token đầu vào, dữ liệu cuối, siêu dữ liệu trường và cảnh báo.

Đây là tập phát triển dùng để sửa lỗi. Không gộp kết quả vào R7 v10.3, không suy ra điểm kiểm định độc lập của v10.4.

### Kiểm tra từ ảnh gốc qua Chrome

Ngày 14/12/2026, bộ chạy Windows trên Ryzen 7 8840HS, RAM 16 GB dùng cổng thử riêng và H2 mới. Sau khi đăng ký và đăng nhập, trình duyệt lần lượt tải sáu ảnh. Mỗi kết quả đều được so với dự đoán gốc của lần chạy. Không chỉnh dữ liệu sau khi nhận dạng.

| Ảnh | Từ tải lên đến kết quả | Kết quả |
|---|---:|---|
| Quán ăn | 49,1 giây | 2 dòng, 32.000 đồng. Cần kiểm tra dấu tên quán. |
| Nhà sách | 41,5 giây | 4 dòng, 92.000 đồng. Cần kiểm tra hai tên hàng cuối. |
| Hóa đơn 30 dòng mất tiêu đề | 74,1 giây | 30 dòng, đúng 149/150 ô. Có cảnh báo số liệu không khớp. |
| Phiếu 30 dòng mất một cột | 23,9 giây | 30 dòng, đúng 120/120 ô còn nhãn. Không thấy tổng tiền, hệ thống để trống. |
| Phiếu 12 dòng mất tiêu đề | 97,1 giây | Đổi nhóm dòng tham chiếu một lần, đúng 60/60 ô. |
| Hóa đơn 30 dòng còn tiêu đề | 66,8 giây | Giữ nguyên kết quả v10.3, có 29 dòng và đúng 142/150 ô. |

Hai ảnh chụp không kích hoạt quy tắc mới. Thời gian giữa các lần chạy có thể dao động. Không dùng chênh lệch trên hai ảnh này để ước lượng hiệu quả của việc rút gọn bảng. Bảng đủ tiêu đề vẫn có thể mất dòng đầu sát tiêu đề, bảng không thẳng hàng vẫn có thể hết thời gian.

Bộ chạy `local-qwen3-lora-cpu.v10.4` dùng cùng tệp Qwen Q8_0 và JAR như v10.3. SHA-256 của `bundle.json` là `440aec3286cdc915b03583aefde529b499a6194923568ac943ccdde0294cbf7e`. Bộ này chưa được nghiệm thu độc lập.
