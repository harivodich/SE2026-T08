![VietDoc — từ chứng từ đến dữ liệu có kiểm duyệt](docs/assets/vietdoc-banner.svg)

**VietDoc** giúp chuyển ảnh và PDF chứng từ tiếng Việt thành dữ liệu có cấu trúc. Người dùng đối chiếu với bản gốc, sửa các trường cần thiết rồi duyệt trước khi xuất JSON.

[![VietDoc CI](https://github.com/harivodich/SE2026-T08/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/harivodich/SE2026-T08/actions/workflows/ci.yml)

[Chạy ngoại tuyến](#chạy-ngoại-tuyến-trên-windows) · [Chạy thử](#chạy-thử) · [Kết quả V1](#kết-quả-v1) · [Tài liệu](#tài-liệu)

## Giao diện

Chọn một trường bên trái để xem vị trí trên ảnh bên phải. Đặt chuột trong vùng ảnh rồi giữ **Ctrl** và lăn chuột để phóng to. Bấm **Vừa khung** để xem lại toàn trang.

![VietDoc chạy trên CPU, tô vùng tổng tiền 32.000 đồng và hiển thị hai dòng hàng](docs/assets/review-offline.png)

VietDoc đọc được hai dòng hàng và tổng 32.000 đồng, nhưng còn sai dấu tên quán. Ảnh chụp màn hình giữ nguyên kết quả trước khi người dùng sửa. [Tải mẫu đã gỡ GPS](samples/receipt-real-00000002.jpg) · [ReceiptVQA](https://github.com/phong-lt/LiGT_VQA), Thanh-Phong Le và cộng sự · [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) · [Nguồn và mã kiểm tra](samples/receipt-real-source.json).

## Làm được gì?

| Công việc | VietDoc hỗ trợ |
|---|---|
| Nhập chứng từ | PNG, JPEG hoặc PDF một trang; chọn receipt hoặc invoice khi tải lên |
| Trích xuất dữ liệu | OCR, các trường thông tin và dòng hàng; giữ cảnh báo khi thiếu hoặc chưa rõ |
| Đối chiếu và chỉnh sửa | Xem ảnh gốc, vùng nguồn khi có, sửa dữ liệu và tự lưu thành bản chỉnh sửa mới |
| Giữ lịch sử | Giữ nguyên kết quả gốc; chạy lại tạo bản đề xuất mới để người dùng chọn nhận |
| Làm việc nhiều tab | Kiểm tra phiên bản khi lưu/duyệt, báo xung đột thay vì ghi đè bản mới |
| Duyệt và xuất | Kiểm trường bắt buộc, xác nhận cảnh báo, xuất JSON của đúng bản đã duyệt |

**Phạm vi V1:** chứng từ tiếng Việt một trang, chữ in, tối đa 30 dòng hàng. Chưa hỗ trợ chữ viết tay hoặc PDF nhiều trang.

## Chạy ngoại tuyến trên Windows

Bộ **Qwen-CPU** đã chuẩn bị sẵn chạy Java, H2, OCR và Qwen3-1.7B trên cùng máy. Trọng số LoRA đã được ghép vào mô hình rồi lượng tử hóa Q8_0. Khi mở ứng dụng, máy không cần Internet, GPU hay kết nối SSH. Bản clone Git không kèm mô hình và môi trường chạy.

1. Mở `Mo-VietDoc.cmd` trong **thư mục bộ chạy**. Giữ cửa sổ đó mở.
2. Vào [127.0.0.1:8913](http://127.0.0.1:8913/), đăng ký tài khoản cục bộ rồi đăng nhập.
3. Chọn **Hóa đơn bán lẻ**, tải ảnh JPG và chờ xử lý. Dòng “Dịch vụ AI · xử lý trực tuyến” chỉ cách Java gọi dịch vụ qua HTTP. Trong bộ này cả hai dịch vụ AI đều ở trên laptop.
4. Kiểm tra chữ, dấu, từng dòng tiền và cảnh báo trước khi duyệt. Dùng **Ctrl+C** trong cửa sổ khởi động để dừng.

**Kết quả chạy v10 trên hai ảnh thật** · Windows, Ryzen 7 8840HS, RAM 16 GB, CPU, ngày 13/12/2026.

| Ảnh | Sau đối chiếu OCR | Thời gian xử lý | Cần kiểm lại |
|---|---|---:|---|
| Quán ăn | 2 dòng, 32.000 đồng | 59,5 giây | Dấu tên quán |
| Nhà sách | 4 dòng, 92.000 đồng | 42,6 giây | Tên hai mặt hàng cuối |

Ở ảnh nhà sách, Qwen trả về tổng bằng 0 và không có dòng hàng. VietDoc đọc lại các ô theo tiêu đề bảng và vùng tổng tiền trên ảnh, giữ cảnh báo để người dùng đối chiếu. Hai ảnh chỉ minh họa cách hệ thống xử lý. [Chuẩn bị bộ chạy và kiểm tra ngoại tuyến](docs/offline-windows.md).

## Chạy thử

Chọn cách này khi chỉ muốn thử giao diện với dữ liệu mẫu.

Cần **Git, JDK 17** và Internet ở lần đầu để Maven Wrapper tải dependencies.

```powershell
git clone --branch develop https://github.com/harivodich/SE2026-T08.git
cd SE2026-T08/backend
.\mvnw.cmd spring-boot:run "-Dspring-boot.run.profiles=demo"
```

Mở **[localhost:8080](http://localhost:8080/)** và đăng nhập bằng tài khoản local `demo` / `demo-change-me`.

1. Tải [receipt-demo.png](samples/receipt-demo.png) hoặc [invoice-demo.pdf](samples/invoice-demo.pdf).
2. Đối chiếu ảnh, sửa dữ liệu và chờ thông báo lưu thành công.
3. Xác nhận các điểm cần kiểm tra, duyệt rồi xuất JSON.

**Demo dùng dữ liệu mẫu có sẵn và H2 để thử thao tác; không chạy OCR/model thật.** Dữ liệu được giữ trong `backend/runtime/` sau khi dừng. Dùng `Ctrl+C` để dừng ứng dụng.

Linux/macOS: từ `backend/`, chạy `bash mvnw spring-boot:run -Dspring-boot.run.profiles=demo`. Xem [hướng dẫn đầy đủ](docs/usage.md) để chạy bằng Docker, xử lý lỗi hoặc đi qua từng thao tác trên giao diện.

### Chạy OCR và Qwen trên GPU

Môi trường đã kiểm: Linux, RTX 3060 12 GB, JDK 17, PostgreSQL 16 và Python 3.12. Runtime gồm OCR và Qwen3-1.7B với adapter đã tinh chỉnh; nhận gói model đã kiểm hash từ Lead, không cần train lại để sử dụng.

**[Hướng dẫn cài và chạy model thật →](backend/README.md#chạy-v1-với-postgresql-và-model-thật)**

Có thể thử [ảnh hóa đơn thật](samples/receipt-real-00000002.jpg) bằng runtime này. Profile `demo` ở trên chỉ thử giao diện bằng fixture, không nhận dạng nội dung ảnh.

Gói V1 dùng bộ chuẩn hóa v5. Bản phát triển đã bổ sung xử lý mép bảng hóa đơn ở v10 và cần tạo cấu hình riêng theo hướng dẫn trên. Chưa triển khai dịch vụ công khai.

## Kết quả V1

Bản V1 đã phát hành đạt **10/10 ngưỡng nghiệm thu** trên bộ R5 gồm **200 chứng từ gốc**, tạo thành **800 biến thể giả lập** thuộc bốn bố cục mới. Bảng này chỉ áp dụng cho phiên bản đã kiểm trong R5. Cấu hình CPU Q8_0 và bộ chuẩn hóa v10 chưa được nghiệm thu trên bộ độc lập tương đương.

| Chỉ số | Receipt | Invoice |
|---|---:|---:|
| JSON gốc đúng schema | 100,00% | 100,00% |
| Trường đơn có nhãn hiện diện | 100,00% | 100,00% |
| Tổng tiền có nhãn hiện diện | 100,00% | 100,00% |
| Ô bảng đã ghép đúng | 97,33% | 94,76% |
| Dòng đúng đủ năm ô | 83,99% | 81,01% |

Các tỷ lệ trường đơn/tổng tiền tính trên trường có nhãn hiện diện; ô bảng là kết quả có điều kiện sau ghép. Các biến thể cùng chứng từ có tương quan. Kết quả trên dữ liệu giả lập **không bảo đảm độ chính xác tương tự trên hóa đơn thực tế**; dữ liệu vẫn cần người dùng kiểm và duyệt.

[Báo cáo R5 và mẫu số đầy đủ](docs/reviews/v1-final-r5-report.md) · [Model card](docs/reviews/v1-model-card.md) · [Dataset card](docs/reviews/v1-dataset-card.md) · [Evidence nghiệm thu](docs/reviews/v1-acceptance/index.json)

## Bên trong VietDoc

| Thành phần | Vai trò |
|---|---|
| Java 17 · Spring Boot · Thymeleaf | Giao diện, phân quyền, tác vụ xử lý, các bản chỉnh sửa, duyệt và xuất |
| PostgreSQL 16 | Lưu dữ liệu nghiệp vụ và quản lý vòng đời tác vụ |
| Python 3.12 · OCR · Qwen3-1.7B | Tiền xử lý, đọc chữ, trích xuất và đối chiếu nguồn |
| GitHub Actions · Docker | Kiểm thử, điều kiện phát hành và đóng gói ứng dụng |

Java giữ quyền ghi cơ sở dữ liệu nghiệp vụ. Python chạy dịch vụ tính toán nội bộ; Qwen nhận text/vị trí OCR. Ảnh và dữ liệu nguồn được kiểm rồi đưa vào vùng lưu trữ của Java trước khi hoàn tất tác vụ.

[Kiến trúc](docs/architecture.md) · [Cấu trúc source](docs/source-structure.md) · [Compute contract](specs/contracts/compute-api.md)

## Tài liệu

| Bạn muốn… | Đọc tại đây |
|---|---|
| Chạy demo, dùng giao diện, xử lý lỗi | [Hướng dẫn sử dụng](docs/usage.md) |
| Cài PostgreSQL và runtime model | [Backend & vận hành](backend/README.md) |
| Làm việc với Python/OCR | [Python README](src/vietdoc/README.md) |
| Xem CI, release và rollback | [CI/CD](docs/cicd.md), [hạ tầng](infra/README.md) |
| Kiểm chứng luồng ứng dụng | [Nghiệm thu main](docs/reviews/v1-main-postmerge-verification.md), [báo cáo phát triển](docs/reviews/v1-development-report.md) |
| Làm việc cùng nhóm | [Team workflow](docs/team/workflow.md), [Git Flow](docs/git-flow.md) |

Phát triển trên branch riêng → PR vào `develop` → đồng bộ `main` bằng merge commit. Xem [lịch sử commit](https://github.com/harivodich/SE2026-T08/commits/main/) và [Issue/Project](https://github.com/users/harivodich/projects/1) để theo dõi công việc.
