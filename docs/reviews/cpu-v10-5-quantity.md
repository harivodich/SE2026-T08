# Đối chiếu số lượng và dòng đầu bảng trên CPU

Ngày 14/12/2026, nhóm kiểm tra bốn bảng DEV đã biết lỗi, một bảng bổ sung và hai ảnh chụp. Những phép thử dưới đây phục vụ sửa lỗi. Đợt đánh giá R8 trên 800 ảnh được ghi riêng.

## Năm ô số lượng bị bỏ trống

Khi ảnh cắt cao và hẹp, PaddleX xoay ảnh 90° để xử lý chữ dọc. Trên hai bảng có nền sáng, bước này làm VietOCR đọc năm chữ số thành chữ cái. Bản v10.5 dùng [hướng chữ và hình học các ô cùng hàng](../../src/vietdoc/pipeline/ocr/SPEC.md) để trả ảnh cắt về đúng chiều trước khi nhận dạng. Không thay trọng số, suy số lượng từ số tiền hay sửa dữ liệu sau khi chạy.

| Ảnh DEV | Dòng tính từ 1 | Văn bản cũ | Số lượng đọc lại |
|---|---|---|---|
| Hóa đơn F06, bản rõ | 7, 8, 12 | `N`, `I L`, `v` | 2, 5, 1 |
| Phiếu bán lẻ F06, bản rõ | 6, 7 | `I L`, `l s` | 5, 3 |

Mỗi ô có một vùng OCR riêng, giữ nguyên bốn đỉnh và văn bản nguồn có giá trị bằng số lượng đã ghi nhận. Không có thay đổi giá trị ở các ô khác sau chuẩn hóa số.

## So sánh trên cùng bốn ảnh

Hai loại chứng từ đều dùng F06 b0003 bản rõ và F07 b0002 nhiễu nhẹ của đợt pilot 26/11. Đã kiểm mã băm ảnh, manifest và nhãn trước khi so sánh với đầu ra GPU lưu từ v10. Cả ba bản khớp 24/24 trường đơn và không sinh dòng thừa.

| Cấu hình | Dòng trả về | Dòng đúng cả 5 ô | Ô đúng |
|---|---:|---:|---:|
| GPU v10 | 116/120 | 111/120 | 575/600 |
| CPU v10.4 | 120/120 | 115/120 | 595/600 |
| CPU v10.5 | 120/120 | 120/120 | 600/600 |

GPU v10 mất dòng đầu trên bốn ảnh và bỏ trống cùng năm số lượng. [v10.4](cpu-v10-4-tables.md) khôi phục 20 ô ở các dòng đầu. v10.5 khôi phục năm ô còn lại. Cấu hình OCR, cách rút gọn đầu vào và bộ kiểm chứng khác nhau nên chưa thể quy chênh lệch cho phần cứng.

## Kiểm tra bổ sung trên H03

Phiếu bán lẻ H03 b0004 nhiễu nhẹ có tiêu đề “Số lượng” tách đôi. Nhãn ngày bán nằm ngoài bảng, ngang hàng với dòng đầu. Bước ghép dòng trước đây loại cả dải chữ này. v10.5.1 nhận biết phần tiêu đề ghép và tách trường ngày bán khi có bằng chứng về bố cục. Với Qwen CPU, khi chỉ còn một dòng trong bảng rút gọn, mô hình vẫn lặp hai lần một dòng có giá sai. Bộ đối chiếu loại dự đoán đó và chỉ trả 29 dòng.

v10.5.2 giữ thêm một dòng đủ năm ô để làm rõ thứ tự cột. Qwen đọc đúng đơn giá 622.000 đồng và thành tiền 3.110.000 đồng. Chạy từ ảnh gốc qua Chrome mất 50,0 giây, khớp 30/30 dòng, 150/150 ô và 4/4 trường đơn. Năm ô đầu có năm vùng nguồn riêng. [Điều kiện ghép dòng](../../src/vietdoc/ml/SPEC.md) vẫn yêu cầu từng giá trị khớp OCR.

