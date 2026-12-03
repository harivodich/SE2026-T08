# Kiểm chứng main V1 sau PR111 — 03/12/2026

Main `62d11dca785b432186cd6eb0958eb01293c6ae86`, hai parent oldmain `076cbb827374233e0e01ecd25d4fe56d70f34846` và develop `a09b726829e05fc85002be0da45a64feec526894`. [PR111](https://github.com/harivodich/SE2026-T08/pull/111) do owner merge, không squash/rewrite.

[Main push CI46960869935](https://github.com/harivodich/SE2026-T08/actions/runs/46960869935), attempt3:18/18 jobs SUCCESS, không skip. Các lượt trước lỗi tải Maven trước test; không sửa source/gate để làm xanh.

Clone thường mới từ GitHub main, không shallow:257 reachable commits/207 non-merge. Cả73SHA gốc trong kiểm kê đều là tổ tiên main; 195runtimefiles khớp source31. Không tính số PR thành số commit hoặc sửa author/date.

Đã chạy lại đúng luồng ứng dụng main theo yêu cầu: receiptPNG/invoicePDF trên Java/PostgreSQL16/OCR/Qwen thật, mỗi loại7browserchecksPASS: upload, sửa revision, rerun giữ head, nhận candidate, lịch sử read-only, trường bắt buộc chặn duyệt, duyệt/xuất JSON kiểm hash. Hai loại tạo document/export riêng. JAR đã kiểm được tái sử dụng sau đối chiếu runtime source không đổi. FileJSON kèm theo ghi document/export/hash/source/JAR; không có password/token/nonce.

Các testservice và PostgreSQL riêng đã dừng sau kiểm; không thay dịch vụ của người khác. Không chạy lại final800case, training, stress, restart/restore hay Docker không đổi; tái sử dụng evidence có hash phù hợp. FinalR5 đã đạt10/10 giữ nguyên. MainCI nativeB0+candidatepacket không được gọi là một lượt Qwen mới; hai browserrun trên host ở đây dùng actualQwen.

[Receipt nguồn](v1-main-postmerge-verification.json), [R5](v1-final-r5-report.md), [runtime handoff](v1-runtime-handoff.md). Chưa publicdeploy/tag; CPU16GB/GPUcontainer/p95≤5giây và oldwrite/compute không được xác nhận.
