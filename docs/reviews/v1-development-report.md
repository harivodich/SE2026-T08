# Nghiệm thu phát triển model và tích hợp V1

Bản ghi này chỉ trình bày kết quả **dev** của candidate đã đóng băng. Chất lượng final và quyền phát hành được nghiệm thu riêng; không dùng CI xanh hoặc các số dưới đây để thay thế.


## Snapshot hiện tại source31 — cập nhật 03/12/2026

Candidate `v1-r4-observed-header-dev` dùng OCR artifact2/profile7 và normalizer
`schema-canonical-header-ocr-recovery.v5`. Qwen/adapter 400 updates giữ nguyên.
Snapshot source31 có archive SHA-256
`e8848032c2384c8361692f56c59f72265e34f7911fd499731619d1ebc2eec367`;
CI đúng commit `c3f95a0` đã đạt. [Final R5](v1-final-r5-report.md) hoàn tất generation đủ 800 mẫu và chấm đủ 10/10
ngưỡng đã chốt; owner review/main release còn riêng. R3 FAIL8/10 và R4 invalid-unopened
được giữ nguyên trong các báo cáo lịch sử.

[Kiểm source31](v1-development-evidence/r5/source31-controller-verification.json)
gồm Java/PostgreSQL/OCR/Qwen, bảy bước browser mỗi loại, restart/replay,
backup/restore và JAR cũ đọc hai approved documents từ bản sao restore.
Docker source31 đã build/import/dependency smoke và dọn daemon riêng;
full GPU container, CPU/RAM16 GB và p95 toàn pipeline ≤5 giây chưa được nghiệm thu.
Sáu ca DEV dài nhất khi cùng nạp OCR/Qwen giữ nguyên raw output đã ghi nhận.

[Bàn giao hiện tại](v1-runtime-handoff.md) thay hướng dẫn source28 ở cuối báo cáo:
base kit cùng overlay source31 đã giải tại root mới, kiểm đủ 396 file nguồn,
195 runtime files và 120 package payload của wheel. Source30→31 chỉ thay ngân sách
CI; wheel được dùng lại sau kiểm byte parity, không build hoặc chạy model lại.
240 DEV/30 quality floors và đối chứng B0 cũng chỉ được tái sử dụng theo các
inference dependency hash còn nguyên, không gắn nhãn generation mới.

Các mục bên dưới ghi nhận các mốc cũ và giới hạn lúc đo; không thay thế snapshot
hiện tại hoặc kết luận nghiệm thu độc lập R5.

## Candidate tiếp theo — cập nhật 01/12/2026

Candidate `v1-r2-neural-label-dev` dùng OCR profile 6
`canonical-neural-trim250-contract-labels.v2`, artifact v2 và normalizer
`schema-canonical-decimal-preserved.v2`. Qwen/base/LoRA/config giữ nguyên; recognizer
OCR được fine-tune thêm từ crop thuộc 200 chứng từ TRAIN, không dùng DEV/final để
train. Checkpoint OCR có SHA-256
`4b862922472f19fca90d9bdd459b9d52edd99a96b0047382771f1f269f159196`.

M1 chạy thật trên hai cohort DEV, mỗi cohort 80 biến thể. Cả hai đều đạt đủ năm
ngưỡng cho từng loại, tổng 20/20 gate. Cohort rehearsal dùng các bố cục đã lộ
H01/H02; đây là dữ liệu phát triển, không còn là final độc lập.

| Cohort | Loại | Raw schema | Scalar present | Tổng tiền | Ô bảng đã ghép | Dòng đúng đủ 5 ô |
|---|---|---|---|---|---|---|
| DEV gốc | receipt | 100.00% (40/40) | 100.00% (82/82) | 100.00% (20/20) | 99.56% (908/912) | 95.11% (175/184) |
| DEV gốc | invoice | 100.00% (40/40) | 98.70% (152/154) | 100.00% (20/20) | 99.56% (913/917) | 94.57% (174/184) |
| Rehearsal | receipt | 100.00% (40/40) | 98.50% (131/133) | 100.00% (30/30) | 97.32% (1163/1195) | 80.43% (222/276) |
| Rehearsal | invoice | 100.00% (40/40) | 99.07% (214/216) | 100.00% (30/30) | 97.31% (1192/1225) | 82.61% (228/276) |

