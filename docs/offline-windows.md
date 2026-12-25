# VietDoc trên laptop Windows

## Cách mở khi không có mạng

1. Mở thư mục **Qwen-CPU-v10.5.4** trên ổ dữ liệu. Chạy `Mo-VietDoc.cmd` và giữ cửa sổ mở. Tệp này nằm cạnh `bundle.json` trong bộ đã chuẩn bị. Dữ liệu đăng nhập và chứng từ của mỗi bản nằm riêng trong thư mục `runtime` của bản đó.
2. Chờ dòng `VietDoc CPU ready`, sau đó mở [127.0.0.1:8913](http://127.0.0.1:8913/). Nên khởi động trước buổi trình bày vài phút. Lần đầu nạp OCR trên Windows có thể mất hơn ba phút.
3. Chọn [Đăng ký](usage.md#đăng-ký-tài-khoản), tạo tài khoản rồi đăng nhập. Tài khoản đã tạo được lưu trên máy này.
4. Chọn **Hóa đơn bán lẻ**, tải [ảnh mẫu thật](../samples/receipt-real-00000002.jpg) và đợi xử lý. Mở từng ô để đối chiếu với ảnh. Kiểm tra dấu tiếng Việt, các khoản tiền và từng dòng hàng. Tích ô xác nhận chung, chọn **Duyệt bản này** rồi **Xuất JSON**. Nếu cần, bấm **Tải lại JSON**.
5. Sau khi lưu xong, ở cửa sổ **VietDoc | Điều khiển**, chọn **Dừng VietDoc** và xác nhận. Đóng tab trình duyệt vẫn giữ dịch vụ chạy. Nếu không thấy cửa sổ điều khiển hoặc dùng chế độ `--no-browser`, nhấn **Ctrl+C** ở cửa sổ đã chạy lệnh. Dữ liệu H2, bản gốc, kết quả và nhật ký nằm trong `runtime`. Giữ riêng thư mục này, không gửi kèm khi chia sẻ bộ cài.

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
$out = "D:\VietDoc\Qwen-CPU-v10.5.4"
$env:PYTHONPATH = (Resolve-Path src).Path
$env:TEMP = $env:TMP = $env:TMPDIR = $out
python -B -m scripts.offline_qwen_convert $kit "$out\llama\llama-quantize.exe" "$out\vietdoc.gguf"
python -B -m scripts.prepare_qwen_release $kit $out --cpu
& "$out\Mo-VietDoc.cmd"
```

Bước chuyển đổi kiểm tra đúng bản Qwen3-1.7B, cấu hình và checkpoint theo [hồ sơ V1](reviews/v1-acceptance/index-r5.json), ghép 112 phép chiếu LoRA rồi lượng tử hóa Q8_0. Bộ chạy kiểm tra các tệp đã ghi trong manifest. Mã băm cục bộ giúp phát hiện thay đổi sau khi đóng gói, không chứng thực nguồn của một bộ cài lạ.

Mã nguồn hiện tạo bản thử nghiệm **v10.5.4**. Trình khởi động kiểm tra cả ba cổng trước và sau khi kiểm tệp. Nếu cổng bận, lệnh dừng và báo số cổng. Kiểm tra cửa sổ đang chạy trước khi mở phiên mới. Bộ R9 dùng riêng bản v10.5.3.

## Bản CPU v10.5.3 và đợt kiểm tra R9

Mỗi bản có thư mục dữ liệu riêng. v10.5.3 xử lý thêm [tiêu đề liền nhau](../src/vietdoc/ml/SPEC.md). Hai ảnh thật đã chạy thành công trên máy có tải cao, mất hơn hai phút mỗi ảnh. Trước khi trình bày, cắm sạc, đóng ứng dụng tiêu tốn nhiều bộ nhớ, chạy trước một ảnh và kiểm tra vùng nguồn.

R9 đã chấm xong ngày 15/12/2026. Có thể mở trực tiếp bản v10.5.4 theo hướng dẫn đầu trang. Với các lượt chạy dài, cắm sạc và kiểm tra thời gian chờ trước khi máy tự ngủ. Hai trong sáu lượt quá hạn của R9 trùng với lúc Windows vào chế độ ngủ do máy không có thao tác.

Các lệnh bên dưới chỉ dùng trên laptop khi đang chấm bộ R9 bằng v10.5.3.

1. Mở `Trang-thai-R9-v1053.cmd`. Số ảnh dựng lại cho biết tiến độ kiểm tra dữ liệu. Số kết quả đã lưu chỉ tăng khi OCR và Qwen bắt đầu xử lý. Khi chấm xong, cửa sổ hiển thị điểm từng loại chứng từ và mốc GPU R6.
2. Trước buổi trình bày, mở `Mo-demo-v10.5.3.cmd` và đợi dòng `VietDoc CPU ready`. Trong giai đoạn xác minh, lệnh có thể phải chờ hết một lượt kiểm tra toàn bộ gói. Khi mô hình đang chạy, lệnh chờ lưu xong ảnh hiện tại rồi tạm dừng. Không mở thêm `Mo-VietDoc.cmd` trong lúc chờ.
3. Đóng demo bằng **Ctrl+C**. Mở `Tiep-tuc-R9-v1053.cmd` để chấm tiếp. Lệnh kiểm tra phiên đang chạy, dùng lại gói ảnh đã tạo và tiếp tục từ ảnh chưa có kết quả sau khi xác minh.

Nếu báo thiếu bộ nhớ, đóng các phiên demo không dùng và kiểm tra lại trạng thái. Nếu lượt chạy đã dừng, dùng lệnh tiếp tục. Giữ nguyên dữ liệu, nhật ký và các tệp mã băm. Nếu gói nhận dở chưa đủ bằng chứng xác minh, kiểm tra nhật ký trước khi thử tiếp.

## Bản CPU v10.5.2

Khi tiêu đề xuống dòng, VietDoc có thể giữ thêm một dòng hoàn chỉnh để Qwen phân biệt các cột. Hãy kiểm tra dòng đầu tiên và các ô nằm ngay dưới nhãn cột. [Xem kết quả kiểm tra](reviews/cpu-v10-5-quantity.md).

Một chữ số đứng riêng có thể bị xoay ngang khi cắt ảnh. Bản này kiểm tra hướng chữ của trang và các ô cùng dòng trước khi đưa vùng ảnh về đúng chiều cho VietOCR. Xem [quy tắc của hồ sơ 15](../src/vietdoc/pipeline/ocr/SPEC.md). Nếu không đọc được số lượng, hãy kiểm tra ảnh gốc trước khi duyệt. Qwen, giao diện và giới hạn 180 giây vẫn giữ nguyên.

Đóng phiên đang chiếm cổng 8913–8915 bằng **Ctrl+C** trong cửa sổ của phiên đó trước khi mở bản mới. Mỗi bộ chạy có thư mục `runtime` riêng. Tài khoản và chứng từ cũ vẫn nằm ở bản cũ.

Lượt R8 của v10.5.2 đã dừng ở 305 ảnh. Giữ riêng kết quả cũ để đối chiếu.

## Bản CPU v10.4

Bản này giữ nguyên giao diện, mô hình Qwen Q8_0 và thời hạn xử lý 180 giây. Với bảng dài bị cắt, VietDoc có thể gửi một số dòng cho Qwen xác nhận vai trò cột và đối chiếu các dòng còn lại trực tiếp với ảnh qua OCR. Xem [điều kiện nhận dạng bảng](../src/vietdoc/ml/SPEC.md).

Khi có cảnh báo về vai trò cột, hãy kiểm tra vị trí đơn giá, số lượng và thành tiền ở cả đầu và cuối bảng. Nếu số lượng để trống vì số liệu mâu thuẫn, đối chiếu trực tiếp với chứng từ. Bảng có ô gộp hoặc không đủ bằng chứng vẫn có thể phải xử lý toàn bộ và hết giờ. Dữ liệu của bộ v10.3 vẫn nằm trong thư mục cũ.

## Bản CPU v10.3

Chỉ chạy một phiên trên cổng 8913–8915. Nếu đang chạy bản cũ, nhấn **Ctrl+C** tại cửa sổ của bản đó trước khi mở bản mới. Mỗi thư mục có dữ liệu riêng. Tạm dừng việc chấm hàng loạt trên cùng laptop trước khi trình bày.

- **Khởi động.** Chương trình chờ tối đa 480 giây để OCR sẵn sàng. Mỗi chứng từ vẫn có 180 giây xử lý. Không cộng thời gian nạp thư viện vào thời gian nhận dạng.
- **Nhận dạng.** VietDoc chọn bộ đọc theo [độ sáng nền trang](../src/vietdoc/pipeline/ocr/SPEC.md). Trang có nền trắng chiếm đa số dùng bộ đọc của bản GPU trên CPU. Ảnh có nền tối hơn dùng thêm Transformer để đối chiếu số. Cả hai dùng cùng mô hình Qwen Q8_0.
- **Bảng dài.** Khi có ít nhất sáu dòng đủ năm ô, mỗi ô có nguồn OCR riêng, VietDoc loại các khối chữ đã xác minh khỏi phần gửi Qwen. Bước đối chiếu cuối vẫn dùng trang gốc và đánh dấu các ô khôi phục từ OCR. Cần kiểm tra dòng đầu sát tiêu đề, kể cả khi tổng tiền khớp.

Khi trình bày, mở từng ảnh trong thư mục `samples` của bộ chạy và chờ kết quả trước khi tải ảnh tiếp theo. Ảnh quán ăn có hai dòng, ảnh nhà sách có bốn dòng. Đối chiếu các trường và dòng hàng trước khi duyệt. [Số đo trên hai ảnh và 16 mẫu phát triển](reviews/cpu-v10-3-dev.md) bao gồm một lần xử lý sát giới hạn 180 giây.

## Bản CPU v10.1 ngày 14/12/2026

Bản đối chứng dùng `local-qwen3-lora-cpu.v10.1` với hồ sơ 12 cho mọi ảnh.

VietDoc tắt bộ nhớ đệm phiên của llama.cpp. Với bảng có ít nhất mười dòng được OCR xác minh đủ năm ô, VietDoc chỉ gửi cho Qwen phần còn lại của trang. Bước kiểm tra sau đó vẫn dùng toàn bộ OCR ban đầu. Dòng thiếu ô, có nhiều vùng nguồn hoặc thiếu tiêu đề rõ ràng cần được đối chiếu. Không tự bổ sung giá trị khi thiếu bằng chứng.

Khi kiểm bằng bốn chứng từ phát triển có 30 dòng, mỗi chứng từ khôi phục được 29 dòng. Dòng đầu có khung chữ chạm tiêu đề nên cần người dùng kiểm tra. Một tổng tiền khớp vẫn có thể đi kèm bảng thiếu dòng. Giới hạn của ứng dụng là 180 giây cho cả tác vụ. Trước buổi trình bày, hãy chạy thử ảnh đã lưu trên máy và tránh chạy đồng thời tác vụ đánh giá hàng loạt.

## Phạm vi đã kiểm trên bản CPU v10 ngày 13/12/2026

Máy Windows dùng Ryzen 7 8840HS, RAM 16 GB. Bộ chạy độc lập dùng `local-qwen3-lora-cpu.v10` với bộ chuẩn hóa `schema-invoice-header-evidence.v10`. Trình duyệt chỉ cho phép địa chỉ ứng dụng, không ghi nhận yêu cầu đến miền bên ngoài. Kiểm tra kết nối của ba tiến trình trong lúc suy luận chỉ thấy loopback. Máy vẫn bật mạng trong lần đo này.

| Ảnh chụp thật | Dòng hàng | Tổng | Thời gian xử lý | Cần kiểm lại |
|---|---:|---:|---:|---|
| Quán ăn | 2 | 32.000 đồng | 59,5 giây | Dấu tên quán, đơn vị không có trên ảnh |
| Nhà sách | 4 | 92.000 đồng | 42,6 giây | Tên hai mặt hàng cuối |

Hai kết quả trên đi từ đăng ký, đăng nhập, tải ảnh đến nhận bản trích xuất gốc. Không chỉnh tay. Đây là thời gian xử lý của dịch vụ sau khi khởi động. Hai ảnh chưa đủ để ước lượng độ chính xác hoặc độ trễ chung.

Ảnh quán có 13 trường hoặc ô liên kết được với vùng nguồn. Qwen đề xuất đơn vị `kg` cho hai dòng nhưng ảnh không có đơn vị nên cả hai ô được để trống. Ảnh nhà sách có 21 trường hoặc ô liên kết được. Qwen bỏ sót bảng và trả về tổng bằng 0. Bước đối chiếu khôi phục bốn dòng cùng tổng tiền từ ảnh. Người dùng vẫn cần kiểm từng cảnh báo.

Mẫu kiểm thử hóa đơn tổng hợp D22 `invoice-f01-b0000-clean` đi qua cùng luồng trong 44,7 giây. V9 làm mất dòng hàng khi khung chữ chạm cạnh dưới tiêu đề. V10 giữ đủ năm ô trên cùng dòng và 12 trường hoặc ô có vùng nguồn. Số lượng 0,5, đơn giá 11.000 đồng và thành tiền 5.500 đồng khớp với nhãn gốc. Số hóa đơn còn thừa một chữ số và tiền thuế để trống vì OCR đọc số 0 thành chữ O.

Bản Windows dùng H2. [R9](reviews/cpu-v10-5-quantity.md#kết-quả-r9-ngày-15122026) đã chấm CPU Q8_0 v10.5.3. Bản v10.5.4 đã chạy hai ảnh thật và bốn bảng DEV. [R10](reviews/v10-final-r10-report.md) kiểm tra riêng bản GPU với PostgreSQL, trình duyệt, sao lưu và khôi phục.
