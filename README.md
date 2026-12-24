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

1. Mở `Mo-VietDoc.cmd` trong thư mục **Qwen-CPU-v10.5.4**. Chờ dòng `VietDoc CPU ready` và giữ cửa sổ mở.
2. Vào [127.0.0.1:8913](http://127.0.0.1:8913/). Đăng ký tài khoản cục bộ ở lần đầu, sau đó đăng nhập.
3. Chọn **Hóa đơn bán lẻ**, tải [ảnh mẫu thật](samples/receipt-real-00000002.jpg) đã lưu trên máy và chờ xử lý.
4. Chọn ô tổng tiền để xem vùng tương ứng trên ảnh. Kiểm tra tên quán, các khoản tiền và từng dòng hàng. Tích **Tôi đã đối chiếu…**, chọn **Duyệt bản này** rồi **Xuất JSON**. Nếu chưa thấy tệp, chọn **Tải lại JSON**.
5. Chọn **Dừng VietDoc** trong cửa sổ **VietDoc | Điều khiển** và xác nhận, hoặc nhấn **Ctrl+C** trong cửa sổ khởi động. Giữ thư mục `runtime` để lần sau có thể mở lại dữ liệu.

**Trước khi trình bày**, hãy lưu ảnh mẫu trên laptop và thử toàn bộ luồng khi đã ngắt Wi-Fi. Chỉ mở một phiên VietDoc. Dòng “Dịch vụ AI · xử lý trực tuyến” cho biết Java gọi dịch vụ qua HTTP. Trong bộ này, Java, OCR và Qwen đều chạy trên cùng laptop qua `127.0.0.1`.

**Kết quả chạy v10.5.4 trên hai ảnh thật** · Windows, Ryzen 7 8840HS, RAM 16 GB, CPU, ngày 15/12/2026.

| Ảnh | Sau đối chiếu OCR | Thời gian xử lý | Cần kiểm lại |
|---|---|---:|---|
| [Quán ăn](samples/receipt-real-00000002.jpg) | 2 dòng, 32.000 đồng | 65,3 giây | Dấu tên quán |
| Nhà sách (ảnh trong bộ chạy ngoại tuyến) | 4 dòng, 92.000 đồng | 54,0 giây | Tên hai mặt hàng cuối |

Thời gian tính từ lúc bấm tải lên trong Chrome đến lúc ứng dụng trả kết quả, chưa tính khởi động. Cả sáu dòng đều khớp số lượng, đơn giá và thành tiền. Hai ảnh chỉ minh họa cách hệ thống xử lý. Với bảng dày, cần kiểm tra dòng đầu sát tiêu đề và đếm lại số dòng trước khi duyệt. [Cách chuẩn bị và kiểm tra ngoại tuyến](docs/offline-windows.md).

**Bảng dài.** Trên bốn bảng DEV gồm hai ảnh rõ và hai ảnh có nhiễu, v10.5.4 trả đủ 120 dòng, đúng 600/600 ô sau chuẩn hóa và 24/24 trường đơn có nhãn hiện rõ. Mỗi ảnh mất từ 48,9 đến 65,9 giây qua Chrome. Đây là các mẫu đã dùng trong quá trình phát triển. [Lịch sử sửa lỗi số lượng và tiêu đề cột](docs/reviews/cpu-v10-5-quantity.md).

**Kiểm định độc lập.** Bản CPU v10.5.3 đạt 10/10 ngưỡng trên [R9](docs/reviews/cpu-v10-5-quantity.md#kết-quả-r9-ngày-15122026). Trong 800 ảnh tổng hợp có 794 lượt thành công và 6 lượt quá hạn. Trung vị là 31,2 giây, p95 là 82,3 giây. Kết quả này chỉ áp dụng cho v10.5.3. Bản v10.5.4 đã thay đổi cách xử lý lần thử thứ hai của Qwen.

### CPU và GPU trên cùng ảnh

**v10.3** chọn cách đọc theo nền trang. Bản thử dùng cấu hình GPU trên CPU cho mọi ảnh đã bỏ sót cả bảng nhà sách. Với nền tối, v10.3 dùng thêm bộ đọc thứ hai để đối chiếu chữ số. Với nền trắng chiếm đa số, VietDoc dùng bộ đọc của GPU trên CPU. [Quy tắc chọn bộ đọc](src/vietdoc/pipeline/ocr/SPEC.md).

Trên [16 ảnh phát triển cùng đầu vào](docs/reviews/cpu-v10-3-dev.md), v10.3 và GPU cùng đúng 72/72 trường đơn được chấm và 134/152 dòng đủ năm ô. Lượt chạy qua Chrome mất trung vị 66,4 giây, lâu nhất 176,3 giây. Hai ảnh chụp thật được kiểm riêng. Chưa có kết quả kiểm định độc lập cho v10.3.

Trong nhóm đối chứng gồm 80 ảnh R6 từ 20 chứng từ gốc, CPU v10.1 đạt **4/10 ngưỡng** và GPU v10 đạt **10/10**. Với mỗi loại chứng từ, CPU đọc đúng 23/26 tổng tiền có thể nhìn thấy, GPU đọc đúng 26/26. Cần kiểm tra số tiền trên ảnh trước khi duyệt. [Kết quả từng chỉ số và giới hạn của phép so sánh](docs/reviews/cpu-v10-1-evaluation.md).

Ở 79 ảnh có kết quả OCR từ cả hai bản, giữ JSON của Qwen CPU và đổi nguồn đối chiếu sang OCR GPU giúp khôi phục 5 tổng tiền và thêm 51 dòng đúng đủ năm ô. Bản laptop và bản GPU dùng hai cấu hình OCR khác nhau. Xem [phép kiểm chéo OCR và Qwen](docs/reviews/cpu-v10-1-evaluation.md#vì-sao-bản-laptop-thấp-điểm-hơn) để hiểu ảnh hưởng đến kết quả.

## Chạy thử

Chọn cách này khi chỉ muốn thử giao diện với dữ liệu mẫu.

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

### Chạy OCR và Qwen trên GPU

Môi trường đã kiểm: Linux, RTX 3060 12 GB, JDK 17, PostgreSQL 16 và Python 3.12. Runtime gồm OCR và Qwen3-1.7B với adapter đã tinh chỉnh; nhận gói model đã kiểm hash từ Lead, không cần train lại để sử dụng.

**[Hướng dẫn cài và chạy model thật →](backend/README.md#chạy-v1-với-postgresql-và-model-thật)**

Có thể thử [ảnh hóa đơn thật](samples/receipt-real-00000002.jpg) bằng runtime này. Profile `demo` ở trên chỉ thử giao diện bằng fixture, không nhận dạng nội dung ảnh.

Gói V1 gốc dùng bộ chuẩn hóa v5. Khi dùng mã trên `main` từ [PR #126](https://github.com/harivodich/SE2026-T08/pull/126), hãy tạo cấu hình v10 theo hướng dẫn trên để giữ các dòng hàng chạm mép tiêu đề bảng. Chưa triển khai dịch vụ công khai.

## Kết quả V1

Bản **v10 chạy GPU đạt 10/10 ngưỡng** trên bộ R10 sau khi hợp nhất PR #127. Nhóm dùng 200 chứng từ gốc tổng hợp thuộc bốn bố cục mới, mỗi chứng từ có bốn biến thể. Bản Windows dùng CPU và Q8_0 có [kết quả riêng trên hai ảnh thật](docs/offline-windows.md).

| Chỉ số | Receipt | Invoice |
|---|---:|---:|
| JSON gốc đúng schema | 100,00% | 100,00% |
| Trường đơn có nhãn hiện diện | 100,00% | 100,00% |
| Tổng tiền có nhãn hiện diện | 100,00% | 100,00% |
| Ô đúng trong các dòng ghép được | 98,89% | 98,77% |
| Dòng đúng đủ năm ô | 90,22% | 90,98% |

Trong 800 ảnh, 560 ảnh có tổng tiền hiện rõ và cả 560 đều khớp. 240 ảnh còn lại bị che hoặc cắt mất giá trị này. Khi tính cả ô thuộc các dòng bị bỏ sót, tỷ lệ đúng là 93,87% với phiếu bán lẻ và 95,15% với hóa đơn. Khi đối chiếu ảnh thật, hãy kiểm tra số dòng hàng và dấu tiếng Việt trước khi duyệt.

[Kết quả và mẫu số R10](docs/reviews/v10-final-r10-report.md) · [Hồ sơ nghiệm thu hiện tại](docs/reviews/v1-acceptance/index.json) · [Mốc R6](docs/reviews/v10-final-r6-report.md) · [Mốc R5](docs/reviews/v1-final-r5-report.md)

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
