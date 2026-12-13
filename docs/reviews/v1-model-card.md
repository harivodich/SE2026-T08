# Model card — các candidate V1

## Candidate hiện tại — R5 đạt ngưỡng V1

`v1-r4-observed-header-dev`/source31 dùng OCR profile7/artifact2 và verifier
`schema-canonical-header-ocr-recovery.v5`, Qwen3-1.7 B/LoRA400 updates giữ nguyên.
Final độc lập R5 đạt 10/10 ngưỡng trên200 gốc/800 biến thể: schema/scalar/total100%
ở cả hai loại; matched-cell97,33%/94,76%; exact-row83,99%/81,01%.
[Báo cáo R5](v1-final-r5-report.md) giữ mẫu số, thiếu/sai, các lớp obscured và
nguồn synthetic value revision2. Chưa xác nhận chất lượng hóa đơn thật,
CPU16 GB, GPU container hay latency≤5 giây; confidence null/flags, bắt buộc review.
[Bằng chứng release](v1-acceptance/index-r5.json) đã qua validator thực tế;
owner review/merge/main/deploy là bước riêng. Các candidate thất bại dưới đây giữ nguyên.

## Candidate R3 — final đã chấm, chưa đạt V1

`v1-r3-inline-scalar-dev` dùng OCR profile7/artifact2, cùng Qwen/LoRA đã pin,
normalizer `schema-canonical-inline-ocr-recovery.v4`. Candidate được khóa trước
khi sinh membership final h05/h06; **đạt 8/10 ngưỡng, chưa đủ điều kiện phát hành V1**. Receipt exact-row 878/2760 = 31,81%, invoice 897/2760 = 32,50%, dưới ngưỡng 75%. [Báo cáo R3](v1-final-r3-report.md) giữ số đếm và giới hạn; các kết quả thất bại bên dưới giữ nguyên. R3 hiện đã mở và chỉ dùng chẩn đoán DEV cho candidate mới.

Trên 240 mẫu DEV, replay giữ nguyên bytes generation/OCR và chỉ áp dụng verifier
scalar mới đạt 30/30 ngưỡng, 6/6 phép chống thoái lui tổng tiền so với B0; toàn bộ
items không đổi. Đây không phải một lượt model generation mới. Recovery chỉ nhận
giá trị inline có một nhãn vai trò duy nhất, đúng normalization và gắn được vào
block OCR thật; luôn giữ raw model, confidence null và cảnh báo bắt buộc review.

[Đối chứng 80 mẫu DEV gốc](v1-development-evidence/r3/source28-M0-comparison.json)
chạy M0 thực tế bằng base model không LoRA, cùng OCR profile7 và postprocessor:
5/80 mẫu lỗi schema, receipt scalar 74/82 và tổng tiền 18/20; invoice scalar
154/154 và tổng tiền 20/20. M1 có 0/80 mẫu lỗi schema, scalar 236/236 và tổng
tiền 40/40. M1 vẫn mang provenance generation source27/replay source28; không
gọi đây là so sánh hai lượt generation mới. Không chọn lại candidate sau phép đo.

Native source28 đã kiểm Java/PostgreSQL/OCR/Qwen, browser, restart và restore;
JAR cũ đọc được bản sao restore. Docker source28 build/import offline đạt và
daemon riêng đã dừng sạch. **Chưa kiểm full-model/GPU inference trong container**;
bằng chứng model thực tế hiện thuộc runtime native Linux.

## Candidate R2 — kết quả mới

`v1-r2-neural-label-dev`: **đạt 8/10 ngưỡng final, chưa đạt nghiệm thu V1** trên 200 gốc/800 biến thể độc lập với dữ liệu phát triển của R2.
Chưa tự merge main hoặc deploy. [Báo cáo R2](v1-final-r2-report.md) và
[mười gate](v1-final-r2-evidence/quality-gates.json) giữ số đếm/phạm vi/tất cả lỗi.

