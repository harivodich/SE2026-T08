![VietDoc — từ chứng từ đến dữ liệu có kiểm duyệt](docs/assets/vietdoc-banner.svg)

**VietDoc** giúp chuyển ảnh và PDF chứng từ tiếng Việt thành dữ liệu có cấu trúc. Người dùng đối chiếu với bản gốc, sửa các trường cần thiết rồi duyệt trước khi xuất JSON.

[![VietDoc CI](https://github.com/harivodich/SE2026-T08/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/harivodich/SE2026-T08/actions/workflows/ci.yml)

[Chạy thử](#chạy-thử) · [Giao diện](#giao-diện) · [Kết quả V1](#kết-quả-v1) · [Tài liệu](#tài-liệu)

## Giao diện

Ảnh chứng từ và dữ liệu trích xuất được đặt cạnh nhau để kiểm tra, chỉnh sửa và theo dõi cảnh báo.

![VietDoc xử lý ảnh hóa đơn chụp thật: giữ kết quả gốc, tổng tiền và cảnh báo các trường còn thiếu](docs/assets/review-workspace.png)

Ảnh hóa đơn chụp thật từ [ReceiptVQA](https://github.com/phong-lt/LiGT_VQA), tác giả Thanh-Phong Le và cộng sự, [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Nội dung pixel và kết quả OCR/Qwen được giữ nguyên, không điền tay; bản tải về đã bỏ metadata GPS: mẫu này đọc đúng tổng 32.000 đồng nhưng bỏ sót tên quán và hai dòng hàng. Đây là minh họa giới hạn thực tế, không phải kết quả nghiệm thu chất lượng. [Tải mẫu đã gỡ metadata](samples/receipt-real-00000002.jpg) · [Nguồn và checksum](samples/receipt-real-source.json).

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

## Chạy thử

Cần **Git, JDK 17** và Internet ở lần đầu để Maven Wrapper tải dependencies.

```powershell
git clone --branch main https://github.com/harivodich/SE2026-T08.git
cd SE2026-T08/backend
.\mvnw.cmd spring-boot:run "-Dspring-boot.run.profiles=demo"
```

Mở **[localhost:8080](http://localhost:8080/)** và đăng nhập bằng tài khoản local `demo` / `demo-change-me`.

1. Tải [receipt-demo.png](samples/receipt-demo.png) hoặc [invoice-demo.pdf](samples/invoice-demo.pdf).
2. Đối chiếu ảnh, sửa dữ liệu và chờ thông báo lưu thành công.
3. Xác nhận các điểm cần kiểm tra, duyệt rồi xuất JSON.

**Demo dùng dữ liệu mẫu có sẵn và H2 để thử thao tác; không chạy OCR/model thật.** Dữ liệu được giữ trong `backend/runtime/` sau khi dừng. Dùng `Ctrl+C` để dừng ứng dụng.

Linux/macOS: từ `backend/`, chạy `bash mvnw spring-boot:run -Dspring-boot.run.profiles=demo`. Xem [hướng dẫn đầy đủ](docs/usage.md) để chạy bằng Docker, xử lý lỗi hoặc đi qua từng thao tác trên giao diện.

### Chạy OCR và model V1

Môi trường đã kiểm: Linux, RTX 3060 12 GB, JDK 17, PostgreSQL 16 và Python 3.12. Runtime gồm OCR và Qwen3-1.7B với adapter đã tinh chỉnh; nhận gói model đã kiểm hash từ Lead, không cần train lại để sử dụng.

**[Hướng dẫn cài và chạy model thật →](backend/README.md#chạy-v1-với-postgresql-và-model-thật)**

Có thể thử [ảnh hóa đơn thật](samples/receipt-real-00000002.jpg) bằng runtime này. Profile `demo` ở trên chỉ thử giao diện bằng fixture, không nhận dạng nội dung ảnh.

Git không chứa trọng số model. Khả năng chạy model trên máy RAM 16 GB không GPU và suy luận trong GPU container chưa được nghiệm thu. V1 hiện là bản mã nguồn để chạy trong môi trường phù hợp, chưa có dịch vụ công khai.

## Kết quả V1

Candidate V1 đạt **10/10 ngưỡng nghiệm thu đã chốt** trên bộ kiểm thử cuối R5: **200 chứng từ gốc**, tạo thành **800 biến thể giả lập** thuộc bốn bố cục mới.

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
