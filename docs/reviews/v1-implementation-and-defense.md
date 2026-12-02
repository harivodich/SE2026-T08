# Nhật ký thay đổi V1 và nội dung chuẩn bị bảo vệ

Ngày lập: 02/12/2026. Phạm vi là receipt/invoice tiếng Việt, một trang, chữ in,
tối đa 30 dòng hàng. Đây là bản giải thích implementation và bằng chứng; không
thay thế kết quả nghiệm thu. **R3 đã chấm đủ 800 mẫu, chỉ đạt 8/10 ngưỡng; chưa đạt V1. Hai exact-row đạt 31,81%/32,50%, dưới ngưỡng 75%.**

## Các thay đổi đã thực hiện

Các commit dưới đây chứa công việc thực tế, không phải số lượng thử nghiệm hay
số lần dùng công cụ. Một số thử nghiệm bị loại không trở thành production code.
Tests được kiểm trên snapshot tích hợp; không khẳng định từng commit trung gian
đã được chạy độc lập. Khi ghép PR cần giữ merge commit để bảo toàn lịch sử.

| Commit | Vấn đề và thay đổi | Bằng chứng/Issue liên quan |
|---|---|---|
| `a6408e964fa9` | Giữ nguyên bytes của source và JSON đã được kiểm SHA-256 khi checkout trên Windows/Linux. | Inventory source, hash reports; #96. |
| `11abf1afaee7` | Job mới không dùng timestamp ứng dụng làm thời điểm retry; tránh bị độ chính xác timestamp của DB trì hoãn claim. | `PostgresJobIT`, PostgreSQL thật; #26, #31. |
| `5e3414a642de` | Khóa metadata thời gian ZIP/JAR để kiểm lại đúng application artifact. | Hai build Linux UTC có cùng SHA; #95. |
| `02ace26d0e85` | Pin dependencies và tách image native lớn khỏi image CPU mặc định; provision wheel OCR theo nguồn/hash. | Docker source28 build/import và cleanup riêng; #60. |
| `2540ef63d185` | Thêm recognizer cho crop OCR với kiểm hash/runtime, bounds và vòng đời load/close rõ ràng. | Tests neural runtime/crop, native OCR và stress DEV; #64. |
| `304cf1b37d1b` | Giữ đủ membership và identity khi bàn giao batch OCR lớn cho consumer. | Handoff/bridge regressions và full native manifest; #64. |
| `277b43fd1a5d` | Constrained decoding dùng schema thật; giữ raw output và hợp đồng dữ liệu train/inference. | ML regressions; không nhận sửa JSON hỏng thành raw-schema pass; #57, #59. |
| `f90a12ad9312` | Kiểm ô cùng dòng, không tái sử dụng bằng chứng; scalar recovery chỉ nhận một nhãn inline hợp lệ và block OCR thật. | Red/green, 240 DEV replay, items không đổi, false-fill 0; #57, #59. |
| `e4fb5a2a70e2` | Sinh/tái tạo bố cục holdout vật lý mới; kiểm tám exposure ledger, archive và receiver mới. | 41 tests/107 subtests; custody R3 200 gốc/800 biến thể; #102. |
| `5493781afc8a` | Khóa evaluator, membership và candidate trước final; giữ đúng status nhãn và semantic gold boundary. | Protocol/exposure/known-score regressions; #54. |
| `0c4509441ac0` | Java bắt buộc acknowledge cảnh báo field do suy luận cột hoặc scalar recovery. | Hai integration cases thật, không bypass approval; #34. |
| `3e96bd65b6d8` | Release gate kiểm đúng source, model/config, final score, browser và restart/restore; thiếu packet phải fail. | CI-gate/release regressions; #95, #66. |
| `8e9dd023b3b7` | Ghi DEV, các final thất bại, dataset/model/confidence card và các giới hạn thực tế. | Reports và manifest hash; #61, #62. |
| `0364f141a930` | Đối chiếu implementation với bằng chứng và câu hỏi bảo vệ, ghi rõ giới hạn của từng phép kiểm. | Bảng này và các câu hỏi bên dưới; không tính tài liệu thành feature mới. |
| `1c385c29dd23` | Công bố metadata custody và protocol R3 đã khóa trước inference. | Candidate trước membership, source/archive/fresh-root QA và inference-start pins; #54, #102. |
| `105fa979f066` | So sánh đường dẫn đã canonicalize trong spy của test Windows 8.3; giữ guard từ chối junction/link của production. | Repro red/green trên cùng alias; hosted Windows Data checks; #95. |
| `2d40a89e1159` | Chuẩn bị hai fixture D22 đầy đủ ở thư mục độc lập đồng thời, giữ mọi phép kiểm và thứ tự cleanup. | Hai lượt 80 mẫu, manifest/file-hash equality và strict validation; #95. |
| `684038407442` | Dựng wheel source28 và kiểm runtime handoff từ root mới; sửa gói bàn giao thiếu inventory của base. | [Gói và phép khôi phục](v1-runtime-handoff.md), 119 payload wheel và loader/hash checks; #60. |
| `8d8d580ee141` | Chạy strict positive/negative D22 validation đồng thời trên hai cây file độc lập; kiểm bytes trước khi sửa manifest âm tính. | 10 tests D22 đạt; CI đúng head đạt trên cả Windows 3.11/3.12; #95. |