Tử số, mẫu số, raw/verified metrics và gate được giữ nguyên trong
[DEV gốc](v1-development-evidence/r2/original-summary.json) và
[rehearsal](v1-development-evidence/r2/rehearsal-summary.json). Không loại failures
hoặc biến thể khỏi mẫu số. Ô đã ghép vẫn là metric có điều kiện; không coi đó là
độ chính xác toàn bộ ô nguồn.

Hai lượt M1 được sinh với source 18. Sau khi đóng gói profile 6, native chạy lại
160 mẫu; ảnh RGB, nội dung, tọa độ và token đầu vào Qwen khớp. Native chuyển một
raw detector score thành null đúng policy; không dùng score này làm xác suất
field đúng. Có [23 module inference/verifier/normalizer không đổi](v1-development-evidence/r2/code-parity.json)
giữa source 18 và source 21. [Bằng chứng parity](v1-development-evidence/r2/native-parity.json)
cho phép dùng lại các lượt sinh đã ghi nhận, không đổi nhãn chúng thành inference
native mới. B0 chạy trên cùng đầu vào native và không tốt hơn M1 về tổng tiền ở
cả hai loại/cohort; [báo cáo đối chiếu](v1-development-evidence/r2/B0-nonregression.json).
M0 đã chạy thật trên 160 đầu vào native của hai cohort và được chấm cùng gold/
evaluator; M1 giữ nguyên provenance của lượt sinh đã chứng minh input parity,
không gắn nhãn thành inference native mới hoặc so sánh có mọi artifact pin trùng
nhau. [Đối chiếu DEV](v1-development-evidence/r2/native-paired-DEV-comparison.json)
giữ raw-schema failure trong mẫu số: M0 có 5 mẫu lỗi ở DEV cũ và 4 ở rehearsal;
M1 không có mẫu lỗi. Exact-row M0 lần lượt 10/184 receipt, 9/184 invoice ở DEV
cũ; 13/276 và 15/276 ở rehearsal. Đây là control DEV, không phải kết quả final.

Source 21 đã chạy Java/PostgreSQL/native Qwen, bảy bước browser, restart/replay và
backup/restore DB cùng storage: [native acceptance](v1-development-evidence/r2/native-e2e.json).
Ca browser hoàn thành sau khi đồng bộ lại state và xác nhận response tải lại;
log các lượt chờ bị timeout được giữ để tra cứu.

Khi nạp đồng thời OCR và Qwen, bốn đầu vào DEV dài nhất theo cohort/loại có
7.229–7.617 token, thời gian 33,28–35,75 giây, cùng raw output đã ghi nhận.
Torch peak allocated 4.839.428.096 byte; các điểm lấy mẫu NVIDIA cao nhất
5.154 MiB, không phải đo peak liên tục. Sau close còn 8.519.680 byte Torch
allocated; không tuyên bố GPU về 0 hoặc được giải phóng tức thì khi cancel.
[Số đo và giới hạn](v1-development-evidence/r2/co-resident-DEV.json) chỉ áp dụng
RTX3060 12GB/môi trường đã pin, không chứng minh chạy trên CPU hoặc laptop RAM16GB.

