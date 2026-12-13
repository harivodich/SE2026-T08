# MVP đối chiếu hóa đơn thật — thiết kế và kế hoạch

> Thực hiện theo `superpowers:executing-plans`. Trạng thái thực thi nằm trong
> task hiện hành ở output; tài liệu này mô tả thiết kế và tiêu chí, không là
> một bảng tiến độ khác. Phương án do agent chọn theo yêu cầu tự phân tích/làm.

**Goal:** Người dùng đi từ ảnh thật qua OCR/model, kiểm vùng nguồn của từng giá
trị, lưu/duyệt và xuất đúng revision; không phải tin một kết quả OCR không chắc.

**Architecture:** Giữ Java/PostgreSQL, private Python compute và contract hiện
có. Frontend dùng metadata đã được Java nhận, không gọi model mới hoặc suy đoán
tọa độ. Chỉ thay tương tác chọn nguồn trong workspace đang có.

**Tech Stack:** Thymeleaf, JavaScript modules, SVG, Node test runner; runtime
OCR/Qwen và PostgreSQL thử nghiệm hiện có trên host.

**Spec:** `specs/approval-policy.md`, `specs/scope.md`, metadata contract hiện có.

## Ràng buộc

- Giữ form, màu, tiếng Việt và bố cục dữ liệu trái/ảnh phải đã chốt.
- Không hardcode tên/chữ, điền tay prediction, đổi ảnh/nhãn/gold hoặc ngưỡng V1.
- Không train tiếp nếu không có giả thuyết và dữ liệu thích hợp. Không đem kết
  quả synthetic hoặc hai ảnh debug thành bằng chứng độ chính xác độc lập.
- Không thêm dependency, đổi API/schema, tự acknowledge cảnh báo hoặc tự duyệt.
- Giữ auth/CSRF/CAS/idempotency/autosave; không redraw form khi chỉ chọn nguồn.
- Không commit/push/PR/merge/deploy; nghiệm thu bằng snapshot local.

## Chọn phương án

Luồng thật hiện lấy được scalar, tổng tiền và 2/4 dòng hàng của hai ảnh đã kiểm;
một số tên/dấu vẫn sai. Tiếp tục đổi recognizer hoặc train nhỏ chưa đem lại lợi
ích ổn định. Chọn hoàn thiện việc đối chiếu có nguồn và kiểm lại workflow để
MVP dùng được dù OCR chưa hoàn hảo. Không thêm loại chứng từ hoặc dashboard.

## Increment 1 — nối ô nhập với vùng nguồn thật

**Files:** `backend/src/main/resources/static/app.js`, `styles.css`,
`backend/src/test/js/app.test.js`.

1. Viết test fail cho chọn scalar, mất evidence, geometry sai, item sau xóa
   hàng, hàng mới, head/revision đổi và chọn nguồn không sửa/duyệt dữ liệu.
2. Khi focus một ô, chỉ hiện polygon của metadata tương ứng. Dùng SVG đã có;
   giữ pixel ảnh và normalized geometry. Caption tiếng Việt nói trường nào
   đang được đối chiếu hoặc chưa có vùng nguồn đã xác minh.
3. Resolve item bằng stable row ID giữa editor và head; không lấy index hiện
   tại gán cho metadata của một hàng cũ. Không có ID khớp thì không có nguồn.
4. Cảnh báo có path hợp lệ có nút xem nguồn riêng ngoài label checkbox. Chọn
   nguồn không tích checkbox, không thay reviewed paths, không gửi save/approve.
5. Khi dữ liệu đã sửa nhưng chưa lưu, nói rõ vùng nguồn thuộc kết quả đã lưu;
   không tuyên bố giá trị mới đã được OCR xác minh.
6. Chuyển document/head/history phải xóa selection cũ. History vẫn xem đúng
   metadata của revision đó. Polling và lỗi mạng giữ caret/draft như trước.
7. Chạy Node suite hiện có và browser thật: mouse/Tab, cảnh báo, resize/mobile,
   thiếu nguồn và stale/history; giữ nguyên form và không overflow ngang.

## Increment 2 — nghiệm thu luồng nghiệp vụ thật

**Reuse:** `scripts/ci/native_e2e.py`, service/DB thử nghiệm đang có và hai ảnh
gốc có hash. Tái sử dụng inference không đổi; chạy lại chỉ boundary bị đổi.

1. Ghi source/model/config/input pins, kiểm readiness/provider thật và provenance.
2. Kiểm hai ảnh thật vẫn có immutable prediction, metadata hợp lệ, trạng thái
   draft; thử approve thiếu acknowledge phải bị từ chối. Không sửa prediction
   chỉ để nghiệm thu.
3. Kiểm save/review/approve/export bằng chứng từ hư cấu trong account/DB test:
   nguồn gốc và nội dung mẫu rõ ràng, không coi test thao tác là quality score.
4. Kiểm export chỉ bản đã duyệt, bytes/hash ổn định; stale save/approve bị chặn;
   rerun không ghi đè head đã có. Dùng test/evidence cũ nếu source/input không đổi.
5. Đồng bộ hướng dẫn đúng tính năng, ghi giới hạn OCR và kết quả thật. Dọn đúng
   artifact test tạm trên host sau khi evidence đã archive/kiểm hash.

## Review focus và điều kiện kết thúc

- Index hàng thay đổi không làm highlight nhầm chứng từ/hàng.
- Thiếu/sai geometry phải báo không có nguồn; tuyệt đối không vẽ hộ.
- Focus/nhấn nút không làm mất caret/draft hoặc tự xác nhận cảnh báo.
- Selection của head cũ không lẫn vào candidate/history hoặc document khác.
- Dữ liệu export và approval vẫn theo server authority, không theo trạng thái SVG.

Hoàn thành khi tương tác mới có test/browser evidence và workflow thật được
kiểm ở boundary liên quan. OCR sai dấu còn lại phải ghi rõ; không gọi đó là
OCR hoàn hảo hay đổi kết luận chất lượng V1 đã đóng băng.

Modern Web Guidance CLI chưa có cache và không truy cập registry trong sandbox;
dùng tài liệu gốc [focus](https://developer.mozilla.org/en-US/docs/Web/API/Element/focus_event)
và [SVG visibility](https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Attribute/visibility).
