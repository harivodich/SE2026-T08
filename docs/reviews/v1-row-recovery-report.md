# Sửa mất dòng hàng — source29, chưa phải nghiệm thu V1

Source29 bổ sung recovery bảng từ năm header quan sát được và nguồn OCR thật.
Giá trị phải cùng dòng, tách ngang, nằm dưới header; không tái dùng block hoặc
nhận header chồng lấn. Chỉ chuẩn hóa chuỗi quan sát được, không tính tiền, đoán
ô thiếu, bbox hoặc confidence. Giữ dòng partial và cách viết model đã khớp nguồn;
raw model bất biến. Normalizer `schema-canonical-header-ocr-recovery.v5` từ chối
profile v4; flag/issue `OCR_TABLE_RECOVERED` bắt buộc review và acknowledge.

Astra phát hiện một lỗi ranh giới header–body, controller đã tái hiện bằng test
đỏ và sửa. Lượt review thứ hai xác nhận finding đã đóng theo source, nhưng kết
luận `insufficient-evidence` vì không nhận baseline renderer cũ. Controller đóng
đúng khoảng trống đó bằng 60 phép đối chiếu cùng catalog, geometry, RGB và PNG
bytes với source28 bất biến; không gọi verdict của reviewer là `pass` hoặc dùng
nó thay nghiệm thu V1.

| Nhóm replay | Receipt exact-row | Invoice exact-row | Gate đạt |
|---|---|---|---|
| DEV gốc 80 mẫu | 165/184 = 89,67% | 164/184 = 89,13% | 10/10 |
| DEV H01/H02 80 mẫu | 257/276 = 93,12% | 264/276 = 95,65% | 10/10 |
| DEV H03/H04 80 mẫu | 261/276 = 94,57% | 254/276 = 92,03% | 10/10 |
| R3 đã mở, 800 mẫu, chỉ chẩn đoán | 2457/2760 = 89,02% | 2653/2760 = 96,12% | 10/10 chẩn đoán |

Các phép replay giữ raw model/OCR, toàn bộ scalar/tổng tiền và evaluator không
đổi; không phải generation mới. B0 cũng được chạy lại bằng parser source29 trên
cùng 240 DEV, sáu phép tổng tiền không thoái lui. Không gọi kết quả chẩn đoán R3
là final độc lập: [R3 gốc vẫn thất bại 8/10](v1-final-r3-report.md).

[Kiểm thử](v1-development-evidence/r4/checks.json): 1.515 tests và 611 subtests
ứng dụng đạt; hai ca thiếu Torch/quyền symlink ở Windows chạy đạt trên Linux.
Data 43 tests và 127 subtests đạt; ba ca Java kiểm review/acknowledge đạt.
Native source29 đạt Java/PostgreSQL/OCR/Qwen cho hai loại, bảy bước browser mỗi
loại, restart/replay và restore; JAR cũ đọc được hai approved heads/canonical/
export từ bản restore riêng. Sáu đầu vào DEV dài nhất cho raw output trùng lượt
đã chứng kiến; Torch peak 4.839.428.096 bytes, NV chỉ lấy mẫu, không đo liên tục.

Docker source29 build/import offline đạt, private daemon/containerd dừng sạch.
Chưa chạy full-model/GPU trong container vì thiếu NVIDIA runtime. Chưa nghiệm
thu CPU/RAM16GB hoặc p95 toàn pipeline ≤5 giây; confidence vẫn null/flags.

[Manifest bằng chứng](v1-development-evidence/r4/manifest.json) giữ hash từng
báo cáo. Candidate R4 phải được kiểm bằng một final mới sau freeze, bốn bố cục
h07/h08 và chín exposure ledger; không hạ ngưỡng, bỏ mẫu hoặc tune lại bộ mới
sau khi xem điểm. Chưa có acceptance index hoặc quyền tự merge/deploy.
