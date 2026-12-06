# Đăng ký tài khoản và rà soát tính năng VietDoc

## Thiết kế được chọn

Đăng ký bằng username/mật khẩu, không dùng email hoặc dịch vụ ngoài. Tạo xong
quay về đăng nhập; không cấp token/session đăng nhập trong response đăng ký.
Giữ form, màu và bố cục workspace hiện tại. Người dùng mới dùng cùng cơ chế
ownership, job và model thật như tài khoản được cấp trước đây.

- Username mới: 3–50 ký tự ASCII thường, số, dấu `.`, `_`, `-`; ký tự đầu phải
  là chữ/số. Từ chối khoảng trắng/uppercase, không tự sửa input. Kiểm trùng với
  tên cũ không phân biệt hoa thường. Giữ nguyên đăng nhập exact-case của tài
  khoản cũ. Seed chỉ chạy trước khi server nhận traffic; không mở API seed.
- Mật khẩu ít nhất 12 Unicode code points, nhiều nhất 72 UTF-8 bytes cho BCrypt.
  Không trim, normalize hoặc truncate. Login quá giới hạn trả lỗi đăng nhập
  chung thay vì exception500. BCrypt12 và hash session token giữ nguyên.
- POST `/api/v1/auth/register`: anonymous nhưng bắt buộc CSRF, HTTP201 `{user}`,
  không nhận role/owner từ request. Đang đăng nhập phải logout trước khi tạo
  tài khoản khác. Tên đã dùng trả409. Không ghi password trong log/response.
- DB UNIQUE username là hàng rào cho hai signup đồng thời. Flush trong service
  transactional; controller chỉ đổi unique violation23505 thành409 sau rollback
  và khi một transaction mới xác nhận username đã có. Lỗi DB khác giữ lỗi500.
- Rate limit trước BCrypt: đăng ký5/phút, login15/phút, theo remote address của
  kết nối, không tin X-Forwarded-For. Map có admission bound20.000, cleanup TTL.
  Limit theo process, không tuyên bố distributed rate limiting.

## Kế hoạch triển khai

Thực hiện theo writing-plans → TDD → verify; task.yaml hiện hành là nguồn tiến
độ duy nhất. Không commit/push/merge hoặc deploy production trong phạm vi này.

1. Thêm test HTTP/service cho201 không auto-login/hash mật khẩu, input xấu,
   duplicate/concurrent signup, CSRF, rate limit và giữ login/seed cũ.
2. Thêm registration trong AuthService/AuthController, whitelist chính xác route
   trong SecurityConfig. Không sửa migration V1 hoặc đổi lịch sử user hiện có.
3. Thêm API client và toggle đăng nhập/đăng ký. Có xác nhận mật khẩu, autocomplete
   new-password, clear secret sau submit/toggle; lỗi vẫn giữ username để sửa.
4. Kiểm Node suite và build/test Java trong folder riêng trên nvit-train, dùng
   JDK/Maven/repository cache sẵn. Không đổi runtime/model/DB dùng chung.
5. Chạy JAR mới ở cổng test riêng, tạo tài khoản qua browser, login, upload ảnh
   thật, chờ nativeOCR/Qwen và đối chiếu result/provenance. Kiểm tài khoản khác
   không xem được document/page/job/run/revision của người khác.
6. Ghi source/hash/evidence, cập nhật hướng dẫn và dọn thư mục build/test tạm;
   giữ artifact tối thiểu nếu cần để người dùng xem preview đang chạy.

## Rà soát theo luồng và mức ưu tiên

