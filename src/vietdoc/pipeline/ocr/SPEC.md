# SPEC — src/vietdoc/pipeline/ocr

## Purpose và owner

OCR adapter Owner: AI-1; AI-2 consumer.

Hồ sơ 12 (`canonical-neural-numeric-cpu.v1`) chọn CPU một cách tường minh cho cả hai bộ nhận dạng VietOCR, dùng cùng quy tắc kiểm chứng số và trả artifact v2. Không tự chuyển đổi thiết bị khi khởi động lỗi.

Hồ sơ 13 (`canonical-neural-trim250-header-fragments-cpu.v1`) dùng cùng trọng số và quy tắc giữ mảnh tiêu đề với hồ sơ 7 trên GPU. VietOCR chạy trên CPU.

Hồ sơ 14 (`canonical-neural-auto-cpu.v1`) chọn một cách đọc cho cả trang trước khi nhận dạng. Trên ảnh đã tiền xử lý, lấy mẫu cách 8 điểm ảnh theo mỗi chiều. Khi hơn một nửa số điểm có cả ba kênh từ 250 trở lên, dùng cách đọc của hồ sơ 13. Các trang còn lại dùng hồ sơ 12 để kiểm chứng chữ số. Ngưỡng 250 tương ứng với bước cắt lề sáng của VietOCR. Đây là quy tắc thử nghiệm về nền trang, không phải độ tin cậy của kết quả.

Hồ sơ 14 kiểm đủ trọng số của cả hai bộ đọc trước khi khởi động. Trường `ocr_version` ghi cả hồ sơ tự chọn và `route` thực tế. Không chọn theo tên tệp, nội dung văn bản hoặc nhãn. Không thử lại bằng bộ đọc khác nếu có lỗi hoặc hết thời gian.

Hồ sơ 15 (`canonical-neural-auto-upright-cpu.v1`) giữ cách chọn bộ đọc của hồ sơ 14. Riêng trên nhánh nền sáng, khi PaddleX trả về ảnh cắt nằm ngang cho một ô cao hơn rộng, bộ đọc có thể xoay ảnh cắt 90° theo chiều kim đồng hồ để khôi phục hướng chữ. Tỉ lệ rộng/cao của ảnh cắt phải nằm trong khoảng 1,5 đến 2,25. Trang phải có hướng chữ ngang nhất quán và ô phải thẳng hàng với ít nhất hai vùng chữ ngang tách biệt, có chiều cao tương đương.

Chỉ thay đổi điểm ảnh đưa vào bộ nhận dạng. Giữ tọa độ gốc để đối chiếu, giữ nguyên quy tắc kiểm chứng giá trị và để trống độ tin cậy của trường khi chưa hiệu chuẩn. Không suy ra số lượng từ phép chia thành tiền cho đơn giá.

Trên nhánh nền sáng của hồ sơ 15, bản CPU v10.5.4 dùng lại chữ VietOCR khi kích thước và từng byte RGB sau tiền xử lý trùng khớp trong cùng trang. Bộ nhớ tạm giữ tối đa 128 vùng, mỗi vùng tối đa 8.192 điểm ảnh. Mỗi ô vẫn giữ kết quả Tesseract và tọa độ riêng.

## Đặt gì ở đây?

Port và pretrained Vietnamese engine adapter trả blocks/text/order/quads/scores/page dimensions/version.

## Ranh giới và dữ liệu

Không train extractor hoặc business DB; engine failures không fake text. Scope chung: receipt/invoice tiếng Việt, chữ in một trang; prediction/revision bất biến, human approve trước export. File đích chưa có logic là task cần implement, không tự thêm fake implementation.

## Profile nhận dạng có phiên bản

Profile 10 `canonical-neural-numeric-corroborated.v6` dùng lại các model/pin của
profile 9, không sửa profile 1–9. Hướng chữ cần tối thiểu ba quad dài, đồng thuận
75% trong 3 độ và góc trang tối đa 15 độ. Một quad gần vuông có trục lệch quá 15
độ dùng envelope nguyên pixel thay vì xoay glyph theo cạnh của riêng quad đó.
Không sửa ký tự theo vị trí cột, tên file hay phép tính.

Với hai quan sát số hợp lệ nhưng khác giá trị, chỉ thực hiện một crop đối chứng
nguyên pixel. Hai recognizer phải corroborate cùng một giá trị đã có ở crop ban
đầu; trả lại nguyên một quan sát ban đầu, không ghép chữ hay tạo giá trị thứ ba.
ASCII `d` cuối chuỗi chỉ được so sánh như quan sát glyph tiền tệ, không viết lại
OCR hoặc nới normalizer business. Không đủ corroboration thì vùng đó unreadable,
không lấy Tesseract để lấp abstention. Ngày–giờ/header và các số không bất đồng
giữ cách chọn cũ; confidence vẫn null, review bắt buộc.