| Chỉ số | Receipt | Invoice | Ngưỡng mỗi loại |
|---|---|---|---|
| JSON gốc đúng schema | 100.00% (400/400); đạt | 100.00% (400/400); đạt | 98% |
| Scalar hiện diện | 99.11% (1117/1127); đạt | 98.66% (2061/2089); đạt | 85% |
| Tổng tiền | 100.00% (260/260); đạt | 98.00% (294/300); đạt | 95% |
| Ô bảng đã ghép | 98.22% (8319/8470); đạt | 98.45% (8624/8760); đạt | 85% |
| Dòng đúng đủ năm ô | 58.62% (1618/2760); chưa đạt | 61.34% (1693/2760); chưa đạt | 75% |

Qwen/base/LoRA/config giữ nguyên; OCR profile 6
`canonical-neural-trim250-contract-labels.v2`, artifact v2, normalizer
`schema-canonical-decimal-preserved.v2`. Recognizer OCR đã fine-tune 400 updates
chỉ trên crop TRAIN; checkpoint
`4b862922472f19fca90d9bdd459b9d52edd99a96b0047382771f1f269f159196`.
Release manifest `60a07848440fd2aa79f1c73477d1ddd7e97e2b7dabfa011b991d4ed7b4ec9f41`.
Không dùng gold/labels final khi model inference. 40 crop không có dòng hàng đã
được sửa recipe theo phê duyệt trước inference, giữ nguyên gốc/seed; số scalar
còn thấy tăng từ 147 lên 237 và được báo riêng, không gọi là benchmark bất biến.

Native Java/PG/OCR/Qwen, bảy bước browser, restart/replay và same-version restore
đã đạt. Previous hosted Java JAR đọc được approved heads/canonical/export từ bản
sao restore; chưa kiểm luồng ghi/compute của bản cũ. Docker build/import offline
đạt; GPU/full-model inference trong container chưa chạy. Chưa đo CPU/RAM16GB
hoặc đạt p95 toàn pipeline ≤5 giây. Confidence vẫn null/flags, không phải đã
calibrate. V1 cần kiểm CI và nhận đúng snapshot trước release main.

## Candidate đầu — lịch sử được giữ nguyên

Candidate `v1-dev-qwen-bilingual`: **CHƯA ĐẠT (4/10 ngưỡng final đạt)**. Đây là candidate được đo; chưa tự kích hoạt production, chưa phải xác nhận human review hoặc quyền phát hành.

## Mục đích và đầu vào

Trích xuất JSON cho receipt/invoice tiếng Việt, chữ in, một trang; người dùng chọn type. Model là Qwen3-1.7B dạng text, nhận OCR text/block IDs/tọa độ canonical cùng instruction, không nhận ảnh trực tiếp. Không hỗ trợ handwriting, multipage hoặc loại chứng từ thứ ba. Thiếu evidence thì abstain/null/flags; không tính tiền hoặc đoán ô bị che để điền dữ liệu.

