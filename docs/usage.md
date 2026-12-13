# Hướng dẫn sử dụng và vận hành VietDoc

Ứng dụng trích xuất và kiểm duyệt chứng từ tiếng Việt: **ảnh/PDF → OCR → trích xuất trường và dòng hàng → người dùng kiểm tra, sửa, duyệt → xuất JSON**.

Phạm vi V1: receipt/invoice một trang, chữ in, tối đa 30 dòng hàng. Người dùng chọn loại chứng từ khi tải lên. Không hỗ trợ chữ viết tay, PDF nhiều trang hoặc loại thứ ba.

## Nguồn kiểm chứng V1

[PR111](https://github.com/harivodich/SE2026-T08/pull/111) đã được Lead merge vào `main` bằng merge commit `62d11dca785b432186cd6eb0958eb01293c6ae86`. Đây là mốc runtime V1 đã nghiệm thu ban đầu. Bản vá ngày 03/12/2026 tách metadata chỉ dùng offline khỏi response API; [báo cáo bản vá](reviews/v1-maintenance-20261203.md) phân biệt bằng chứng mới với kết quả R5 được giữ nguyên. Chưa triển khai dịch vụ công khai. [CI sau merge](https://github.com/harivodich/SE2026-T08/actions/runs/46960869935) đã đạt 18/18 jobs ở attempt 3. Hai lượt trước lỗi tải Maven trước khi test; log được giữ. [Kiểm chứng main](reviews/v1-main-postmerge-verification.json) ghi clone mới, ancestry và hai luồng browser với model thật.

Bản v10 trên GPU đạt 10/10 ngưỡng trên [R6](reviews/v10-final-r6-report.md). Với laptop Windows, xem [kết quả CPU trên hai ảnh thật](offline-windows.md) để biết thời gian xử lý và các lỗi còn lại.

Final R5 đạt **10/10 ngưỡng đã chốt**, trên 200 chứng từ gốc/800 biến thể synthetic thuộc bốn bố cục chưa dùng để phát triển. Hai loại đều đạt schema/scalar/tổng tiền 100%; dòng có đủ năm ô đúng đạt 83,99% receipt và 81,01% invoice. Các biến thể cùng chứng từ có tương quan, không phải 800 chứng từ độc lập. Xem [R5](reviews/v1-final-r5-report.md), [model card](reviews/v1-model-card.md), [dataset card](reviews/v1-dataset-card.md) và [acceptance packet](reviews/v1-acceptance/index-r5.json).

Các lượt [R1](reviews/v1-final-report.md), [R2](reviews/v1-final-r2-report.md), [R3](reviews/v1-final-r3-report.md) và [R4 chưa mở](reviews/v1-final-r4-preflight-and-r5-plan.md) giữ nguyên. Điểm synthetic không bảo đảm mọi chứng từ thực tế đều đúng. Confidence vẫn null/flags, bắt buộc kiểm trước duyệt. CPU/RAM 16 GB, suy luận trong GPU container và p95 toàn pipeline ≤ 5 giây **chưa được nghiệm thu**.

## Chọn cách chạy

| Chế độ | Chuẩn bị | Mục đích |
|---|---|---|
| [Windows ngoại tuyến](offline-windows.md) | Bộ Qwen-CPU đã chuẩn bị trên ổ dữ liệu | Nhận dạng tại máy, Java và H2, cổng 8913 |
| Demo local | Git, JDK 17; Maven Wrapper tải Maven/dependencies lần đầu | Thử giao diện bằng fixture và H2; không chạy OCR/model thật |
| GPU | Linux, JDK 17, PostgreSQL 16, Python 3.12, GPU và hai gói V1 đã kiểm mã băm | Tạo cấu hình riêng cho bản phát triển, chạy OCR/Qwen qua Java |

V1 đã được nghiệm thu trên Linux với RTX 3060 12 GB, RAM 64 GB và Torch 2.14.1+cu126. Bản CPU v10 đã chạy thử trên Windows với RAM 16 GB. Git không chứa trọng số. Nếu chỉ có mã nguồn, bạn có thể thử giao diện bằng chế độ demo.

## 1. Clone và chạy demo

1. Clone `main`, không dùng shallow clone nếu cần toàn bộ lịch sử:

   ```powershell
   git clone --branch develop https://github.com/harivodich/SE2026-T08.git
   cd SE2026-T08
   java -version
   ```

   Cần JDK 17 và `JAVA_HOME` đúng; repository hiện public và có thể clone trực tiếp.

2. Chạy từ repository root trên PowerShell:

   ```powershell
   cd backend
   .\mvnw.cmd spring-boot:run "-Dspring-boot.run.profiles=demo"
   ```

   Linux/macOS dùng `bash mvnw spring-boot:run -Dspring-boot.run.profiles=demo` trong `backend/`. Lần đầu cần Internet để tải Maven/dependencies. Không cần chạy lại toàn bộ tests để mở demo.

3. Mở [http://localhost:8080/](http://localhost:8080/), đăng nhập `demo` / `demo-change-me`. Tài khoản chỉ dành cho local. Cổng bận thì đặt `$env:SERVER_PORT="8081"` trước khi chạy và mở cổng tương ứng.

4. Chọn receipt, tải [receipt-demo.png](../samples/receipt-demo.png); thử invoice bằng [invoice-demo.pdf](../samples/invoice-demo.pdf). Mẫu là dữ liệu hư cấu. Demo dùng kết quả fixture để thử workflow, không đo chất lượng OCR.

5. Dừng bằng `Ctrl+C`. H2 và file nằm trong `backend/runtime/`, được giữ qua restart. Không xóa khi cần giữ dữ liệu.

### Demo bằng Docker

Từ repository root, khi Docker đã có sẵn:

```powershell
docker build -f backend/Dockerfile -t vietdoc-web:v1 .
docker volume create vietdoc-demo-data
docker run --rm --name vietdoc-demo -p 127.0.0.1:8080:8080 -e SPRING_PROFILES_ACTIVE=demo -v vietdoc-demo-data:/data vietdoc-web:v1
```

Volume giữ dữ liệu sau khi container dừng. Đây vẫn là H2/fixture; không mở cổng demo ra Internet.

## 2. Dùng giao diện từ tải lên đến xuất JSON

### Đăng ký tài khoản

Ở màn hình đăng nhập, chọn **Chưa có tài khoản? Đăng ký**. Nhập tên đăng nhập
3–50 ký tự thường ASCII, số, dấu chấm, gạch dưới hoặc gạch ngang; bắt đầu bằng
chữ hoặc số. Mật khẩu cần ít nhất 12 ký tự, tối đa 72 byte UTF-8; chữ có dấu
có thể chiếm nhiều byte. Nhập lại mật khẩu rồi chọn **Tạo tài khoản**.
Đăng ký thành công đưa về form đăng nhập, không tự đăng nhập. Dùng tài khoản
vừa tạo để tiếp tục; tài khoản mới có danh sách chứng từ riêng, ban đầu trống.

Tên đã có được báo ngay; không ghi đè tài khoản cũ. Sau lỗi gửi form, nhập lại
mật khẩu. Đăng ký giới hạn 5 lần/phút và đăng nhập 15 lần/phút theo địa chỉ
kết nối tới server; khi bị giới hạn, đợi một phút. Giới hạn nằm trong từng
process, không thay thế kiểm soát lưu lượng cho triển khai công khai. Khi đứng
sau reverse proxy, không tự tin `X-Forwarded-For` từ client.
Chưa có khôi phục mật khẩu qua email; nên lưu mật khẩu trong trình quản lý mật khẩu.
Ứng dụng chưa triển khai công khai; đăng ký không thay đổi chế độ xử lý:
demo vẫn dùng fixture, chỉ runtime `http` có compute/model sẵn sàng mới chạy OCR thật.

### Đối chiếu và xuất kết quả

1. **Tải chứng từ:** chọn đúng receipt/invoice và một file PNG/JPEG/PDF một trang. Giới hạn upload 20 MB, ảnh 20 triệu pixel; file lỗi hoặc PDF nhiều trang bị từ chối.
2. **Chờ xử lý:** theo dõi job chờ/chạy/thành công hoặc lỗi. Model thật còn cần render/OCR/extraction; không có cam kết hoàn tất trong 5 giây. Xem mã lỗi trước khi thử lại.
3. **Đối chiếu:** chọn một ô dữ liệu để tô vùng nguồn tương ứng trên ảnh bên phải; có thể bấm **Xem vùng nguồn** ở cảnh báo để tới ô đó. Không có geometry đã xác minh thì ứng dụng báo rõ, không vẽ tọa độ thay thế. Bấm xem nguồn không tự xác nhận đã đọc cảnh báo. Khung nguồn chỉ cho biết văn bản OCR được lấy ở đâu, không chứng minh chữ/dấu đã đọc đúng. Thiếu/mơ hồ giữ null và cảnh báo. Bảng bị cắt tiêu đề có thể giữ ô khớp OCR với cảnh báo vai trò cột do model suy luận; phải kiểm lại.
4. **Sửa và lưu:** chỉnh scalar/dòng hàng, nhập lý do khi cần; chờ báo tự lưu thành công trước khi chuyển tài liệu. Sửa tạo revision mới, không đổi prediction gốc. Tiền/số lượng lưu bằng decimal strings.
5. **Xung đột:** nếu tài liệu đổi ở tab khác, tải lại bản hiện tại rồi áp dụng phần sửa cần giữ. HTTP 409 bảo vệ bản mới; bấm lặp không bỏ qua được.
6. **Chạy lại:** rerun tạo candidate, giữ nguyên bản đang sửa. Chỉ nhận candidate sau khi đối chiếu; xem lịch sử revision ở chế độ chỉ đọc.
7. **Duyệt:** bổ sung mọi trường bắt buộc, xác nhận đã review và đánh dấu cảnh báo đã đọc. Lỗi blocking chặn duyệt; xử lý model thành công không tự duyệt.
8. **Xuất JSON:** xuất revision đã duyệt. Cùng revision/exporter version cho cùng bytes/checksum. Sửa tiếp tạo revision mới, cần duyệt lại để xuất bản mới. Đăng xuất khi xong.

Trong workspace đối chiếu, nếu giá trị đang sửa chưa được lưu, chú thích vùng
nguồn nói rõ vùng đó thuộc kết quả đã lưu. Hàng mới không mượn nguồn của hàng
khác; xóa hàng không làm dịch vùng nguồn sang một hàng sai. Xem revision lịch
sử dùng ảnh và metadata của chính revision đó. Trên điện thoại, chọn ô rồi dùng
**Xem ảnh chứng từ** để chuyển sang ảnh; **Về dữ liệu** để quay lại.

Trong vùng ảnh, giữ **Ctrl + lăn chuột** để phóng/thu riêng ảnh và highlight,
từ mức vừa khung đến 600%; form không đổi kích thước. Bỏ Ctrl để cuộn ảnh.
Chọn **Vừa khung** để trở về ban đầu. Khi vùng ảnh có focus, có thể dùng phím
`+`, `-` và `0` tương ứng. Mở chứng từ khác sẽ đưa ảnh về mức vừa khung.

## 3. Chạy OCR/model thật

Nếu có bộ Windows, mở [hướng dẫn chạy không cần mạng](offline-windows.md). Các lệnh bên dưới dùng cho máy Linux có GPU. Bộ chuẩn hóa của bản phát triển khác V1, cần chạy bước tạo cấu hình riêng trong hướng dẫn backend.

Làm theo [Backend README — PostgreSQL và model thật](../backend/README.md#chạy-v1-với-postgresql-và-model-thật): khôi phục runtime, cài môi trường, tạo token, chạy Python/Java, kiểm readiness, thử hai loại chứng từ và dừng process.

Nhận riêng hai archive từ Lead; không có trong Git:

| Tệp | SHA-256 |
|---|---|
| `VietDoc-V1-candidate-runtime-kit.tar.gz` | `731a99a4a814f06e26c5dfea1e3049ad4bcad7fc8833cd0742d96560e086af33` |
| `VietDoc-V1-source31-runtime-overlay.tar.gz` | `9a58d63bc516d4d6aa29f3d3bdb34f489d7ac11bffcbb3acec064ee7cbc2f31c` |

Không cần fine-tune lại để dùng V1. Giữ base revision, adapter, OCR/profile, config và hash trong [runtime handoff](reviews/v1-runtime-handoff.md). CLI mặc định B0/artifact v1; V1 phải chọn rõ Qwen/artifact v2/schema decoder.

## 4. Lỗi thường gặp

| Hiện tượng | Kiểm tra/cách xử lý |
|---|---|
| Không mở được trang | Giữ terminal Java đang chạy, xem log khởi động/`SERVER_PORT`, thử `/health/live` đúng cổng |
| Maven không tải được | Kiểm mạng tới Maven Central, proxy, log; thử lại khi kết nối phục hồi. Không sửa test/đổi pin để bỏ qua |
| Đổi seed nhưng không đăng nhập được | Seed chỉ tạo username chưa có; đổi `SEED_PASSWORD` không reset user cũ. Kiểm tài khoản/DB, không xóa database |
| Liveness 200 nhưng Python readiness 503 | Process sống nhưng release/runtime chưa sẵn sàng. Kiểm manifest, weights, dependency, SHA; không chuyển fixture để che lỗi |
| Job lỗi HTTP compute | Hai service phải cùng token/manifest, URL kết thúc `/internal/v1/compute`, cùng thư mục attempts |
| Không thấy vùng nguồn | Geometry có thể unavailable; không tự tạo tọa độ. Xem canonical của đúng revision/run |
| Không duyệt được | Kiểm trường bắt buộc, blocker, xác nhận review/cảnh báo và current revision |
| Hết GPU/RAM | Dùng host phù hợp; chỉ dừng process của mình. Demo là chế độ riêng, không phải fallback inference |

## 5. Kiến trúc và tài liệu

Java 17/Spring Boot/Thymeleaf giữ phân quyền, PostgreSQL durable jobs, revisions, duyệt/export. Python private compute chạy preprocess → OCR → Qwen3-1.7B + adapter → chuẩn hóa/đối chiếu evidence. Qwen nhận text/vị trí OCR, không nhận ảnh trực tiếp; Python không có credential business DB.

Java kiểm correlation/path/hash/dimensions, promote assets sang committed storage trước completion. Python attempts và Java storage là hai vùng riêng. Không có nguồn thì không tự điền value/bbox/confidence. Xem [scope](../specs/scope.md), [approval policy](../specs/approval-policy.md), [compute protocol](../specs/contracts/compute-api.md), [confidence policy](reviews/v1-confidence-policy.md).

| Cần tra | Tài liệu |
|---|---|
| CI, required gates, release/rollback | [CI/CD](cicd.md) |
| Native Java→PG→OCR/Qwen→browser, restore | [Báo cáo phát triển](reviews/v1-development-report.md) |
| Python extras/OCR | [Python README](../src/vietdoc/README.md) |
| Docker và phạm vi đã kiểm | [Infrastructure](../infra/README.md) |
| Source/kiến trúc | [Source structure](source-structure.md), [architecture](architecture.md), [ADR](adr/README.md), [UML](uml/README.md) |
| Làm việc nhóm | [Team index](team/README.md), [workflow](team/workflow.md), [Git Flow](git-flow.md) |

Source active: `backend/`, `src/vietdoc/`, `tests/`, `infra/`. `web/`, `migrations/` và Python business scaffold là legacy; [snapshot thiết kế](design/v1/README.md) giữ làm lịch sử. Không commit token, dataset gốc, weights, runtime storage hoặc thông tin cá nhân.

### Lịch sử sau clone

```bash
git log --oneline --graph --decorate main
git rev-list --count main
git rev-list --no-merges --count main
```

Clone thường tại `62d11dc` có 257 commit reachable trên `main`, gồm 207 commit không phải merge; cả 73 SHA trong kiểm kê gốc là tổ tiên của `main`. Số tăng khi có commit mới, không phải số PR. Đây là số liệu lịch sử trước đợt bảo trì 03/12/2026. Repo tiếp tục dùng merge commit; các SHA đã thay đổi do bảo trì được đối chiếu bằng bảng ánh xạ ở cuối tài liệu.

## Đồng bộ sau bảo trì lịch sử ngày 03/12/2026

Ba thông điệp commit cũ đã được sửa để bỏ trailer ghi công công cụ. Nội dung, số commit, tác giả chính và ngày giờ được giữ; SHA của các commit liên quan và hậu duệ đã thay đổi. Các báo cáo nghiệm thu cũ vẫn ghi đúng SHA tại thời điểm chạy; dùng [bảng ánh xạ](reviews/history-rewrite-mapping-20261203.json) để tra phiên bản tương ứng. Chữ ký của commit bị viết lại không còn hợp lệ và đã được bỏ.

Nếu đang giữ bản clone trước bảo trì, lưu riêng công việc chưa bàn giao rồi clone repository vào thư mục mới. Không merge hoặc push lại các nhánh từ lịch sử cũ. Chỉ chuyển những thay đổi chưa tích hợp bằng patch đã kiểm; không chuyển các commit lịch sử đã có trong main.