Envelope bị từ chối nếu ra ngoài ảnh, vượt pixel budget hoặc chứa tâm một region
khác. Chỉ crop pixel thật, không upscale sinh tạo. Khi dùng envelope, quad nguồn
trả về chính footprint crop đã dùng, ánh xạ qua PreparedPage về canonical frame;
không gán pixel ngoài quad mới về quad detector hẹp cũ. Detector/input ảnh gốc
không bị sửa. Hai ảnh debug không phải benchmark chất lượng độc lập.

Profile cũ giữ `processed.v1`; không sửa byte hoặc đổi nhãn các release đã có.
Release mới có thể khai báo `profile_version=3`, `ocr_artifact_version=2` và
`recognition_profile="canonical-x2-pad10.v1"` trong `pipeline.json`, cùng các
trường extractor/normalizer/model_root được kiểm tra chính xác như profile cũ.
Consumer phải chọn v2 rõ ràng; profile hoặc phiên bản lạ bị từ chối.

Profile mới giữ detector, thứ tự và polygon trên ảnh processed. Chỉ phần nhận
dạng dùng inverse transform đã kiểm chứng để lấy crop từ ảnh canonical, phóng
2 lần bằng Lanczos và thêm viền trắng 10 pixel. Quads trả về vẫn là geometry
detector ánh xạ về canonical; không đưa viền hoặc tọa độ crop phóng to vào viewer.
Thiếu mapping phải lỗi rõ ràng. Trước native crop, envelope hình chữ nhật song
song trục (có biên lượng tử hóa 2 pixel) phải có diện tích sau phóng 2 lần không
quá 8.000.000 pixel; đây là giới hạn bảo thủ, có thể từ chối crop xoay lớn.
Crop thực sau phóng/viền cũng tối đa 8.000.000 pixel. Deadline được kiểm tra
trước/sau các bước native và trước nhận dạng.

Handoff/CLI dùng `--artifact-version 2 --recognition-profile canonical-x2-pad10.v1`.
OCR version ghi thêm profile nhận dạng; engine/profile/manifest SHA mới phải được
giữ riêng. Cùng weights không có nghĩa hai manifest hoặc profile SHA giống nhau.
Đây là lựa chọn runtime có kiểm thử, không tự chứng minh model đạt ngưỡng V1.

Profile 4 chỉ dành cho OCR artifact 2, chọn rõ
`canonical-x2-pad10-numeric-bilingual.v1`. Giữ bước nhận dạng tiếng Việt cho
mọi crop; chỉ nhận dạng thêm bằng `vie+eng` khi kết quả đầu là chuỗi số với
dấu phân cách/ký hiệu tiền hợp lệ hoặc 1–4 chữ ASCII. Chỉ chọn kết quả thứ hai
khi nó vẫn thuộc cùng lớp ký tự; không sửa chữ, tính lại tiền hoặc chọn theo gold.
Văn bản tiếng Việt vẫn dùng kết quả đầu. Điểm OCR thuộc recognizer được chọn,
không phải confidence nghiệp vụ. Hai recognizer cùng chịu deadline và lifecycle.

Release mới phải chứa thêm `ocr/tessdata-vie-eng_infer/vie.traineddata` và
`eng.traineddata`; cả hai kiểm hash cố định. English weights từ
`tesseract-ocr/tessdata_best`, commit `e12c65a915945e4c28e237a9b52bc4a8f39a0cec`,
SHA-256 `8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba`,
giấy phép Apache-2.0. Dùng model root mới khi provision bằng `--download`,
`--artifact-version 2` và profile này; không sửa release lịch sử. Profile 1–3
và lựa chọn mặc định giữ nguyên. Chỉ nhận candidate sau phép đo native/model thật.

## Candidate profile 5: neural recognition có nguồn cố định

`profile_version=5`, artifact 2, `canonical-neural-trim250-header.v1` là lựa chọn
tường minh; profile 1–4 và mặc định không đổi. Detector vẫn CPU 4 threads nhưng
giới hạn cạnh là 1920. Nhận dạng neural chạy trên CUDA device 0, cùng slot OCR;
không fallback âm thầm sang CPU hoặc recognizer khác khi model lỗi.