Candidate model đã được khóa trước khi tạo bộ final mới 200 chứng từ gốc/800 biến
thể H03/H04. Chủ repo đã duyệt sửa recipe của 40 crop không có dòng hàng, giữ
nguyên chứng từ gốc và seed. Đúng 240 file tài sản thay đổi, mọi tài sản khác giữ
nguyên byte; số trường scalar còn nhìn thấy trong nhóm này tăng từ 147 lên 237.
Đây là thay đổi điều kiện crop có ghi nhận, không phải bộ benchmark bất biến.
QA nguồn, bản đóng gói và thư mục nhận mới đều đạt: 200 chứng từ gốc, 800 biến
thể, 4 bố cục, tổng 4.224,95 giây. OCR/model đã hoàn tất đủ 800 mẫu một lượt;
bộ chấm kiểm lại dự đoán lưu trong môi trường renderer/font gốc: **đạt 8/10 ngưỡng, chưa đạt nghiệm thu V1**.
Xem [báo cáo R2](v1-final-r2-report.md). Bộ final thất bại 4/10 trước đó giữ nguyên.

Source 24 chỉ sửa metadata nền tảng ZIP để wheel runtime tái lập cùng SHA-256
trên Windows/Linux; inference AST còn lại không đổi. Source 25 chỉ thêm thư viện
`libGL` và kiểm import các provider thực trong Dockerfile. Xem
[parity của wheel](v1-development-evidence/r2/source24-packaging-parity.json) và
[phạm vi source 25](v1-development-evidence/r2/source25-container-parity.json).

[Nghiệm thu source 25](v1-development-evidence/r2/native-source25-e2e.json) đạt
receipt/invoice, đủ bảy bước browser trong một workflow mới, restart/replay và
restore cùng phiên bản Java. Lỗi chờ ở test harness cũ đã được tái hiện: predicate
`async` của `waitForFunction` trả về sớm; helper mới poll kết quả API thực và kiểm
trạng thái hoàn tất trước reload. Không quy lỗi này thành lỗi ứng dụng.

Image source 25 đã build và kiểm import offline OpenCV/Paddle/Tesseract, Torch,
Transformers/PEFT/XGrammar cùng runtime đã pin; `pip check` đạt.
[Receipt container](v1-development-evidence/r2/source25-container-smoke.json) và
[cleanup](v1-development-evidence/r2/source25-container-cleanup.json) xác nhận
Docker/containerd riêng đã dừng, supervisor exit 0. Image source 24 trước đó thiếu
`libGL.so.1`; red-control và log được giữ riêng. Chưa kiểm GPU hoặc inference đầy
đủ bên trong container vì host chưa có NVIDIA container runtime. Do đó **chưa nghiệm thu V1, chưa đủ điều kiện
release main**.

Bổ sung [kiểm JAR cũ](v1-development-evidence/r2/previous-Java-restore.json):
artifact CI tại develop `0bf1275`, SHA-256
`71c96ca60ff859c5d0c8a1ca651296adbf5122d9bceed83b7e775ed533c58f0d`, đã khởi
động với bản sao DB/storage từ nghiệm thu source 25 và đọc đúng approved head,
canonical image, export bytes cho cả hai loại. Test chạy chỉ đọc, worker tắt;
không chứng minh old-model quality, luồng ghi/compute của bản cũ hoặc downgrade
qua migration chưa kiểm. Java/PG test đã dừng, DB bản sao và phiên test đã xóa.

Source 26 chỉ sửa ba nhánh nhận dạng/đường dẫn của evaluator để đọc đúng
`vietdoc.holdout-source.v2`; model, code inference, dataset, dự đoán và ngưỡng
không đổi. Lỗi được phát hiện trước khi có điểm final. [Diff và parity code](v1-development-evidence/r2/evaluator-v2-code-parity.json),
[ba control số non-final](v1-development-evidence/r2/evaluator-v2-numeric-parity.json)
và [oracle v2 32 mẫu](v1-development-evidence/r2/evaluator-v2-expected-oracle.json)
được lưu riêng. Oracle dùng dự đoán synthetic bằng gold để kiểm bộ chấm,
không phải accuracy model: đúng 141 scalar và 12 dòng đầy đủ theo số đếm độc lập.
[Nghiệm thu native source 26](v1-development-evidence/r2/native-source26-e2e.json)
đạt cả hai loại, đủ bảy bước browser cho từng loại, restart và restore. JAR Linux
được giữ nguyên; [wheel mới](v1-development-evidence/r2/source26-wheel-payload-parity.json)
chỉ đổi ba file evaluator và RECORD so với wheel source 25.