## Phạm vi kiểm chứng

- v10.5 chạy từ ảnh gốc qua đăng ký, đăng nhập, Java, OCR và Qwen Q8_0 trên CPU. Bốn bảng mất 41,6–54,0 giây mỗi ảnh. Ảnh quán ăn có hai dòng, 32.000 đồng trong 52,9 giây. Ảnh nhà sách có bốn dòng, 92.000 đồng trong 45,6 giây. Thời gian không tính khởi động. Dấu tên quán và hai tên hàng cuối ở nhà sách vẫn cần đối chiếu.
- Trên v10.5.2, phát lại dữ liệu của sáu ảnh trên cho cùng đầu vào Qwen, kết quả và vùng nguồn. Nhóm chạy lại toàn luồng trên mẫu H03 và hai ảnh chụp gốc. Bốn bảng F06/F07 chỉ được kiểm bằng cách phát lại trên phiên bản này.
- Trong 240 bản OCR DEV đã lưu, phép thử riêng về hướng ảnh đọc lại 16 vùng trên 8 ảnh, thêm 16 ô đúng khi giữ nguyên đầu ra mô hình. Thử riêng bộ ghép tiêu đề trên cùng tập làm thay đổi 7 kết quả, thêm 24 ô đúng, không mất ô từng đúng. Phần rút gọn đầu vào đổi trên 8 ảnh. Chưa chạy lại Qwen cho toàn bộ nhóm này. Các tập có giao nhau nên không cộng gộp kết quả.
- SHA-256 của `bundle.json` v10.5.2 là `181094bf5f5b0c769b4b8f59b0d577b4abbd2aaa33d4e378fdd5330ebba7cb90`. JAR và trọng số Qwen trùng với bộ CPU v10.4.

## Hai ảnh gốc trên v10.5.2

Đã đăng ký, đăng nhập và tải từng ảnh vào phiên Chrome mới. Kết quả hiển thị khớp với đầu ra dịch vụ, không có chỉnh sửa thủ công. Thời gian toàn luồng tính từ khi gửi ảnh đến khi ứng dụng trả kết quả, không gồm nạp mô hình.

| Ảnh | OCR | Trích xuất và đối chiếu | Toàn luồng | Kết quả |
|---|---:|---:|---:|---|
| Quán ăn | 11,9 giây | 35,6 giây | 48,9 giây | 2 dòng, 32.000 đồng |
| Nhà sách | 11,3 giây | 26,4 giây | 39,3 giây | 4 dòng, 92.000 đồng |

Qwen gán địa chỉ vào tên quán và bỏ sót bảng nhà sách. Bộ đối chiếu dùng vùng tên ở đầu ảnh và bốn dòng có bằng chứng OCR để khôi phục kết quả. Số lượng, đơn giá và thành tiền trên cả sáu dòng đều có vùng nguồn và khớp phép tính. Lỗi dấu tên quán và hai tên hàng cuối xuất hiện ngay ở OCR. Hệ thống giữ cảnh báo để người dùng kiểm tra.

## Chuyển phiên bản trong R8

Gói v10.5.2 được tạo trước khi v10.4 suy luận ảnh R8 đầu tiên. Lượt v10.4 dừng sau 16 ảnh, chưa chấm điểm. Lượt v10.5.2 bắt đầu lại từ ảnh đầu trên cùng 200 chứng từ gốc, bốn biến thể mỗi chứng từ. Giữ nguyên dữ liệu, bộ chấm, 10 ngưỡng và thời hạn 180 giây. Không dùng lại dự đoán v10.4. Tiền tố `cpu-v104-r8` thuộc mã mẫu gốc. Phiên bản chạy được xác định bằng trường `release` và mã băm bộ chạy trong `frozen.json`.

### R8 dừng ở 305/800 ảnh

VietDoc lưu được 284 kết quả xử lý thành công và 21 trường hợp hết giờ. Đây là số tác vụ hoàn tất, chưa thể suy ra độ chính xác của các trường hoặc dòng hàng. Không chấm phần còn lại và không tính các ảnh chưa chạy là lỗi. Toàn bộ 800 ảnh R8 được loại khỏi lần kiểm định tiếp theo.

