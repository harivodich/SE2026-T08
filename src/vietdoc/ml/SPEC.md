# SPEC — src/vietdoc/ml

## Purpose và owner

Training/inference artifacts contract Owner: AI-2.

## Bảng dài trên CPU v10.4

`qwen_dense_table.py` chỉ áp dụng cho đường CPU có ghi phiên bản rút gọn trong nguồn gốc dự đoán. Cả ứng dụng và bộ chấm dùng OCR đầy đủ khi đối chiếu. Không sửa JSON thô của mô hình, tạo giá trị từ phép nhân hoặc chia, hay ghi tọa độ khi thiếu vùng nguồn.

- Bảng phải có từ 10 đến 30 dòng, mỗi ô gắn được với đúng một khối OCR. Nếu còn bốn tiêu đề hợp lệ, cột bị cắt giữ giá trị trống.
- Khi mất tiêu đề, cần năm cột thẳng hàng, hai cột tiền có ký hiệu tiền tệ và ít nhất hai dòng riêng biệt được Qwen xác nhận đủ năm ô. Nếu thiếu xác nhận, chỉ thử thêm một nhóm dòng khi còn đủ thời gian. Không cộng thêm thời hạn. Giữ cảnh báo bắt buộc đối chiếu vai trò cột.
- Khi số lượng không khớp hai khoản tiền đã quan sát, giữ nguyên chứng cứ và yêu cầu người dùng kiểm tra. Không tự sửa số lượng. Khi không đủ bằng chứng về bố cục, không khôi phục toàn bảng từ các dòng mẫu.
- Nếu khung dòng đầu chạm tiêu đề, bước đối chiếu kiểm riêng dải chữ đầu tiên. Đường xử lý bổ sung yêu cầu năm ô riêng biệt cùng dòng, mỗi ô chồng lấn không quá 15% chiều cao nhỏ hơn giữa ô và tiêu đề tương ứng, và đúng một dòng Qwen khớp đủ năm giá trị. Không dùng đường này để tạo dòng khi mô hình bỏ sót. Giữ nguyên tọa độ gốc.

## Tiêu đề xuống dòng trên CPU v10.5.2

- Với tiêu đề ghép từ nhiều mảnh, ô tương ứng phải giao theo chiều ngang với từng mảnh. Đo chồng lấn theo mảnh có mép dưới thấp nhất. Chỉ loại khỏi dải xét dòng đầu các trường có nhãn và giá trị nằm ngoài rìa phải của bảng khi đã có trường cùng phía ngang hàng tiêu đề. Vẫn áp dụng giới hạn 15% và xác nhận duy nhất của Qwen.
- Khi có ít nhất bảy dòng đủ bằng chứng để rút gọn, kiểm tra phần trước dòng đủ đầu tiên. Nếu thiếu tên cột nguyên vẹn và có ít nhất ba khối số, giữ lại dòng đủ đầu tiên trong đầu vào Qwen để làm rõ thứ tự cột. Các ô vẫn phải khớp vùng nguồn của chính dòng đó. Không tăng số lượt sinh hoặc thời hạn xử lý.

## Tiêu đề liền nhau trên CPU v10.5.3 thử nghiệm

- Chỉ xem xét bảng từ 10 đến 30 dòng, mỗi dòng có năm khối OCR riêng biệt và thẳng cột. Khi hai nhãn nằm cùng một khối, chúng phải tách được theo đúng một cách trong từ điển tiêu đề. Hai khung tiêu đề kề nhau được phép chạm mép tối đa 15% chiều rộng khung nhỏ hơn. Không cắt lại tọa độ nguồn.
- Cả năm nhãn phải có vai trò khác nhau, khớp vị trí cột và khớp cách xác định cột từ các dòng hàng. Nếu nhãn thiếu, trùng hoặc mâu thuẫn, giữ đầu vào đầy đủ. Không tính giá trị thay cho ô trống.
- Giữ dòng đầu trong cả hai lần chọn ngữ cảnh. Chỉ khôi phục phần bảng rút gọn khi có ít nhất hai dòng riêng biệt được Qwen xác nhận. Dòng đầu phải có đúng một dự đoán khớp cả năm ô. Nếu chỉ dòng đầu thiếu xác nhận, giữ các dòng đủ bằng chứng, bỏ dòng đầu và cảnh báo `TABLE_PROJECTION_UNCONFIRMED`. Không thay đổi dự đoán thô.

## Thử lại trên CPU v10.5.4

Hai lượt dùng chung hạn xử lý và cùng bộ kiểm tra JSON gốc. Nếu lượt đầu đã xác nhận vai trò cột, lượt bổ sung dành lại hai giây để trả kết quả. Khi lượt bổ sung hết giờ hoặc trả dữ liệu sai định dạng, giữ đầu ra gốc của lượt đầu kèm cảnh báo thiếu xác nhận dòng đầu và ghi nguyên nhân vào `retry_error`. Khi hết hạn chung, trả lỗi quá hạn. Không ghép các phần của hai dự đoán.

## Đặt gì ở đây?

training_dataset.py/train_extractor.py/model_loading.py/release_manifest.py/configs; model tokenizer/processor/collator ở đây

## Ranh giới và dữ liệu

Không business DB/API logic, auto-deploy hoặc weights trong Git Scope chung: receipt/invoice tiếng Việt, chữ in một trang; prediction/revision bất biến, human approve trước export. File đích chưa có logic là task cần implement, không tự thêm fake implementation.

## Workflow và kết quả cần kiểm

1. Nhận một task nhỏ có input/version/output/acceptance từ Lead; xem [doc vai trò](../../../docs/team/ai-2-extraction.md) khi cần task chi tiết.
2. Sửa đúng vùng này, báo affected consumer nếu contract/config/version đổi; không tự nhận phần module khác.
3. M1–M6: actual train-step/gradients/pilot/checkpoint/dev/reload/manifest
4. Ghi commands/checks/output thật và limitations, peer review trước Lead duyệt; [Git Flow](../../../docs/git-flow.md), không direct push main/develop.

## Folder liên quan

[Folder cha](../SPEC.md). [Scope](../../../specs/scope.md).
- [configs](configs/SPEC.md)

SPEC.md là hướng dẫn local, không chứng minh app/model/CI đang chạy. .git/verification tooling/caches và immutable design snapshot không phải folders để team viết application code.