Nguồn inference-only VietOCR được pin ở `vietocr-source.json`, commit
`ebd1a86d1d26ca65306e97b72779563e76e00dd8`. Build offline bằng
`python -m vietdoc.pipeline.ocr.neural_runtime --source <audited-source> --output <wheel>`.
Wheel giữ byte source và Apache-2.0 LICENSE, ghi rõ classifier MIT của setup gốc
không khớp LICENSE; không chạy setup gốc và không đưa downloader/Predictor vào
runtime. Cài wheel đã kiểm hash và các dependency trong extra `ai1-neural` khi
provision, không cài hoặc tải gì trong load/inference. Loaded module origins và
các byte source/config được kiểm lại trước khi dùng. Chỉ hỗ trợ đúng checkpoint
và wheel trong `NEURAL_MODEL`; cả hai phải nằm trong release manifest.

Crop nhận dạng từ canonical RGB, thu viền trắng theo pixel <250 và thêm 2 pixel
trắng, rồi resize theo API đã pin (cao 32, rộng 32–512), greedy tối đa 128 bước.
Không đổi canonical hoặc quad. Tesseract bilingual vẫn quan sát cùng crop; chỉ
giữ header quan sát cũ khi neural làm mất/đổi vai trò header đã biết, hoặc giữ
observation cũ nếu neural rỗng. Không sửa chuỗi theo gold, suy ra tiền hoặc ghép
giá trị chưa quan sát. Mọi score của profile này null vì không có calibration.
Deadline kiểm trước/sau mỗi bước native; không tuyên bố dừng GPU tức thì.

Profile này chưa tự mang ý nghĩa đạt V1: cần paired DEV cũ/mới, runtime parity,
native Java/PG/browser/restart/restore và final độc lập mới của candidate đã freeze.

Profile 6 chọn rõ `canonical-neural-trim250-contract-labels.v2`, giữ nguyên thuật
toán profile 5 nhưng pin checkpoint
`4b862922472f19fca90d9bdd459b9d52edd99a96b0047382771f1f269f159196`.
Checkpoint này bổ sung 400 bước, xen kẽ crop TRAIN cũ với các nhãn scalar đã có
trong contract và nguyên giá trị từ cùng 200 base TRAIN. Không lấy giá trị hay
bố cục DEV/final để train. Profile 5 vẫn pin checkpoint cũ; chỉ sửa checksum
trong một release cũ không cho phép nạp model khác. Native và final của profile
6 phải được nghiệm thu riêng; kết quả DEV không thay thế các bước này.

## Workflow và kết quả cần kiểm

Profile 11 `canonical-neural-senocr-prose.v7` là candidate thử nghiệm, không thay
mặc định hoặc các profile 1–10. Nó giữ hai observer cũ để xác nhận số và geometry
của profile10; chữ thường dùng thêm SenOCR-Vi, giữ header/fragments có vai trò đã
được Transformer cũ nhận diện. Không ghép chữ giữa các observation. Model/config/
tokenizer/license được pin ở `senocr-source.json`; serving chỉ dùng implementation
native Transformers 5.20.2, safetensors, `local_files_only`, không remote Python.
Cần cả extra `ai1-ocr`, `ai1-neural`, `ai1-senocr` và audited VietOCR wheel đã có.

SenOCR nhận nguyên RGB crop có footprint nguồn, không trim/threshold thêm; native
processor resize/normalize theo config đã pin. CUDA0 BF16/eager, prompt `OCR:`,
greedy tối đa128 token, bắt buộc EOS, tối đa512 ký tự. Deadline cooperative trước/
sau và trong generation không là đảm bảo dừng GPU tức thì. Crop đồng màu không
có thông tin không gian hoặc observation chỉ có ký hiệu phải abstain; không lấy
Tesseract để lấp lại abstention. Truncation/oversize trả OUTPUT_INVALID. Confidence
vẫn null, prediction chưa được duyệt; cải thiện CER trên một tập từ không chứng
minh mọi tên riêng hoặc pipeline hóa đơn đã đạt chuẩn. Không train trên ảnh debug,
không đổi frozen V1; mỗi candidate phải được đo/rerun và gắn nguồn riêng.

Profile 9 `canonical-neural-transformer-preserve-marks.v5` giữ nguyên hai model,
decoder, routing và geometry của profile 8, chỉ lấy bounds crop từ ảnh grayscale
trước khi tăng tương phản ở nhánh Transformer. Profile 8 cắt viền sau autocontrast
có thể làm rơi dấu rời mờ bị đẩy lên intensity ≥250; regression bằng pixel đã
tái hiện mất dấu ở nền 245/dấu 244. Profile 9 tăng tương phản bên trong bounds
nguồn rồi pad 2 pixel, không cắt lại theo ảnh đã biến đổi. Đây là bảo toàn phạm vi
crop theo ngưỡng nguồn hiện có, không khẳng định khôi phục dấu đã mất hoặc nhận
đúng mọi dấu rất nhạt. Profile 1–8 giữ nguyên, candidate/manifest mới phải chọn
profile 9 rõ ràng; OCR version ghi thứ tự `gray-trim250-autocontrast1.v2`.
Không train trên ca debug, không điền/sửa chuỗi OCR theo tên quán mong muốn.