| `58c70a2f173d` | Lưu exposure ledger R3 để chặn dùng lại dữ liệu đã mở cho final tương lai. | 800 identities/200 gốc, alias cùng bytes bị từ chối; #54. |
| `881d372ad373` | Hoàn tất đối chiếu thay đổi với bằng chứng và câu hỏi bảo vệ. | Nhật ký implementation; không tính tài liệu là model quality. |
| `5074125` | Công bố R3 thất bại 8/10 cùng coverage/unmatched; giữ nguyên mười ngưỡng. | Báo cáo R3 và hash báo cáo đầy đủ; #66. |
| `91874eb` | Dùng ranh giới header vật lý thay thứ tự OCR để chặn dòng phía trên bảng. | Test đỏ từ review và ca upper/lower thực thi; #57/#59. |
| `79abd96` | Khôi phục ô từ bảng OCR đủ header, nguồn thật, warning và metadata, giữ raw output. | DEV/native/review evidence, normalizer v5; #57/#59. |
| `3cc8b4b` | Thêm bốn bố cục mới h07/h08, source replay và guard chín ledger cho final tương lai. | 43 tests/127 subtests, 60 ca parity layout cũ; #102. |
| `a445443` | Khóa quy tắc Git cho năm file source đã kiểm bytes. | Byte identity giữa archive/native và Git; #96. |
| `354d534` | Lưu đúng bytes source29 vào Git, không đổi logic hoặc khẳng định toàn PR cũ đồng nhất. | Kiểm 195 runtime payload byte-exact; #96. |

## Kết quả đang có và giới hạn của kết luận

- Snapshot source28: `6c588f4fc0ee41fb1efc63bb4fa5d1d8c11478880d2408a6162bccec25fe0727`.
  Toàn bộ 194 runtime files có bytes Git giống inventory đã chạy native.
- Lượt tích hợp cục bộ mới: **1.354 tests và 611 subtests đạt**, hai skips do
  môi trường Windows thiếu Torch/quyền symlink. Đây không phải hosted CI xanh.
  Xem [bản ghi](v1-development-evidence/r3/source28-integrated-checks.json).