| Vùng tính năng | Hiện trạng/việc cần làm | Ưu tiên |
| --- | --- | --- |
| Tạo tài khoản → đăng nhập → logout | Thiếu signup; bổ sung backend/frontend và guards ở lượt này | P0 |
| Phân quyền dữ liệu | Có owner scoping; kiểm lại với user mới trên API/native | P0 |
| Mật khẩu/CSRF/rate/uniqueness | Giữ BCrypt/session, sửa byte limit và map admission bound | P0 |
| Upload/loại tệp/dimensions | Đã có giới hạn/type validation; dùng nguyên guard và kiểm native upload | P0 |
| Job/cancel/retry/lease | Đã có durable PostgreSQL; không thay model runner để thêm signup | P1 |
| OCR/extract/evidence/review | Có native flow và chọn nguồn theo field; chữ/dấu có thể sai, không hardcode | P1 |
| Save/history/conflict/approve/export | Có immutable prediction/CAS/ack/export guards; reuse checks không đổi | P1 |
| Lỗi mạng/input và khả năng dùng form | Giữ form, thêm thông báo signup rõ và lock khi đang gửi | P1 |
| Model thật trên nhiều dữ liệu mới | Cần dữ liệu được phép và nhãn chuẩn; không train tiếp vô căn cứ | P1 |
| Reset mật khẩu/email/MFA | Chưa có delivery/recovery identity; không thêm link giả hoặc luồng reset yếu | Sau MVP |
| Nhiều trang/handwriting/loại thứ ba | Ngoài scope đã chốt; không thêm âm thầm | Ngoài phạm vi |

Đây là inventory dựa trên source và evidence hiện có; chỉ đánh đạt sau kiểm tra
thực tế. Không coi việc ghi kế hoạch hoặc AI review là nghiệm thu chức năng.

## Kết quả triển khai và kiểm chứng

- Backend/frontend đã có đăng ký, xác nhận mật khẩu, trả về đăng nhập và thông
  báo lỗi; giữ form, CSS và bố cục workspace đã duyệt.
- Java: 77 tests đạt, build JAR đạt. Frontend: 75 tests đạt. Kiểm browser 24 điều
  kiện đạt, gồm đăng ký, đăng nhập, workspace mới trống, mobile, bàn phím,
  lỗi trùng tên và xem kết quả OCR thật. `git diff --check` đạt.
- PostgreSQL thực: hai đăng ký đồng thời trả 201/409; tài khoản khác không đọc
  được document/page/job/run/revision, danh sách export/audit hoặc tạo job trên
  tài liệu không thuộc mình. 18 điều kiện bảo mật đạt trước thay đổi initializer;
  logic owner/AuthService/AuthController không đổi sau kiểm này. Bản JAR cuối
  kiểm lại signup/login và native OCR; không coi bằng chứng cũ là check của SHA mới.
- Seed chuyển từ ApplicationRunner sang InitializingBean để hoàn tất trước khi
  server nhận đăng ký; lỗi seed làm khởi động thất bại. Có regression cho lifecycle.
- Luồng mới trên hóa đơn thật giữ prediction bất biến: job SUCCEEDED, tổng
  tiền 32000, hai dòng hàng. Dấu tên quán vẫn sai và giữ cảnh báo. Không thay
  weights, sửa gold hoặc điền tay để tạo kết quả đẹp.

Giới hạn còn lại: chưa có khôi phục mật khẩu/email/MFA, chưa triển khai public
hoặc rate limiter nhiều instance. Chất lượng OCR trên ảnh mới cần đánh giá riêng;
không suy từ một hóa đơn sang độ chính xác toàn hệ thống. Các kiểm tra workflow
save/approve/export được giữ trong Node/Java suite; không chạy lại toàn bộ benchmark
model hoặc final holdout vì model không đổi.

## Nguồn thiết kế

[Spring Security password storage](https://docs.spring.io/spring-security/reference/6.5/features/authentication/password-storage.html),
[form/autofill](https://developer.chrome.com/docs/modern-web-guidance/guides/forms/autofill-sign-in-form).
CLI Modern Web Guidance chưa có cache nên dùng guide chính chủ. Giữ confirm
password vì chưa có recovery email; không thêm link quên mật khẩu không hoạt động.