Profile 8 `canonical-neural-transformer-contrast.v4` là candidate tường minh,
artifact 2, giữ detector/crop geometry và các profile 1–7. Dùng cùng audited
runtime wheel, chạy seq2seq đã pin để quan sát chuỗi số/ngày–giờ và header thật;
phần chữ còn lại dùng VGG19-BN/Transformer pretrained. Không ghép ký tự giữa hai
đầu ra, không chọn theo gold/giá trị model trích xuất hoặc score khác engine; load
`weights_only=True`, offline, không train hoặc tải trong inference. Config
upstream commit `ebd1a86d1d26ca65306e97b72779563e76e00dd8` có SHA-256
`0df9feee197754c7381871e5dfd07c6f3e292a4853eece6f1af240923e57c907`;
checkpoint official `https://vocr.vn/data/vietocr/vgg_transformer.pth` có hash
quan sát khi provision `380512193a8b6cbf6fad80deacdc9b6939d10d473d199892fc6408d13775ea59`.
Hash này pin bytes đã nhận qua TLS, không tuyên bố là chữ ký xác thực của tác giả.
Config, cả hai checkpoint và wheel phải thuộc manifest release mới; không chấp
nhận config khác hoặc ghép trọng số transformer vào profile seq2seq.

Chỉ pixel crop của nhánh Transformer được chuyển grayscale/autocontrast cutoff 1%, trim/pad
cũ rồi resize cao 32/rộng 32–512; greedy tối đa 128 bước. Không đổi ảnh gốc,
canonical hoặc tọa độ detector; không sửa text theo model trích xuất/gold. Header
và fragments quan sát thật giữ guard cũ, score xuất vẫn null. OCR version ghi
đủ profile/model/config/crop/decoder; không fallback âm thầm khi load lỗi.
Một hóa đơn đã xem nhiều lần chỉ là ca DEV/debug. Profile này chưa thay thế
nghiệm thu V1 hoặc chứng minh chất lượng trên tập ảnh thật độc lập.

Khi `preserve_marks=True`, bounds được tính từ mọi pixel RGB khác trắng trước
grayscale/contrast, thay vì bỏ các pixel có độ chói từ 250 trở lên. Việc này giữ
dấu rời rất nhạt trong vùng cắt; không bảo đảm contrast hay recognizer sẽ đọc đúng
dấu đó. Chế độ legacy không đổi. Không mở rộng vùng sang dòng bên cạnh.

`viesvtr_decoding.py` chỉ dùng kiểm thử/offline, chưa nối vào profile serving.
Prefix beam giữ mọi lớp, cộng alignment CTC trong log-domain, không dùng từ điển,
LM, length bonus hoặc sửa dấu. Beam có pruning nên không là xác suất đúng đã hiệu
chuẩn. Forward CTC tính xác suất của một observation có sẵn để chẩn đoán search;
không dùng gold để chọn kết quả inference. Input/beam/deadline được giới hạn.
Guard chỉ abstain ảnh đồng màu hoặc thanh ngang dài, mảnh, liền trên nền thuần;
giữ mọi pixel khác nền kể cả dấu mờ. Ảnh nhiễu/thanh xiên vẫn undecided; không
coi guard là bộ phân loại text/nontext tổng quát. Chỉ đưa candidate vào runtime
sau kiểm chất lượng/negative/verification, giữ nguyên numeric observers cũ.
`contrast_probe` là một đối chứng offline khác: giữ nguyên ROI, lấy min/max độ
chói toàn ảnh và dùng cùng LUT cho RGB, cutoff 0, không trim. LUT có thể làm bão
hòa kênh màu; không bật mặc định hoặc chọn riêng crop theo chữ mong muốn.

1. Nhận một task nhỏ có input/version/output/acceptance từ Lead; xem [doc vai trò](../../../../docs/team/ai-1-ocr.md) khi cần task chi tiết.
2. Sửa đúng vùng này, báo affected consumer nếu contract/config/version đổi; không tự nhận phần module khác.
3. O1.3/O2: actual engine smoke, OCR CER/geometry/order/error/timing.
4. Ghi commands/checks/output thật và limitations, peer review trước Lead duyệt; [Git Flow](../../../../docs/git-flow.md), không direct push main/develop.

## Folder liên quan

[Folder cha](../SPEC.md). [Scope](../../../../specs/scope.md).
Folder này không có subfolder làm việc cần spec riêng.

SPEC.md là hướng dẫn local, không chứng minh app/model/CI đang chạy. .git/verification tooling/caches và immutable design snapshot không phải folders để team viết application code.
