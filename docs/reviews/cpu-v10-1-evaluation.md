# VietDoc CPU v10.1 trên laptop

## So sánh trực tiếp trên 80 ảnh R6

Mỗi cấu hình nhận cùng ảnh và loại chứng từ. Nhóm đối chứng gồm 20 bản gốc, mỗi bản có bốn biến thể. Trong từng bố cục, nhóm lấy năm chứng từ đầu theo mã gốc, với số dòng lần lượt là 0, 1, 3, 12 và 30. Kết quả GPU lấy từ lần chạy R6 đã lưu và chấm lại đúng các mã này. Không dùng các điểm dưới đây để chọn mô hình.

| Chỉ số | Mức cần đạt | Receipt CPU | Receipt GPU | Invoice CPU | Invoice GPU |
|---|---:|---:|---:|---:|---:|
| JSON gốc đúng schema | 98% | 97,50% | 100% | 100% | 100% |
| Trường đơn hiện diện | 85% | 76,32% | 100% | 84,54% | 100% |
| Tổng tiền hiện diện | 95% | 88,46% | 100% | 88,46% | 100% |
| Ô đúng trong các dòng ghép được | 85% | 97,53% | 98,98% | 96,05% | 99,01% |
| Dòng đúng đủ năm ô | 75% | 73,55% | 88,77% | 77,17% | 90,58% |

CPU đạt 4/10 ngưỡng, GPU đạt 10/10. Trong 40 ảnh mỗi loại, chỉ 26 ảnh có tổng tiền hiện diện. CPU đạt 23/26 ở cả hai loại. Khoảng cách lớn nhất là 23,68 điểm phần trăm ở trường đơn của receipt. Hai cấu hình chạy các bộ nhận dạng chữ khác nhau. CPU dùng Q8_0 và rút gọn đầu vào cho bảng dài, nên chênh lệch không đo riêng tác động của lượng tử hóa.

Thời gian xử lý trung vị là 57,2 giây. Phân vị 95 là 180,0 giây. Phép đo chất lượng cấp ngân sách riêng cho OCR và sinh JSON như quy trình đánh giá mô hình. Một lần OCR hết giờ được tính là thất bại. Năm ảnh chạm hoặc vượt giới hạn 180 giây mà ứng dụng Java áp dụng cho toàn bộ tác vụ. Người dùng có thể gặp thêm lỗi thời gian khi chạy qua giao diện.

### Vì sao bản laptop thấp điểm hơn?

Hai bản dùng cùng họ Qwen3-1.7B và cùng bộ chuẩn hóa v10 nhưng nhận dữ liệu khác nhau. GPU dùng OCR `canonical-neural-trim250-header-fragments.v3`. CPU dùng `canonical-neural-numeric-cpu.v1`, chuyển một phần chữ sang bộ đọc Transformer và kiểm tra chéo các số. CPU còn dùng Q8_0 qua llama.cpp, ràng buộc JSON bằng GBNF và rút gọn bảng dài. Vì các yếu tố này thay đổi cùng lúc, kết quả đo mức chênh giữa hai cấu hình triển khai.

**Đối chứng chéo trên 79 ảnh có đầu ra ở cả hai bản.** Một ảnh receipt hết thời gian OCR vẫn tính trong bảng 80 ảnh ở trên. Bảng dưới loại riêng ảnh này vì thiếu đầu vào để phát lại. Bốn phép thử dùng chung hàm [đối chiếu nguồn](../../src/vietdoc/ml/qwen_evidence.py) với OCR và JSON gốc đã lưu. Hai tổ hợp chéo chỉ kiểm tác động ở bước đối chiếu, không chạy lại mô hình với một prompt mới.

| OCR dùng để đối chiếu | JSON do Qwen sinh | Trường đơn đúng | Tổng tiền đúng | Dòng đúng đủ năm ô |
|---|---|---:|---:|---:|
| CPU | CPU | 262/317 | 46/51 | 416/522 |
| CPU | GPU | 297/317 | 46/51 | 418/522 |
| GPU | CPU | 282/317 | 51/51 | 467/522 |
| GPU | GPU | 317/317 | 51/51 | 467/522 |

