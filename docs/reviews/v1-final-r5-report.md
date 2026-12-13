# Final R5 — đạt các ngưỡng nghiệm thu V1

Candidate `v1-r4-observed-header-dev`, source31/commit `c3f95a0`, đạt **10/10 ngưỡng**
đã chốt trước khi mở final. Chuỗi bằng chứng source, candidate, JAR, native/browser,
policy, custody, toàn bộ membership và số đếm cũng đã qua bộ kiểm release thực tế.
Đây là kết quả nghiệm thu tự động để chủ repo review; chưa merge `develop`/`main`
hoặc deploy. [Acceptance index](v1-acceptance/index-r5.json),
[kết quả kiểm packet](v1-acceptance/r5/acceptance-check.json) và
[mười gate gốc](v1-acceptance/r5/quality-gates.json).

| Chỉ số | Receipt | Invoice | Ngưỡng mỗi loại |
|---|---|---|---|
| JSON gốc đúng schema | 100.00% (400/400) | 100.00% (400/400) | 98% |
| Scalar hiện diện | 100.00% (1155/1155) | 100.00% (2187/2187) | 85% |
| Tổng tiền | 100.00% (260/260) | 100.00% (300/300) | 95% |
| Ô bảng đã ghép | 97.33% (12336/12675) | 94.76% (12347/13030) | 85% |
| Dòng đúng đủ năm ô | 83.99% (2318/2760) | 81.01% (2236/2760) | 75% |

## Mẫu số và lỗi còn lại

Toàn bộ800 prediction records đều có outcome `ok`, không có ID lạ; không loại
mẫu hoặc lỗi khỏi báo cáo. `ok` là trạng thái thực thi, không phải mọi giá trị đều đúng.
Ô bảng đã ghép là độ chính xác có điều kiện: receipt còn1125 ô present chưa ghép,
invoice còn770. Trên toàn bộ13800 ô present của mỗi loại, e2 e-cell lần lượt
12336/13800 =89,39% và12347/13800 =89,47%; đây là metric bổ sung, không thay ngưỡng
đã chốt. Exact-row giữ đầy đủ 2760 dòng có năm ô present ở mỗi loại, gồm cả dòng
thiếu/sai: receipt 442 vàinvoice 524 dòng chưa đúng đủ năm ô.

Mỗi loại có920 dòng partial và 4600 ô obscured được báo riêng theo trạng thái
nhãn đã khóa; không chuyển chúng thành gold null hoặc bỏ chứng từ khỏi tập.
Bảng gốc có 70 matching ambiguities trên cả hai loại. Báo cáo đầy đủ giữ 34529
bản ghi lỗi/loại trừ; số bản ghi này không phải số chứng từ lỗi độc lập.
Người dùng phải kiểm giá trị và acknowledge cảnh báo trước duyệt; confidence
vẫn null/flags, không báo ECE/Brier hoặc xác suất đúng từ OCR score.

## Nguồn và tính độc lập

200 chứng từ gốc mới,100 receipt/100 invoice; bốn họ vật lýreceipt-h07/h08 và
invoice-h07/h08,50 gốc mỗi họ. 800 biến thể clean/mild/crop/unreadable có tương
quan trong cùng gốc; không gọi800 quan sát độc lập. Mỗi tầng0/1/3/12/30 dòng có40 gốc.
Candidate/config/model/OCR/evaluator và chính sách đã khóa trước membership.
Chín exposure ledger được kiểm; không có collision waiver hoặc thay mẫu theo kết quả.

[R4 bị từ chối trước model và kế hoạch R5](v1-final-r4-preflight-and-r5-plan.md)
được giữ nguyên. R5 là quần thể mới theo dataset namespace mới dưới cùng GLOBAL
seed, không tuyên bố giữ per-base values/seed của R4. Value revision2 áp dụng
trước khi sinh cho toàn bộ quần thể: ngày synthetic trong2027, đơn giá dạng
`1000*k + 500`, quantities/vocabulary/missingness giữ các lượt lấy mẫu của
namespace R5. Miền synthetic mới được công bố, không chỉ đổi metadata/hash và
không chứng minh khái quát trên hóa đơn thực tế. Arial/Pillow/source renderer
gốc được giữ, không hạ font, reroll seed hoặc đổi ngưỡng để qua kiểm.

Bộ R5 đã mở và chấm; [ledger800 identities/hashes](../../datasets/manifests/v1-final-r5-exposure-20261203.json)
phải dùng để loại nguồn này khỏi các final độc lập tương lai. Không đưa R5 vào train.
Các kết quả [final đầu4/10](v1-final-report.md), [R2 8/10](v1-final-r2-report.md),
[R3 8/10](v1-final-r3-report.md) vàR4 invalid-unopened đều giữ nguyên.

## Tái lập và chuỗi bằng chứng

Một lượt native OCR+M1 đủ 800 mẫu mất9246,426 giây. Dự đoán và diagnostics được
lưu bất biến; scorer trên môi trường nguồn Windows/Python3.13.15/Pillow12.0.0/
Arial mất3083,644 giây. Không chạy lại model, đổi source, gold, membership hoặc
ngưỡng khi chấm. [Báo cáo tổng hợp](v1-acceptance/r5/quality.json) giữ đúng số đếm,
IDs và các metric cần cho release; nguyên bản private có SHA dưới đây.
Projection công khai loại văn bản/gold/predictions từng chứng từ, không tái dựng số đo.

- Prediction: `1af3aa69dedd80885abb0e5d2c3ec6eed973992706c3a0664b6363b1279fcc0a`.
- Diagnostics: `7a9fddfc864e5384de31bf9318295f2c4ccb36e4af3a4ae0b718589e3251611a`.
- Báo cáo đầy đủ: `4a40cb976aa223a4d06afc20ae0f5ceeeac30dc8d7d98f3b37146f990aa26ab6`.
- Protocol: `245a473360e75dae07e565324db6c51a89cdc4cd1e3f2b0c5abe424d2f4be82c`.
- Controls: `a82734087652c91d3b548d2d574a13fd104ea7f34242cea94844914fef4f3d2c`.
- Source archive: `e8848032c2384c8361692f56c59f72265e34f7911fd499731619d1ebc2eec367`.

Ảnh/gold/weights/raw outputs không nằm trong Git. Replay private đã kiểm mọi
member/hash;5601 payload bằng chứng native cho800 mẫu được export và xác minh,
[kèm receipt](v1-acceptance/r5/native-observation-preservation.json). Host chưa xóa.
[Bàn giao runtime source31](v1-runtime-handoff.md) chỉ dùng đúng base/overlay đã pin.

## Ứng dụng, CI và giới hạn phát hành

Native source31 đã đạt Java→PostgreSQL→OCR/Qwen, bảy bước browser mỗi loại,
restart/replay, backup/restore và JAR cũ đọc2 documents đã restore. Docker source31
build/import/dependency smoke và cleanup riêng đạt. CI commitc3 f95 a0 có16 checks
đạt,2 checks bỏ qua theo policy development PR; main release gate vẫn riêng.
Các bằng chứng này được dùng lại theo source/config/data hash còn nguyên,
không chạy lại chỉ vì cập nhật báo cáo.

Full-model/GPU container, CPU/RAM16 GB và p95 toàn pipeline ≤5 giây chưa được
nghiệm thu; không suy các khả năng này từ Docker import hoặc số điểm synthetic.
Release main và bảo toàn lịch sử trên main còn cần chủ repo merge bằng
Create a merge commit, sau đó kiểm CI/clone đúng main mới. Không gọi các bước đó
đã hoàn tất từ acceptance packet hiện tại.