Có 11 hóa đơn và 10 phiếu bán lẻ vượt thời hạn 180 giây. Bộ chấm tính mỗi lượt quá hạn là một lần không có JSON hợp lệ. Ngay cả khi tất cả ảnh khác đều hợp lệ, hai loại chỉ có thể đạt tối đa 389/400 (97,25%) và 390/400 (97,50%). Cả hai đều thấp hơn ngưỡng 98%. Đây là giới hạn trên, chưa phải kết quả chấm toàn bộ R8. [GPU R6](v10-final-r6-report.md) đạt 400/400 ở mỗi loại trên một bộ ảnh khác.

Trong 21 lượt quá hạn, trung vị thời gian OCR là 15,7 giây và trung vị thời gian còn lại của tác vụ là 164,4 giây. Ở 12 lượt quá hạn đầu tiên, bước rút gọn giữ nguyên toàn bộ 160–165 khối OCR. Có 10 trường hợp không định vị được đủ tiêu đề và hai trường hợp khung tiêu đề chồng nhau. Chưa xác định được liệu tất cả các trường hợp này có thể phục hồi đủ năm nhãn cột hay không.

### Thử nghiệm riêng v10.5.3 trên DEV

Để thử lỗi tách khung, nhóm ghép hai nhãn cột kề nhau thành một khối trong bản sao OCR của bốn bảng DEV. Giữ nguyên nội dung các dòng hàng và nhãn đánh giá. So sánh bằng cùng bộ tách token của Qwen Q8_0.

| Bảng DEV | Token trước | Token sau | Ô đúng khi phát lại đầu ra cũ |
|---|---:|---:|---:|
| Hóa đơn F06 | 7.477 | 2.621 | 150/150 |
| Phiếu bán lẻ F06 | 7.154 | 2.312 | 150/150 |
| Hóa đơn F07 | 7.514 | 2.429 | 145/150 |
| Phiếu bán lẻ F07 | 7.174 | 2.299 | 150/150 |

Tổng số token đầu vào giảm 67,0%. Trên hóa đơn F07, trước khi tách kiểm tra dòng đầu khỏi kiểm tra cột, một dự đoán mâu thuẫn khiến cả bảng bị loại. Sau thay đổi, 29 dòng đủ bằng chứng được giữ lại. Dòng đầu thiếu xác nhận nên ứng dụng hiển thị cảnh báo. Không dùng phép tính để bổ sung số tiền.

Riêng hóa đơn F07 được sinh lại bằng Qwen CPU. Khâu sinh và kiểm chứng mất 91,3 giây với 2.429 token vào và 319 token ra. Kết quả đúng 8/8 trường đơn, 29/30 dòng và 145/150 ô. Lượt này dùng OCR DEV đã lưu, không đo lại toàn luồng. Sáu đầu vào gốc gồm bốn bảng và hai ảnh thật cho cùng đầu vào Qwen và kết quả khi phát lại. Chưa có đánh giá độc lập cho v10.5.3. Không thay bản chạy R8 giữa chừng.

Khi chỉ giữ ba dòng tham chiếu, lần thử bổ sung trên hóa đơn F07 hết thời gian trong bước sinh. Tải máy khác nhau giữa các lần đo nên chưa thể kết luận nguyên nhân là số dòng. Bộ chạy v10.5.3 giữ cách chọn dòng tham chiếu đã được kiểm tra trước đó.

### Hai ảnh chụp trên v10.5.3

Đã chạy lại từ hai tệp gốc qua đăng ký, đăng nhập, tải lên và nhận dự đoán trong Chrome. Các trường và số vùng nguồn khớp kết quả v10.5.2. Cả sáu dòng đều có bằng chứng số lượng, đơn giá và thành tiền. Vẫn cần kiểm tra dấu tên quán và hai tên hàng cuối của ảnh nhà sách.

