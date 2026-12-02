# Kết quả final R3 — chưa đạt V1

**Đạt 8/10 ngưỡng; chưa đủ điều kiện phát hành V1.** Candidate `v1-r3-inline-scalar-dev` được chạy một lượt trên 200 chứng từ gốc/800 biến thể đã khóa. Cả hai loại đều chưa đạt ngưỡng dòng hàng chính xác 75%. [Final đầu 4/10](v1-final-report.md) và [R2 8/10](v1-final-r2-report.md) giữ nguyên.

| Chỉ số | Receipt | Invoice | Ngưỡng mỗi loại |
|---|---|---|---|
| JSON gốc đúng schema | 100.00% (400/400); đạt | 100.00% (400/400); đạt | 98% |
| Scalar hiện diện | 100.00% (1080/1080); đạt | 100.00% (2071/2071); đạt | 85% |
| Tổng tiền | 100.00% (300/300); đạt | 100.00% (300/300); đạt | 95% |
| Ô bảng đã ghép | 97.47% (4591/4710); đạt | 97.11% (4739/4880); đạt | 85% |
| Dòng đúng đủ năm ô | 31.81% (878/2760); chưa đạt | 32.50% (897/2760); chưa đạt | 75% |

97,47% và 97,11% là độ đúng có điều kiện trên các ô đã ghép, không phải độ chính xác toàn bảng. Mỗi loại có 13.800 ô được gán nhãn; receipt còn 9.090 ô và invoice còn 8.920 ô chưa ghép. Các dòng mất vẫn nằm trong mẫu số exact-row; không loại mẫu lỗi để tăng điểm. Scalar false-fill bằng 0 cho cả hai loại trong lượt này.

Đơn vị độc lập là 200 chứng từ gốc, không phải 800 biến thể. Bốn bố cục receipt-h05/h06 và invoice-h05/h06 có 50 gốc mỗi bố cục; mỗi gốc có clean/mild/crop/unreadable cùng split. Các tầng 0/1/3/12/30 dòng giữ nguyên. Đây là dữ liệu hư cấu một trang, không chứng minh khái quát lên hóa đơn thật.

Candidate/source/model/policy đã khóa trước membership. Native OCR và Qwen hoàn tất đủ 800 mẫu trong 9.328,07 giây; scorer chạy 3.104,95 giây trên môi trường renderer/font gốc và dự đoán lưu. Không chạy lại model, đổi gold, ngưỡng hoặc membership. [Mười gate](v1-final-r3-evidence/quality-gates.json), [số đếm/lát cắt](v1-final-r3-evidence/quality.json) và [provenance](v1-final-r3-evidence/provenance.json) cho phép đối chiếu. Báo cáo đầy đủ, ảnh, gold và raw output giữ ngoài Git; bản rút gọn không chứa nội dung từng chứng từ.

Phân tích ban đầu sau khi mở R3: model sinh 5.617 dòng, serving giữ 1.918; bộ đọc header/hình học sẵn có phân nhóm được 5.349 dòng, gồm 5.256 dòng đủ năm ô đơn. Đây là số đếm chẩn đoán, chưa phải chất lượng của phương án sửa. Một số giá trị model xung đột với vai trò cột OCR, nên guard hiện tại từ chối; chưa được kết luận mọi dòng bị loại đều phục hồi an toàn. Không nới kiểm tra tiền, nguồn hoặc geometry để vượt gate.

R3 đã mở nên chỉ dùng cho chẩn đoán DEV về sau. [Exposure ledger](../../datasets/manifests/v1-final-r3-exposure-20261202.json) lưu đủ 800 identities/hashes; candidate sửa phải được kiểm DEV, khóa lại và đánh giá trên final mới độc lập với toàn bộ nguồn đã lộ. Không dùng cùng R3 làm kiểm định độc lập lần nữa.

Native Java/PostgreSQL/OCR/Qwen, browser, restart/restore và Docker build/import source28 là các bằng chứng riêng còn hợp lệ. Chúng không thay thế gate chất lượng thất bại. Chưa chạy full-model/GPU trong container, chưa nghiệm thu CPU/RAM16GB hoặc p95 toàn pipeline ≤5 giây; confidence vẫn null/flags, bắt buộc người dùng review. Không tạo acceptance index hoặc tự merge/deploy.