- **Tiền.** Ở cả năm trường hợp bị bỏ trống, JSON gốc của cả hai bản đều có tổng đúng. OCR CPU cho ba chuỗi khác chữ số và hai chuỗi có cùng chữ số nhưng không xác minh được theo quy tắc chuẩn hóa. Giữ JSON CPU và đổi nguồn đối chiếu sang OCR GPU khôi phục đủ năm giá trị. Đọc đúng chuỗi chữ số chưa chứng minh đúng đơn vị và dấu phân cách.
- **Dòng hàng.** Giữ JSON CPU và đổi nguồn OCR giúp thêm 51 dòng đúng. Chỉ đổi JSON giúp thêm hai dòng. Có 49 trong 51 dòng chênh lệch nằm ở nhóm bảng được rút gọn. Nhóm này có nhiều dòng và chính bước rút gọn phụ thuộc số ô OCR xác minh được. Cần thử trên cùng đầu vào trước khi kết luận tác động riêng của rút gọn.
- **Trường đơn.** Trong 55 trường sai, 17 địa chỉ và 18 số hóa đơn chỉ khác chữ hoa–thường sau chuẩn hóa Unicode. Bộ đối chiếu bỏ qua hoa–thường khi tìm vùng nguồn nhưng [bộ chấm](../../src/vietdoc/evaluation/policy.py) giữ phân biệt này. Với mã hóa đơn, hãy kiểm lại nguyên văn trước khi xuất. Hai mươi trường còn lại được khôi phục khi thay OCR CPU bằng OCR GPU và giữ nguyên JSON CPU.

**Kiểm tra đầu vào Qwen.** Chuỗi văn bản OCR trùng hoàn toàn ở 29/79 ảnh. Khi dựng lại nội dung tin nhắn theo cùng quy tắc băm, có 26 cặp trùng nội dung và số token. Trong 26 cặp này, 24 cặp có cùng JSON và cả 26 cho cùng dữ liệu sau đối chiếu trên nguồn CPU. Trong 53 cặp khác nội dung, 23 cặp dùng đầu vào rút gọn, 30 cặp còn lại khác dữ liệu OCR. Tập nhỏ này chưa đủ để ước lượng riêng mức giảm chất lượng do Q8_0.

### Ưu tiên thử tiếp trên DEV

1. Chạy cùng ảnh và cùng vùng cắt với bộ đọc của GPU trên CPU, sau đó so với bộ đọc hai mô hình của laptop. Đo thời gian, lỗi chữ số, tỷ lệ bỏ trống và lỗi tự điền riêng.
2. Giữ nguyên OCR, mẫu hội thoại, quy tắc JSON và đầu ra tối đa khi so các mức lượng tử hóa. Đo riêng trường hợp có và không rút gọn bảng.
3. Kiểm tra lại theo giới hạn 180 giây cho cả tác vụ. Ưu tiên không bỏ sót dòng và không nhận tiền thiếu bằng chứng. Lượt R7 v10.1 đã dừng ở 47 ảnh. [Lượt v10.3](cpu-v10-3-dev.md) lưu riêng toàn bộ dự đoán.

## Các thay đổi đã thử trên dữ liệu phát triển

- **Bộ nhớ.** Trên sáu đầu vào DEV, bộ nhớ riêng của llama.cpp ở lượt cuối giảm từ 1.804 xuống khoảng 1.417 MiB khi tắt cache phiên. Phép thử đo bộ nhớ chỉ sinh ba token mỗi lượt. Trong lượt đối chứng dài, số đo cuối mỗi yêu cầu thành công nằm quanh 1.417–1.420 MiB. Đây không phải tổng bộ nhớ của cả ứng dụng.
- **Bảng dài.** Nếu đủ mười dòng với năm ô có nguồn riêng, bộ chạy CPU bỏ các khối đã xác minh khỏi phần gửi Qwen. Bộ kiểm tra cuối vẫn nhận OCR đầy đủ. Trên một mẫu DEV 30 dòng, thời gian bước trích xuất giảm từ khoảng 281 xuống 33 giây khi dùng lại đầu vào OCR. Sau đối chiếu, mẫu này có 29 dòng. Khung dòng đầu chạm tiêu đề nên cần kiểm thủ công.
- **Giới hạn.** Lượt thử cũ dừng sau 21 ảnh do áp lực RAM. Bốn lần Qwen hết giờ và một yêu cầu bị ngắt được giữ trong nhật ký riêng. Lượt đối chứng báo ở trên bắt đầu lại từ ảnh đầu với cùng một phiên bản CPU cho cả 80 ảnh.

## Tài liệu đối chiếu

[Hướng dẫn chạy trên Windows](../offline-windows.md) · [Bộ chỉ số](../team/v1-quality-policy.json) · [R6 trên GPU](v10-final-r6-report.md)