| Ảnh | OCR | Trích xuất và đối chiếu | Toàn luồng | Kết quả |
|---|---:|---:|---:|---|
| Quán ăn | 56,5 giây | 81,6 giây | 144,1 giây | 2 dòng, 32.000 đồng |
| Nhà sách | 51,5 giây | 64,9 giây | 121,4 giây | 4 dòng, 92.000 đồng |

Máy đang tạo bộ dữ liệu ở mức ưu tiên thấp. Một lần đo trong lúc chạy ảnh quán ăn ghi nhận 972 MiB RAM khả dụng và 2.545 lượt đọc trang bộ nhớ mỗi giây. Tải máy khác nhau giữa các lần chạy nên hai ảnh này chưa đủ để tách tác động của bản sửa khỏi tác động của tài nguyên máy.

### Thiết kế R9

R9 dùng 100 phiếu bán lẻ và 100 hóa đơn tổng hợp, chia đều cho bốn bố cục mới. Mỗi bản gốc có bốn biến thể. Kiểm tra độc lập dựa trên 13 danh sách loại trừ, gồm tất cả các mẫu R8 đã xử lý và chưa xử lý. Giữ nguyên bộ chấm, thời hạn 180 giây và năm ngưỡng cho từng loại chứng từ. Kết quả GPU R6 là mốc tham khảo trên một quần thể khác.

| Thành phần đã khóa | SHA-256 |
|---|---|
| Bộ chạy v10.5.3 | `923b36eee91042c79487963c99a9becd33b4cb2dccc753cf8b0bdbdfc7bd438d` |
| Kế hoạch R9 | `a0c417a60e25187bee2cd67ba23282cea9b8c490f36a38ccab6f12bcdb9e8460` |
| Danh sách loại trừ R8 | `919f7d7b0fd580a011b38be7df2478b24fc39e9f299b22023ff9a5c2302ed122` |

### Kết quả R9 ngày 15/12/2026

CPU v10.5.3 đạt 10/10 ngưỡng. Hai lượt dùng cùng mã bộ chấm nhưng khác ảnh và bố cục. Các cột GPU lấy từ [điểm chi tiết R6](v1-acceptance/r6/quality.json) và [kiểm tra JSON R6](v1-acceptance/r6/raw_schema.json). Chênh lệch bao gồm cả ảnh hưởng của dữ liệu và cấu hình xử lý.

| Chỉ số | Ngưỡng | Phiếu bán lẻ CPU | GPU | Hóa đơn CPU | GPU |
|---|---:|---:|---:|---:|---:|
| JSON gốc hợp lệ | 98% | 99,50% | 100% | 99,00% | 100% |
| Trường đơn hiện rõ | 85% | 99,66% | 100% | 98,91% | 100% |
| Tổng tiền hiện rõ | 95% | 99,62% | 100% | 98,67% | 100% |
| Ô đúng trong dòng đã ghép | 85% | 98,62% | 98,81% | 98,90% | 98,91% |
| Dòng đúng cả năm ô | 75% | 85,58% | 88,88% | 88,15% | 90,76% |

Khi tính cả ô thuộc dòng không ghép được, CPU đúng 12.278/13.800 ô phiếu bán lẻ (88,97%) và 12.540/13.800 ô hóa đơn (90,87%). Với ảnh cắt, chỉ 664/920 dòng phiếu bán lẻ và 763/920 dòng hóa đơn đúng cả năm ô. Đây là nhóm cần kiểm tra kỹ khi duyệt.

Trong 800 lượt, 794 lượt thành công. Trung vị là 31,2 giây, p95 là 82,3 giây. Hai lượt quá hạn trùng với thời gian Windows tự ngủ. Bốn lượt khác hết ngân sách 180 giây trong bước trích xuất. Cả sáu vẫn được tính vào kết quả. SHA-256 của `independent1053-scores.json` là `f0e1991143c424b89b719aca498c64f55ca93bb588263e03b2e657e648dbaa1a`. Kết quả này không áp dụng cho v10.5.4.