[Bốn negative controls trên browser thật](v1-development-evidence/r2/browser-negative-source26.json)
kiểm chuỗi HTML lưu rồi reload vẫn là văn bản, thiếu CSRF trả 403, stale save trả
409 mà không đổi head/version, và không tạo overlay khi thiếu tọa độ. Bộ này
chạy riêng với demo fixture/H2 và đúng JAR `d5356dd6…`, app.js hash khớp checkout;
không thay thế nghiệm thu PostgreSQL/OCR/Qwen. Browser và Java test đã đóng sạch.

## Candidate đầu — số liệu lịch sử

Qwen3-1.7B ở revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`, LoRA 400 optimizer updates, BF16/CUDA, seed 2301. Training có 400 mẫu hợp lệ, cân bằng 200 receipt/200 invoice, được xử lý đủ một lượt; không có mẫu bị loại. Train và dev tách theo nhóm nguồn/layout/base document.

B0 là baseline quy tắc; M0 là Qwen gốc không adapter; M1 là cùng model có adapter. Cả ba chạy thật trên cùng 80 mẫu dev, cùng thứ tự, OCR và các hash schema/prompt/serialization/config. So sánh [đã kiểm các pin](v1-development-evidence/comparison.json); số đếm và tài nguyên ở [metrics.json](v1-development-evidence/metrics.json).

| Model | Loại | Raw schema | Scalar present | Tổng tiền | Ô bảng đã ghép | Dòng đúng đủ 5 ô |
|---|---|---|---|---|---|---|
| B0 | receipt | 100.00% (40/40) | 24.39% (20/82) | 0.00% (0/20) | Không có mẫu số (0/0) | 0.00% (0/184) |
| B0 | invoice | 100.00% (40/40) | 38.96% (60/154) | 0.00% (0/20) | Không có mẫu số (0/0) | 0.00% (0/184) |
| M0 | receipt | 95.00% (38/40) | 68.29% (56/82) | 75.00% (15/20) | 77.87% (95/122) | 5.98% (11/184) |
| M0 | invoice | 92.50% (37/40) | 69.48% (107/154) | 80.00% (16/20) | 61.39% (62/101) | 2.72% (5/184) |
| M1 | receipt | 100.00% (40/40) | 89.02% (73/82) | 100.00% (20/20) | 96.14% (847/881) | 79.35% (146/184) |
| M1 | invoice | 100.00% (40/40) | 92.86% (143/154) | 100.00% (20/20) | 95.46% (862/903) | 77.17% (142/184) |

Các trường thất bại/thiếu vẫn ở mẫu số. `matched_cell_accuracy` có điều kiện trên ô đã ghép; báo cáo JSON giữ thêm `e2e_cell_accuracy`, ô không ghép, trạng thái obscured/unlabeled và accounting. Exact row cần đúng cả năm ô, không phải chỉ đúng số dòng. Không hạ tiêu chuẩn 98/85/95/85/75 đã chốt theo từng loại.

M1 đạt đủ năm ngưỡng trên dev và không giảm tổng tiền so với B0. Điều này chưa chứng minh kết quả trên 200 chứng từ gốc thuộc bốn bố cục final độc lập. Không chọn checkpoint, prompt hoặc threshold mới từ final.

## Candidate R3 đang kiểm chứng trên DEV (02/12/2026)

Final R2 đã mở, đạt 8/10 ngưỡng và chưa đạt V1; giữ nguyên [báo cáo R2](v1-final-r2-report.md).
R2 không còn là kiểm định độc lập cho candidate sửa sau đó. Không thay ngưỡng,
nhãn hay kết quả lịch sử.

Chẩn đoán tái hiện hai lỗi: nhãn ngày ở panel bên phải kết thúc bảng hàng quá sớm;
một mảnh tiêu đề Tesseract đọc đúng bị thay bằng quan sát neural sai dấu. Bản sửa
giới hạn panel bên phải vào vùng tiêu đề/hàng đầu và giữ kiểm tra footer. Profile 7
`canonical-neural-trim250-header-fragments.v3` giữ từ tiêu đề được Tesseract quan
sát nguyên văn, không sửa theo gold hay tạo giá trị/tọa độ. Profile cũ giữ chính
sách chọn OCR cũ; weights đã pin không đổi.

Source 27: `ea6eced905ba68e2b1fa841755a404b4c267616565466b2ca246697e1d0e6db0`.
Cục bộ: 1.109 tests và 413 subtests đạt. Hai ca không chạy được trên Windows đã
chạy riêng trên Linux và đều đạt. Probe host trên 12 ảnh sạch thuộc R2 đã lộ xác
nhận quan sát gốc “lượng” bị thay thành “lương”; đây là chẩn đoán, không là điểm
chất lượng model.

Replay chỉ sửa parser, giữ nguyên raw model/OCR R2: exact-row 66,49% receipt và
70,40% invoice, vẫn dưới 75%. Đây là phép đo DEV sau khi R2 đã lộ, không thay thế
final. Candidate profile 7 chạy OCR/Qwen thật trên ba bộ DEV, mỗi bộ 80 mẫu;
bộ H03/H04 dùng giá trị mới trên bố cục đã lộ. DEV gốc đã đạt 10/10 ngưỡng:
receipt có scalar/tổng tiền 100%, ô đã ghép 99,56%, dòng đủ năm ô 95,11%; invoice
có scalar 98,70%, tổng tiền 100%, ô đã ghép 99,56%, dòng đủ năm ô 94,57%. Raw
JSON của cả hai loại đúng schema 100%. [Số đếm và provenance M1](v1-development-evidence/r3/original-M1-summary.json)
được lưu riêng cho lượt sinh source 27 này, không đổi tên lượt lịch sử thành lượt mới.

[B0 trên đúng đầu vào native](v1-development-evidence/r3/original-B0-summary.json)
chỉ đạt 2/10: các alias không thuộc rules của B0 giữ null. M1 không giảm tổng tiền
so với B0 trên bộ này. Schema của B0 là kiểm tra output rules, không phải thống kê
raw generation của model. Hai cohort còn lại đã chạy xong: tổng 240 mẫu, cả
30/30 ngưỡng chất lượng đạt. [H01/H02 M1](v1-development-evidence/r3/H01H02-M1-summary.json)
có exact-row 95,65% receipt và 98,19% invoice; [H03/H04 M1](v1-development-evidence/r3/H03H04-M1-summary.json)
có exact-row 86,59% receipt và 81,88% invoice. Mẫu số và accounting nằm trong JSON.

Kiểm chống thoái lui vẫn **chưa đạt**: tổng tiền invoice H03/H04 của M1 đúng
29/30, trong khi [B0](v1-development-evidence/r3/H03H04-B0-summary.json) đúng
30/30. Một crop có tổng tiền OCR đọc được nhưng raw model sinh giá trị khác;
evidence validator từ chối giá trị không được hỗ trợ và trả null. Không giảm
ngưỡng, thay mẫu hay ghi đè lượt sinh này để nhận candidate. Chưa đóng băng hoặc
mở final tiếp theo; kiểm ứng dụng source27 đang chạy độc lập với quyết định chất lượng.

### Candidate source28: khôi phục scalar có nguồn, chưa nhận V1

Source28 `6c588f4fc0ee41fb1efc63bb4fa5d1d8c11478880d2408a6162bccec25fe0727`
dùng normalizer `schema-canonical-inline-ocr-recovery.v4`. Chỉ khôi phục scalar
null/không khớp model khi có đúng một nhãn kèm giá trị hợp lệ trong cùng block
OCR và gắn được geometry nguồn. Không dùng nhãn rời, nhãn cạnh tranh, phép tính
hoặc gold. Bằng chứng là toàn block thật, có flag `SOURCE_REGION_FULL_BLOCK`;
`OCR_SCALAR_RECOVERED` bắt buộc review/acknowledgement và confidence vẫn null.
Raw model bất biến, không coi dữ liệu khôi phục là raw generation của model.

[Replay DEV240](v1-development-evidence/r3/source28-DEV-qualification.json)
giữ nguyên bytes raw model/OCR source27, đạt 30/30 ngưỡng và 6/6 so sánh tổng
tiền với B0. Khôi phục 12 scalar; present-scalar EM đạt 100% từng cohort/type,
false-fill bằng 0. Mọi items array giữ nguyên. Tổng tiền invoice H03/H04 đạt
30/30 so với B0 30/30; báo cáo source27 29/30 ở trên vẫn được giữ nguyên.
Đây là replay postprocessor, không phải lượt sinh model mới hoặc điểm final.

[Ứng dụng source28](v1-development-evidence/r3/source28-native-summary.json)
chạy Java/PostgreSQL/OCR-Qwen thật, browser bảy bước mỗi loại, restart và restore
đều đạt. [JAR cũ đọc bản sao restore](v1-development-evidence/r3/source28-previous-JAR-restore.json)
đạt; không suy rộng sang khả năng compute/write bằng JAR cũ.
[Sáu đầu vào DEV dài nhất](v1-development-evidence/r3/source28-co-resident-DEV.json)
đạt raw parity khi OCR/Qwen cùng nằm trong bộ nhớ; 7.229–7.617 input tokens,
Torch peak 4.839.428.096 bytes. NVML chỉ lấy mẫu, không phải peak liên tục.

Candidate được đóng băng trước khi sinh membership/images final mới. Bộ mới
vẫn 200 chứng từ gốc, bốn bố cục vật lý mới h05/h06, 800 biến thể, đủ tám ledger
loại trừ exposure. Custody/source replay phải đạt trước final-open; chưa có điểm
final mới hoặc quyết định nhận V1. Không hạ ngưỡng, chọn lại seed theo kết quả
hoặc ghi đè thất bại của hai final trước.

### Tích hợp native R3 source27

[Kiểm ứng dụng](v1-development-evidence/r3/native-summary.json) đã đạt với
PostgreSQL, Java JAR UTC và OCR profile7/Qwen thật: hai loại chứng từ hoàn tất
compute, duyệt và xuất. [Receipt](v1-development-evidence/r3/browser-receipt.json)
và [invoice](v1-development-evidence/r3/browser-invoice.json) đều đạt bảy bước
trình duyệt: upload native, sửa revision, rerun giữ head, adopt, lịch sử chỉ đọc,
chặn duyệt khi thiếu trường bắt buộc và duyệt/xuất.

Khởi động lại Java giữ dữ liệu và replay response đã commit; backup/restore bằng
cùng JAR đạt trên hai chứng từ. [JAR develop cũ đọc bản sao restore](v1-development-evidence/r3/previous-jar-restore.json)
cũng đạt: current head, canonical bytes và export bytes khớp hash. Phép kiểm này
chỉ chứng minh khả năng đọc với migration đã kiểm; không chứng minh old-model
quality hoặc write/compute bằng JAR cũ. Java/PostgreSQL test đã dừng, DB bản sao
và phiên xác thực test đã được dọn. Không truy cập final hoặc triển khai production.
Các kết quả tích hợp này không xóa lỗi chống thoái lui chất lượng đã nêu.

## Runtime và tích hợp

Môi trường đo: Linux, RTX 3060 12 GB, Torch 2.14.1+cu126, Transformers 5.20.2, PEFT 0.21.2, PaddleOCR 3.3.2/Tesseract 5.5.3. Cold load 8.41 giây; peak VRAM của process 4.41 GiB. Đây không phải mức bộ nhớ đảm bảo cho mọi máy hoặc workload.

| Loại | Median model/evidence | p95 model/evidence |
|---|---|---|
| receipt | 2693 ms | 33284 ms |
| invoice | 3078 ms | 35828 ms |

Các thời gian này gồm toàn bộ lượt inference/evidence của từng mẫu dev; không bao gồm OCR/HTTP và không phải p95 của request tạo job. Chứng từ nhiều dòng có thể mất trên 30 giây; chưa đạt một mục tiêu xử lý toàn chứng từ p95 ≤ 5,0 giây.

Candidate dùng OCR profile 4 `canonical-x2-pad10-numeric-bilingual.v1`, sáu model files được pin, artifact v2 và decoder `xgrammar-json-schema.v1`. Schema gốc cùng evidence matcher vẫn quyết định đầu ra; không sửa JSON lỗi hay tự thêm giá trị thiếu. Default/historical profiles được giữ để tương thích.

Native acceptance đã chạy Java → PostgreSQL → OCR/Qwen thật với receipt/invoice, kiểm canonical artifacts, sửa/duyệt/xuất, rồi restart và backup/restore. Browser đã kiểm thêm rerun giữ head, nhận candidate, lịch sử chỉ đọc và chặn duyệt nếu thiếu tổng tiền. Native và dev có source inventory/hash riêng; không gắn nhãn một lượt sinh cũ thành lượt mới.

Full unit Linux: 1.313 tests và 1.171 subtests đạt; một test so byte ảnh canonical cần môi trường native đã khai báo được bỏ qua. Preflight xác nhận font khớp nhưng renderer binaries khác, nên không nhận là đã chứng minh byte ảnh lịch sử. Fresh-root custody và QA bộ final có bằng chứng độc lập.

## Confidence, giấy phép và tái lập

Giữ confidence/method null cùng flags. Không có bộ calibration độc lập đủ điều kiện; không báo ECE/Brier hoặc xác suất đúng từ OCR score. Xem [chính sách confidence](v1-confidence-policy.md).

Base Qwen và tessdata_best dùng Apache-2.0; detector PP-OCRv5_mobile_det được publisher [khai báo Apache-2.0](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_det/blob/0d63e78e2b680928f6b1747d76a08db6e645efb7/README.md), đã đối chiếu khớp cả parameters, JSON và YAML với candidate. [Nguồn và hash giấy phép](v1-development-evidence/license-provenance.json) được lưu riêng; runtime kit giữ LICENSE, upstream manifests, tokenizer, OCR files và adapter đã kiểm hash. Dataset là chứng từ tổng hợp, không phải hóa đơn thật; không đưa dataset/weights/credentials vào Git.

Source v13 có archive SHA-256 `2ef305a4f95661dc9b041d7abe77a47a30c5f348f470e723248fe18991c0b459`. M1 dev được sinh từ source v12; bản vá ASCII sau đó đã đối chiếu đủ 4.822 chuỗi quan sát, không đổi quyết định nhận dạng trên tập này. Các module generation/evidence giữ nguyên. Các hash nguyên gốc nằm trong JSON, không được viết lại lịch sử để che khác biệt snapshot.

Tái lập đầy đủ dùng candidate config, base/tokenizer/OCR/adapter, source, evaluator và gói input/prediction dev đã pin. Runtime kit chứa optimizer summary, không chứa trạng thái optimizer/RNG đủ cho exact resume. Candidate chưa tự kích hoạt production; publication, main release và deployment có cổng riêng.

### Khôi phục runtime source28 vào root mới

[Gói bàn giao source28](v1-runtime-handoff.md) đã được dựng và giải lại vào
thư mục mới. Lượt này tìm thấy base kit cũ thiếu `inventory.json`; overlay
revision2 bổ sung đúng file gốc đã khai trong manifest, không đổi weights hay
source. Wheel có 119 payload bằng bytes source28; các loader kiểm được snapshot,
adapter, OCR profile7, 194 runtime files và tested JAR. Kiểm integrity/import
này không phát sinh lượt model mới hoặc thay kết quả final.
