# Xử lý lỗi

2026-12-24 — Tích ô trước đây dựng lại toàn bộ giao diện nên mất vị trí cuộn. Cập nhật ô xác nhận và nút duyệt tại chỗ. Các lần cập nhật cùng tác vụ giữ tiến độ hoạt ảnh. Xem [kiểm thử giao diện](../../backend/src/test/js/app.test.js).

2026-12-24 — Chrome có thể thiếu tệp thứ hai dù máy chủ xuất thành công. Bản Review dùng liên kết tải tệp cùng nguồn, kèm **Tải lại JSON** theo phiên bản thay cho URL Blob bị thu hồi ngay. Kiểm thử trên Chrome với hồ sơ mới đã tải hai tệp liên tiếp, khớp SHA-256 và schema. Một phiên Chrome cũ vẫn cần thử lại.