- Hosted CI đúng head `8d8d580`: **16 jobs đạt**, hai jobs chỉ dành cho main
  được skip theo policy. Cả Windows 3.11/3.12 đã chạy đủ bước và đạt ở lần đầu
  của head này; không đổi timeout hoặc loại bớt test.
  [Run 46841850070](https://github.com/harivodich/SE2026-T08/actions/runs/46841850070).
  Release main vẫn cần hai jobs riêng và snapshot được nhận.
- Native Linux đã kiểm Java → PostgreSQL → OCR/Qwen → review → export, browser,
  restart và restore; JAR cũ đọc được bản sao restore. Bằng chứng này không kiểm
  luồng ghi/compute bằng bản Java cũ.
- M0 chạy thật trên 80 DEV với cùng OCR, không LoRA, có năm mẫu lỗi schema. M1
  replay có 0/80 lỗi schema; provenance generation source27/replay source28 được
  giữ nguyên. [Đối chứng](v1-development-evidence/r3/source28-M0-comparison.json).
- Final đầu đạt **4/10** ngưỡng; R2 đạt **8/10**. Giữ nguyên thất bại, không đổi
  ngưỡng hoặc dùng lại chúng như kiểm định độc lập sau khi sửa model.
- R3 đã chạy và chấm đủ 800 mẫu: **8/10 ngưỡng đạt**. Exact-row receipt
  878/2760 = 31,81%; invoice 897/2760 = 32,50%, dưới ngưỡng 75%. Dự đoán,
  nguồn và bộ tiêu chuẩn giữ nguyên; [báo cáo R3](v1-final-r3-report.md) lưu đầy
  đủ giới hạn. R3 đã mở, chỉ dùng chẩn đoán DEV cho candidate tiếp theo.

## Câu hỏi kỹ thuật và ý cần giải thích

### 1. Vì sao tách Java và Python?

Java là nơi duy nhất ghi business DB, quản lý revision, approval và export.
Python là private compute service, nhận attempt và trả artifact bất biến. Model
không được ghi business state hoặc nhận DB credential. Nhờ vậy thay model không
đồng nghĩa thay quy tắc duyệt chứng từ.

### 2. Vì sao không chạy model ngay trong HTTP request?

Inference có thể kéo dài và cần giới hạn tài nguyên. Java tạo durable job trên
PostgreSQL rồi runner claim/lease/fence. HTTP compute ở ngoài transaction DB.
Lease/fence chặn attempt cũ ghi kết quả; không tuyên bố compute exactly-once hoặc
GPU dừng tức thì khi cancel.

### 3. OCR và LLM làm những phần nào?

OCR đọc chữ và tọa độ từ ảnh. Qwen3-1.7B dạng text nhận OCR context để chọn vai
trò field và dòng hàng; nó không trực tiếp nhìn ảnh. Verifier chỉ nhận giá trị
có bằng chứng OCR phù hợp. OCR sai vẫn có thể giới hạn độ đúng cuối cùng.

### 4. Vì sao constrained decoding chưa đủ?

JSON đúng schema vẫn có thể chọn sai tổng tiền hoặc ghép nhầm dòng. Vì vậy cần
strict validation của raw output, normalization và evidence matching riêng.
Không sửa raw JSON hỏng rồi gọi là raw-schema pass.

### 5. Khi cắt mất header hoặc model bỏ sót scalar thì làm gì?

Vai trò cột được model suy luận chỉ khi đủ điều kiện đối chiếu OCR cùng dòng;
giữ cảnh báo và bắt người dùng review. Scalar recovery chỉ nhận một nhãn inline
duy nhất, giá trị hợp lệ, không thuộc bảng và gắn vào block OCR thật. Không suy
ra tiền bằng phép cộng, không lấy gold và không bịa bbox của riêng chuỗi con.

### 6. Vì sao confidence có thể là null?

OCR score không phải xác suất field đúng. Chưa đủ calibration support độc lập
thì dùng null/flags và review; không đặt số đẹp như 0,99. Các trạng thái
present/absent/obscured/unlabeled được giữ riêng khi train và chấm.

### 7. B0, M0 và M1 khác nhau thế nào?

B0 là rules baseline; M0 là base model chưa gắn adapter; M1 gắn LoRA đã train.
So sánh cần cùng IDs, OCR, evaluator và phạm vi output; failures phải ở mẫu số.
Replay postprocessor không phải một lượt model generation mới. Không so một
diagnostic có gold với serving thực tế rồi kết luận model tốt hơn.

### 8. Đã fine-tune những gì?

Adapter Qwen và recognizer OCR có run/checkpoint/config/hash riêng. Run Qwen
được ghi 400 optimizer updates; recognizer OCR chỉ dùng crop từ TRAIN đã kiểm.
Loss hoặc chạy được một train-step chỉ chứng minh feasibility, không chứng minh
đạt quality. Chi tiết revision, seed và nguồn nằm trong [model card](v1-model-card.md).

### 9. Vì sao có 800 mẫu mà chỉ nói 200 gốc?

Clean/mild/crop/unreadable cùng base có tương quan. Chúng ở cùng split và không
được coi là 800 quan sát độc lập. Cần báo support theo type, family, row-count và
status; matched-cell accuracy cũng không thay độ đúng toàn bộ bảng.

### 10. Vì sao phải tạo final mới sau mỗi vòng đã xem kết quả?

Sau khi xem lỗi final và sửa pipeline, bộ đó đã tham gia development. Kiểm lại
có ích cho regression nhưng không còn độc lập. R3 dùng h05/h06, loại các exposure
đã biết bằng tám ledger, giữ seed/membership và báo mọi lỗi; không bỏ mẫu khó.

### 11. CI xanh có nghĩa model đã đạt hoặc deploy xong không?

Không. Unit/contract/Java/Web/Docker checks xác nhận những boundary riêng. V1
còn cần ngưỡng quality từng loại trên final, đúng native provider, source/model
pins và artifact đã kiểm. Docker build/import source28 đã đạt; GPU/full-model
inference trong container và CPU RAM16GB chưa được kiểm. Chưa đạt mục tiêu p95
toàn pipeline ≤5 giây; chứng từ nhiều dòng có thể mất hơn 30 giây.

### 12. Giữ lịch sử các PR đã squash như thế nào?

Đã kiểm preservation trên develop: 34 merged PR heads đều reachable, 206 ancestor
commits trong snapshot trước lượt này. Main chỉ nhận đầy đủ ancestry khi release
bằng merge commit. Số PR không bằng số commit; không tạo commit giả, backdate hoặc
đổi author. Sau merge main còn cần fresh clone kiểm ancestry/counts; #96 giữ mở
cho đến khi đủ bước đó.

### 13. Vì sao sửa test mà không phải nới điều kiện để CI xanh?

Đường dẫn Windows 8.3 và đường dẫn dài có thể chỉ cùng một file. Test spy phải
so đường dẫn đã resolve; production vẫn từ chối junction và file ngoài packet.
Lỗi này có repro fail trước sửa và pass sau sửa trên cùng đầu vào.

Khi job hết 15 phút, mọi phép kiểm hoàn tất trước đó vẫn đạt. Thay đổi tiếp theo
chỉ cho các lượt kiểm đầy đủ chạy đồng thời ở thư mục độc lập: vẫn dựng hai bộ
80 mẫu, so toàn bộ bytes, chạy strict validator và bắt đúng lỗi metadata/lineage.
Case âm tính dùng bản sao đã kiểm hash, tránh sửa file mà validator dương tính
đang đọc. CI thật sau sửa đạt; chưa có phép đo chứng minh mọi runner tương lai
đều hết biến động thời gian. Không tăng timeout, skip case hoặc đổi source/model
đang chạy final.

### 14. Vì sao đủ weights mà vẫn chưa chắc chuyển máy chạy được?

Loader còn cần config, manifest, inventory, tokenizer và đúng tên thư mục revision.
Gói cũ thiếu `inventory.json` nên bị từ chối khi kiểm trên root mới. Overlay
revision2 thêm đúng file gốc 4.071 bytes đã được manifest pin; không tự dựng lại
metadata khác để qua kiểm. Gói sửa đã qua loader từ wheel mới cài, base/adapter/OCR
và JAR đều khớp hash. Phép kiểm này chưa chạy full inference trong môi trường nhận;
bằng chứng chạy model native và giới hạn phần cứng được ghi riêng.

## Điều kiện còn lại trước khi gọi là V1

1. Bản sửa mất dòng hàng đã kiểm DEV/native; xem [báo cáo](v1-row-recovery-report.md).
   Không dùng R3 đã mở làm kiểm định độc lập của bản sửa.
2. Nghiệm thu runtime/source mới và final mới độc lập dưới cùng mười ngưỡng;
   chỉ tạo acceptance index khi đủ 10/10. Giữ mọi báo cáo thất bại.
3. CI đúng head PR xanh; người sở hữu review/merge develop và release main bằng
   merge commit. Kiểm clone/history và cập nhật Issue/Project theo evidence.
