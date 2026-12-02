# Kiểm tra dữ liệu R4 và kế hoạch nghiệm thu R5

## Kết luận hiện tại

V1 chưa đạt nghiệm thu. Lần final đã chấm gần nhất là [R3, đạt 8/10 ngưỡng](v1-final-r3-report.md).
R4 bị từ chối ở bước kiểm tra dữ liệu, trước khi chạy OCR/model hoặc chấm điểm.
Không có điểm chất lượng R4 và không có mẫu R4 nào được công nhận là final hợp lệ.

R4 có 200 chứng từ gốc, bốn bố cục và 800 biến thể. Bộ dựng lại từ nguồn chạy thành công,
nhưng kiểm tra với chín sổ dữ liệu đã tiếp xúc phát hiện hai chứng từ receipt không có dòng hàng
trùng hash nội dung, dữ liệu chuẩn và dữ liệu chuẩn gốc; mỗi chứng từ có bốn biến thể.
Đây không phải trường hợp chỉ trùng hash của nhãn đã bị che hoàn toàn.
Giữ nguyên toàn bộ dữ liệu, seed, manifest, bản đóng băng và lỗi R4; không thay riêng hai mẫu,
không nhận một tập con 198 mẫu và không bỏ điều kiện chống rò rỉ.

## Sửa công cụ dữ liệu

CI Ubuntu phát hiện thêm lỗi cột đơn vị của bố cục h08: diện tích chữ là 54 px,
trong khi từ “quyển” ở DejaVu Sans 18 pt rộng 55,96875 px. Arial 18 pt chỉ cần 49 px.
Bản sửa đo độ rộng từ và chuyển đúng phần thiếu từ cột mô tả, giữ nguyên tổng chiều rộng bảng.
Nếu cột mô tả không còn đủ chỗ, công cụ vẫn từ chối; không cắt chữ hoặc giảm cỡ chữ.

Đã tái hiện lỗi trước khi sửa. Kiểm tra DejaVu phần render và giá trị đạt 15 tests,
102 subtests. Đối chiếu với source29 trên Arial đạt 80 ca khớp tuyệt đối RGB, PNG và tọa độ,
bao gồm cả bốn revision bố cục và các mức 0/1/3/12/30 dòng.
Bốn file test Data liên quan trên Arial đạt 39 tests và 115 subtests.
Đây là bằng chứng công cụ, không phải điểm chất lượng model hay bằng chứng CI mới đã xanh.

## Quy tắc được chốt trước khi tạo R5

R5 là một quần thể mới hoàn toàn: 200 chứng từ gốc, 100 mỗi loại, 50 mỗi bố cục;
bốn biến thể trên mỗi chứng từ và các mức dòng hàng giữ nguyên. Giữ các bố cục h07/h08:
chưa có OCR/model, đầu ra hoặc điểm số của chúng được dùng để sửa/chọn candidate.
Các biến thể có tương quan; không coi 800 ảnh là 800 chứng từ độc lập.

Giữ seed toàn cục của R4 là `3779524148134274335`, không tìm seed cho kết quả thuận lợi.
Namespace `v1-final-r5-independent-20261202` tạo các ID và seed từng chứng từ mới;
không tuyên bố giữ nguyên các giá trị từng chứng từ của R4.

`value_revision=2` áp dụng cho toàn bộ quần thể, trước khi biết mẫu nào trùng hoặc model đọc đúng:

- Ngày thuộc năm 2027, lấy không hoàn lại bằng phép hoán vị có seed trên 365 ngày.
- Mọi đơn giá có hàng hóa cộng thêm 500 từ miền cũ `1000*k`, với `k=1..999`.
- Số lượng, tên hàng, đơn vị và quy tắc thiếu scalar dùng nguyên bộ sinh cũ theo từng ID R5 mới.
  Giữ các lượt lấy mẫu này nghĩa là so với `value_revision=1` ở cùng ID R5, không phải so với R4.
- Thành tiền, tạm tính và tổng tiền được tính bằng `Decimal`; giữ quy tắc thuế/chiết khấu.
- Manifest ghi revision, miền giá trị và hash nguồn; dựng lại phải khớp toàn bộ manifest.
  Mặc định revision 1 giữ hành vi cũ.

2026 và 2027 đều có 365 ngày, cùng độ dài ngày ISO. Độ dài tên, số dòng, thiếu dữ liệu,
font, bố cục, crop và độ nhiễu không được giảm. Miền giá có cùng 999 lựa chọn, tăng 500
và có thể tạo cách viết tổng tiền khó hơn. Đây là thay đổi miền dữ liệu synthetic được công bố,
không phải bằng chứng tổng quát hóa sang hóa đơn thực. Không tuyên bố đã kiểm toán năm của
mọi bộ sinh lịch sử: điều kiện hash/nội dung/nguồn/ảnh đầy đủ với chín sổ đã pin vẫn bắt buộc.

## Điều kiện mở final

1. Kiểm thử công cụ trên cả Arial và DejaVu, kiểm nguồn và CI của bản sửa.
2. Đóng băng source/candidate đã được kiểm, trước khi tạo bất kỳ membership R5 nào.
   Giữ nguyên source29 và các bằng chứng R4 lịch sử, không sửa lại hash cũ.
3. Sinh R5 một lần theo quy tắc trên, kiểm dựng lại, đóng gói và xác minh ở thư mục nhận mới.
   Nếu kiểm dữ liệu thất bại thì dừng; không thay mẫu, đổi seed hoặc mở model.
4. Chạy OCR/model một lần sau khi mọi pin và custody hợp lệ, giữ đủ mọi kết quả/lỗi.
5. Chấm nguyên bộ theo cùng mười ngưỡng: mỗi loại raw JSON đúng schema ≥98%, scalar ≥85%,
   tổng tiền ≥95%, ô bảng sau ghép ≥85%, dòng đủ năm ô chính xác ≥75%.

Model, weights, cấu hình suy luận và normalizer v5 không đổi trong bản sửa công cụ này.
Chỉ tái sử dụng các phép đo DEV có dependency khớp byte; kiểm ứng dụng trên source mới được
thực hiện riêng. Chất lượng final, Docker đầy đủ với GPU, hiệu năng máy 16 GB và release
`main` không được suy ra từ các phép kiểm công cụ hoặc review source.

Astra `gpt-6-astra high` đã review source và chốt phạm vi sửa sau khi làm rõ namespace;
kết luận này chỉ áp dụng cho source được cung cấp. Reviewer không chạy test, không đọc
dữ liệu final và không thay thế nghiệm thu hoặc quyết định merge của người phụ trách.
