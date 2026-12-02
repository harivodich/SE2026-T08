# SPEC — src/vietdoc/pipeline/ocr

## Purpose và owner

OCR adapter Owner: AI-1; AI-2 consumer.

## Đặt gì ở đây?

Port và pretrained Vietnamese engine adapter trả blocks/text/order/quads/scores/page dimensions/version.

## Ranh giới và dữ liệu

Không train extractor hoặc business DB; engine failures không fake text. Scope chung: receipt/invoice tiếng Việt, chữ in một trang; prediction/revision bất biến, human approve trước export. File đích chưa có logic là task cần implement, không tự thêm fake implementation.

## Profile nhận dạng có phiên bản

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

1. Nhận một task nhỏ có input/version/output/acceptance từ Lead; xem [doc vai trò](../../../../docs/team/ai-1-ocr.md) khi cần task chi tiết.
2. Sửa đúng vùng này, báo affected consumer nếu contract/config/version đổi; không tự nhận phần module khác.
3. O1.3/O2: actual engine smoke, OCR CER/geometry/order/error/timing.
4. Ghi commands/checks/output thật và limitations, peer review trước Lead duyệt; [Git Flow](../../../../docs/git-flow.md), không direct push main/develop.

## Folder liên quan

[Folder cha](../SPEC.md). [Scope](../../../../specs/scope.md).
Folder này không có subfolder làm việc cần spec riêng.

SPEC.md là hướng dẫn local, không chứng minh app/model/CI đang chạy. .git/verification tooling/caches và immutable design snapshot không phải folders để team viết application code.
