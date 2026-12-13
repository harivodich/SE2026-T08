# VietDoc trên laptop Windows

## Cách mở khi không có mạng

1. Mở thư mục **Qwen-CPU** trên ổ dữ liệu. Chạy `Mo-VietDoc.cmd` và giữ cửa sổ mở. Tệp này nằm cạnh `bundle.json` trong bộ đã chuẩn bị. Không chạy trực tiếp bản mẫu trong thư mục `scripts` của repo.
2. Chờ dòng `VietDoc CPU ready`, sau đó mở [127.0.0.1:8913](http://127.0.0.1:8913/). Khởi động nguội trên máy thử mất khoảng 80 giây.
3. Chọn [Đăng ký](usage.md#đăng-ký-tài-khoản), tạo tài khoản rồi đăng nhập. Tài khoản đã tạo được lưu trên máy này.
4. Chọn **Hóa đơn bán lẻ**, tải [ảnh mẫu thật](../samples/receipt-real-00000002.jpg) và đợi xử lý. Mở từng ô để đối chiếu với ảnh. Kiểm tra dấu tiếng Việt, các khoản tiền và cảnh báo trước khi duyệt.
5. Để dừng, nhấn **Ctrl+C** ở cửa sổ đã chạy lệnh. Dữ liệu H2, bản gốc, kết quả và nhật ký nằm trong `runtime`. Giữ riêng thư mục này, không gửi kèm khi chia sẻ bộ cài.

Java phục vụ trình duyệt ở cổng 8913 và gọi Python ở 8914. Python dùng Paddle, Tesseract và VietOCR trên CPU rồi gửi mã token đến llama.cpp ở 8915. Cả ba chỉ lắng nghe trên `127.0.0.1`. Dòng “xử lý trực tuyến” trên giao diện cho biết Java gọi một dịch vụ HTTP. Trong bộ này, dịch vụ đó chạy cùng máy. Không cần mở SSH, Docker, Vercel hay Maven.

## Khi gặp lỗi

| Hiện tượng | Cách kiểm |
|---|---|
| Mở nhầm bản mẫu | Kiểm tra cổng 8913. Nếu thấy “Demo · kết quả giả lập”, đó là phiên chạy dữ liệu mẫu. |
| Cổng đang được dùng | Mở lại địa chỉ trên nếu bộ chạy đã sẵn sàng. Nếu chưa, xem `runtime/java.log`, `ocr.log` và `qwen.log`. Không tắt tiến trình lạ. |
| Báo sai mã băm | Khôi phục tệp từ bộ đã xác minh. Không sửa `bundle.json` để bỏ qua lỗi. |
| Không đủ dung lượng | Giữ cả bộ trên ổ dữ liệu. Launcher đặt TEMP, TMP, TMPDIR và java.io.tmpdir trong `runtime/temp`. H2 và dữ liệu tải lên tăng theo số chứng từ. |
| PDF báo `PROFILE_EXCEEDED` | Chỉ dùng một trang không mã hóa. Khi dựng ở 200 dpi, trang phải nằm trong 20 triệu điểm ảnh. Nếu có bản PNG gốc nằm trong giới hạn, có thể tải PNG. |
| Kết quả thiếu ô | Chỉ các giá trị có bằng chứng được giữ. Hai tệp `*-demo.*` trong repo phục vụ thử giao diện. Nhãn kỹ thuật trong chúng có thể không khớp với bộ nhận dạng tiếng Việt. |

## Tự dựng bộ chạy từ mã nguồn

Đây là bước chuẩn bị khi có sẵn các gói phụ thuộc. Không cần làm lại mỗi lần demo. Dùng hai [gói V1 đã xác minh](usage.md#3-chạy-ocrmodel-thật), khôi phục như [hướng dẫn backend](../backend/README.md) và giữ nguyên `base`, `run`, `models`, `config.yaml`. Không chép dữ liệu người dùng hay mã truy cập vào bộ mới.

Trong một thư mục riêng trên ổ dữ liệu, chuẩn bị các thành phần dưới đây. Thư mục đích phải mới, không trùng repo hoặc bộ đang chạy.

| Đường dẫn tương đối | Thành phần dùng trên máy thử |
|---|---|
| `python/python.exe` | CPython 3.13 x64 kèm thư viện chuẩn, DLL, các phụ thuộc `serve` và `ai1-ocr` trong [pyproject.toml](../pyproject.toml) |
| `torchlibs/`, `extras/`, `libs/` | PyTorch CPU 2.14.1, torchvision CPU 0.29.1, einops 0.8.2, PyYAML, wheel VietOCR theo manifest, tokenizers 0.23.3, Jinja2 3.1.6 và các phụ thuộc. Các thư viện cũng có thể đặt trong site-packages của Python đi kèm. |
| `jre/bin/java.exe`, `vietdoc.jar` | Java 17 và JAR build từ đúng bản backend, gồm cả tài nguyên giao diện |
| `llama/llama-server.exe` | llama.cpp Windows x64 build 10795 cùng DLL CPU. Dùng `llama-quantize.exe` cùng bản để chuyển đổi. |
| `transformer.pth`, `vgg-transformer.yml` | Hai tệp bổ sung từ bộ OCR số đã kiểm, đúng mã băm của `model_specs(CPU_NUMERIC_RECOGNITION)` |

Từ gốc repo, dùng Python có gói VietDoc và các phụ thuộc trên, thêm `gguf==0.19.0`, NumPy và safetensors cho bước chuyển đổi. Đặt các đường dẫn theo máy. Không chạy lại chuyển đổi nếu đã có cặp `vietdoc.gguf` và `vietdoc.json` đúng nguồn. Bước này cần thêm dung lượng tạm cho mô hình FP16 và bản lượng tử hóa.

```powershell
$kit = "D:\VietDoc\runtime-kit"
$out = "D:\VietDoc\Qwen-CPU"
$env:PYTHONPATH = (Resolve-Path src).Path
$env:TEMP = $env:TMP = $env:TMPDIR = $out
python -B -m scripts.offline_qwen_convert $kit "$out\llama\llama-quantize.exe" "$out\vietdoc.gguf"
python -B -m scripts.prepare_qwen_release $kit $out --cpu
& "$out\Mo-VietDoc.cmd"
```

Bước chuyển đổi kiểm tra đúng bản Qwen3-1.7B, cấu hình và checkpoint theo [hồ sơ V1](reviews/v1-acceptance/index-r5.json), ghép 112 phép chiếu LoRA rồi lượng tử hóa Q8_0. Bộ chạy kiểm tra các tệp đã ghi trong manifest. Mã băm cục bộ giúp phát hiện thay đổi sau khi đóng gói, không chứng thực nguồn của một bộ cài lạ.

## Phạm vi đã kiểm ngày 13/12/2026

Máy Windows dùng Ryzen 7 8840HS, RAM 16 GB. Bộ chạy độc lập dùng `local-qwen3-lora-cpu.v10` với bộ chuẩn hóa `schema-invoice-header-evidence.v10`. Trình duyệt chỉ cho phép địa chỉ ứng dụng, không ghi nhận yêu cầu đến miền bên ngoài. Kiểm tra kết nối của ba tiến trình trong lúc suy luận chỉ thấy loopback. Máy vẫn bật mạng trong lần đo này.

| Ảnh chụp thật | Dòng hàng | Tổng | Thời gian xử lý | Cần kiểm lại |
|---|---:|---:|---:|---|
| Quán ăn | 2 | 32.000 đồng | 59,5 giây | Dấu tên quán, đơn vị không có trên ảnh |
| Nhà sách | 4 | 92.000 đồng | 42,6 giây | Tên hai mặt hàng cuối |

Hai kết quả trên đi từ đăng ký, đăng nhập, tải ảnh đến nhận bản trích xuất gốc. Không chỉnh tay. Đây là thời gian xử lý của dịch vụ sau khi khởi động. Hai ảnh chưa đủ để ước lượng độ chính xác hoặc độ trễ chung.

Ảnh quán có 13 trường hoặc ô liên kết được với vùng nguồn. Qwen đề xuất đơn vị `kg` cho hai dòng nhưng ảnh không có đơn vị nên cả hai ô được để trống. Ảnh nhà sách có 21 trường hoặc ô liên kết được. Qwen bỏ sót bảng và trả về tổng bằng 0. Bước đối chiếu khôi phục bốn dòng cùng tổng tiền từ ảnh. Người dùng vẫn cần kiểm từng cảnh báo.

Mẫu kiểm thử hóa đơn tổng hợp D22 `invoice-f01-b0000-clean` đi qua cùng luồng trong 44,7 giây. V9 làm mất dòng hàng khi khung chữ chạm cạnh dưới tiêu đề. V10 giữ đủ năm ô trên cùng dòng và 12 trường hoặc ô có vùng nguồn. Số lượng 0,5, đơn giá 11.000 đồng và thành tiền 5.500 đồng khớp với nhãn gốc. Số hóa đơn còn thừa một chữ số và tiền thuế để trống vì OCR đọc số 0 thành chữ O.

Bản Windows dùng H2. [Đợt R6](reviews/v10-final-r6-report.md) đã kiểm PostgreSQL, trình duyệt, sao lưu và khôi phục trên cấu hình GPU. Bản CPU Q8_0 chưa được chấm trên một bộ độc lập tương đương.
