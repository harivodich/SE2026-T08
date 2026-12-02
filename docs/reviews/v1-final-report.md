# Kết quả final V1

**CHƯA ĐẠT (4/10 ngưỡng final đạt).** Đây là kết quả đo candidate đã đóng băng, chưa phải quyết định merge vào main hoặc deploy. Phần mềm tích hợp chạy được không tự chứng minh model đạt chất lượng.

| Chỉ số | Receipt | Invoice | Ngưỡng mỗi loại |
|---|---|---|---|
| JSON gốc đúng schema | 99.25% (397/400); đạt | 99.50% (398/400); đạt | 98% |
| Trường scalar hiện diện | 77.99% (953/1222); chưa đạt | 78.86% (1694/2148); chưa đạt | 85% |
| Tổng tiền | 99.00% (297/300); đạt | 92.67% (278/300); chưa đạt | 95% |
| Ô bảng đã ghép | 83.56% (493/590); chưa đạt | 87.54% (1742/1990); đạt | 85% |
| Dòng đúng đủ năm ô | 2.07% (57/2760); chưa đạt | 6.74% (186/2760); chưa đạt | 75% |

## Bộ kiểm và cách chấm

Đủ 800 mẫu từ 200 chứng từ gốc/4 family mới; mỗi loại 100 gốc/400 mẫu. Mọi ID đều được giữ, không có prediction ngoài population. Gold/status và nguồn render được validator kiểm lại bằng môi trường gốc. [Thẻ dữ liệu](v1-dataset-card.md) ghi counts, nguồn và giới hạn độc lập.

Scalar chỉ chấm nhãn present; absent/obscured/unlabeled và false-fill được báo riêng. Tổng tiền có mẫu số riêng theo nhãn present. Ô đã ghép cần đọc cùng ô end-to-end và unmatched; exact row cần đúng đủ năm ô và giữ dòng gold chưa ghép trong mẫu số. [Báo cáo số đếm](v1-final-evidence/quality.json) giữ scalar, OCR, slices, accounting và exclusions; không công khai nội dung gold hoặc raw predictions. [Mười gate](v1-final-evidence/quality-gates.json) giữ tử số, mẫu số, support và ngưỡng.

Matched-cell là chỉ số có điều kiện. Trên toàn bộ ô gold có nhãn, end-to-end cell accuracy chỉ đạt **3,57% (493/13.800) receipt** và **12,62% (1.742/13.800) invoice**. Phần lớn ô chưa có ô dự đoán được ghép; không thể dùng matched-cell 87,54% của invoice để nói toàn bảng đạt 87,54%.

Có 795 dự đoán thành công và 5 thất bại; tất cả vẫn nằm trong phép chấm. False-fill trên các nhãn scalar absent bằng 0 cho cả hai loại, nhưng điều đó không bù cho trường present sai hoặc thiếu.

**Giới hạn evidence offline:** cả 30.970 trường gold có vùng được báo `incompatible_fields`. Producer `infer_method` hiện chỉ xuất payload/OCR text, bỏ metadata từ `verify` và không xuất canonical-page/geometry convention mà evaluator yêu cầu. Vì vậy không dùng số coverage/IoU trong artifact này để kết luận model không tạo được bbox hoặc đã đạt chất lượng bbox. Đây là thiếu sót của đường xuất offline, tách khỏi kết quả năm metric payload phía trên và khỏi nghiệm thu native viewer. Báo cáo gốc được giữ nguyên, không sửa lại điểm evidence sau khi đã mở final.

## Tính toàn vẹn và vận hành

Chỉ một lượt Qwen thực sự sinh 800 dự đoán; prediction SHA-256 `bc3a5b356beaefa4e88b92d1b8dc031a066e1b46f74df7178326c62e15ade103`. Log generation có SHA-256 `e75addea17fe636bc5b85a0e23f533c0b9d6a5f3f52ef4a064d2cf9ac9925557`. OCR companion theo schema riêng có SHA-256 `e4760f40a36ff8f70a0b35c010f7c27fa965a7783409cfbdabb7b728989b19df`, được tạo bằng serializer hiện có từ đúng 800 đầu vào native đã kiểm hash. Hai loại artifact được phân biệt; không đổi nhãn log generation thành OCR companion. Các lần lỗi operator trước model load được giữ trong gói replay, không tính thành lượt inference đạt.

Sau inference, scorer Linux từ chối font khác nguồn gốc. Chấm lại nguyên dự đoán trên Windows với đúng Arial và phiên bản/native renderer gốc; source, model, gold, protocol và ngưỡng giữ nguyên. Full report nguyên gốc có SHA-256 `108ffe0d85d14b0585d108149709921812c9b3d97d0d374e5601bed5a8921220`; JSON đưa vào repository là bản metadata/tổng hợp có nguồn dẫn rõ, không giả là toàn bộ raw report.

Không đổi ngưỡng, bỏ mẫu lỗi hoặc chọn lại checkpoint từ kết quả final. Các biến thể cùng gốc có tương quan; 800 mẫu không phải 800 chứng từ độc lập. Kết quả chỉ áp dụng cho dữ liệu tổng hợp một trang trong phạm vi đã mô tả.

Native Java/PostgreSQL/OCR/Qwen thật đã đạt với receipt/invoice, bảy browser checks, restart/replay và restore. Những kiểm tra tích hợp này được nghiệm thu riêng, không dùng thay số đo final. Báo cáo [dev B0/M0/M1](v1-development-report.md) chỉ dùng dev để chọn candidate, không trộn điểm dev vào headline final.

Nếu chưa đạt, release gate phải tiếp tục chặn V1; muốn tune sau khi đọc final phải khai báo contamination và chuẩn bị protocol/test mới. Không đánh dấu các Issue model-quality/release là Done chỉ vì báo cáo đã được tạo.