Base/tokenizer revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`, LoRA rank8/alpha16/dropout0,05 trên attention q/k/v/o, base đóng băng. Adapter được train thật một lượt 400 mẫu/400 optimizer updates, BF16, seed2301, microbatch1/accumulation1. Không đưa dev/final hoặc OCR prediction vào gold train.

## Runtime và kiểm soát đầu ra

Serialization `vietdoc_ocr_context_v5`, prompt `qwen3-business-json.v6`, context đầu vào tối đa8192tokens, sinh tối đa3072tokens, batch1/greedy/non-thinking. Quá budget bị từ chối và ghi lỗi, không cắt ngầm. XGrammar0.2.9 dùng đúng schema gốc với matcher mới cho từng generation; strict validator và evidence matcher vẫn là authority. Không sửa JSON hỏng, retry để chọn kết quả đẹp hơn hoặc fallback sang baseline để nhận đạt.

OCR profile4/artifact2 `canonical-x2-pad10-numeric-bilingual.v1`, detector PP-OCRv5 và Tesseract vie/eng pin sáu file. Bản bilingual chỉ xét lại crop số/ASCII theo rule đã version; không dùng gold để chọn kết quả. Historical profiles/artefact v1 giữ nguyên. Candidate release recipe chọn artifact2 tường minh, không tự downcast khi consumer không hỗ trợ.

Config file SHA-256 `e2f9b16461158294c930590702d82e0d083f105c0e5bd0da4ff9c7cb45f46c6a`; release manifest `b513e975176c1539f1c4cb2749967e83a66fdb13b9cccfb5bbaaca69ec3b52d7`; run manifest `bdb576b2d7a40d8aaebf7cd046fac455d2c17b56e7ea7e16329508d2248ff772`. Các nhãn kế hoạch cũ trong config được giữ nguyên bytes để tái lập; đo thực tế lấy từ run manifest/runtime/reports, không suy từ các trường proposed/not_run lịch sử.

## Chất lượng và giới hạn

| Chỉ số | Receipt | Invoice | Ngưỡng mỗi loại |
|---|---|---|---|
| JSON gốc đúng schema | 99.25% (397/400); đạt | 99.50% (398/400); đạt | 98% |
| Trường scalar hiện diện | 77.99% (953/1222); chưa đạt | 78.86% (1694/2148); chưa đạt | 85% |
| Tổng tiền | 99.00% (297/300); đạt | 92.67% (278/300); chưa đạt | 95% |
| Ô bảng đã ghép | 83.56% (493/590); chưa đạt | 87.54% (1742/1990); đạt | 85% |
| Dòng đúng đủ năm ô | 2.07% (57/2760); chưa đạt | 6.74% (186/2760); chưa đạt | 75% |

Xem [final report](v1-final-report.md) và [dev report](v1-development-report.md) để biết phương pháp, các phương án B0/M0/M1, supports và exclusions. Không đổi ngưỡng, bỏ mẫu lỗi hoặc chọn lại checkpoint từ kết quả final. Các biến thể cùng gốc có tương quan; 800 mẫu không phải 800 chứng từ độc lập. Kết quả chỉ áp dụng cho dữ liệu tổng hợp một trang trong phạm vi đã mô tả.

Độ đúng ô end-to-end, tính cả ô gold chưa được ghép, chỉ đạt 3,57% receipt và 12,62% invoice. Matched-cell có mẫu số điều kiện nhỏ hơn nhiều; chỉ số đó không thay thế chất lượng toàn bảng. Chưa xác định chắc nguyên nhân giảm mạnh là OCR, extraction hay matching; không quy kết chỉ từ số tổng hợp.

Không nhận nghiệm thu bbox final: đường xuất offline bỏ field metadata và canonical geometry context, khiến 30.970 trường được evaluator đánh dấu incompatible. Native viewer đã có kiểm riêng, nhưng không thay bằng chứng bbox trên toàn bộ final. Giữ nguyên báo cáo đầu tiên; sửa producer phải được kiểm bằng phiên bản/candidate tiếp theo.

Confidence/method giữ null khi chưa có calibration đủ support; OCR score không phải xác suất field đúng. [Chính sách confidence](v1-confidence-policy.md) ghi missing/false-fill/coverage; không báo ECE/Brier thiếu truth.

## Tài nguyên, giấy phép và tái lập

Đo trên RTX3060 12GB/Linux, Torch2.14.1+cu126/Transformers5.20.2/PEFT0.21.2; cold load final 8.59giây, peak VRAM process 4.43GiB. Tổng inference800 mẫu 6697.3giây; không phải thời gian HTTP end-to-end hoặc cam kết p95≤5giây. Chưa đo CPU-only/máy RAM16GB, không cam kết khả năng chạy trên các máy đó.

Base Qwen, detector publisher và tessdata_best khai Apache-2.0; [provenance giấy phép](v1-development-evidence/license-provenance.json) và LICENSE/notices đi cùng runtime kit. Font Arial thuộc môi trường nguồn, không đóng gói lại.

Runtime kit giữ base/tokenizer/OCR/adapter/config với hash từng file. Train/dev kit giữ nguồn/bundle/OCR/logs và checkpoint; final kit giữ custody/OCR/dự đoán/diagnostics. Các archive đều đã kiểm sau tải; không đưa weights, dataset, credential hoặc runtime storage vào Git. Runtime kit có optimizer summary, không đủ optimizer/RNG state để hứa exact training resume.

Java chịu trách nhiệm DB/revision/approve/export; Python chỉ private compute và attempt artifacts. Human review vẫn cần trước sử dụng kết quả nghiệp vụ. Hạn chế hoặc lỗi final phải được ghi nhận; không dùng chỉnh tay trên UI để nâng điểm model.
