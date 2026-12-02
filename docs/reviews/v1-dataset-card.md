# Bộ dữ liệu và kiểm soát đánh giá V1

## Vòng R5 — final đã chấm, đạt 10/10 ngưỡng

R5 gồm200 gốc/800 biến thể, bốn họ receipt/invoice-h07/h08 mới, mỗi họ50 gốc;
chín exposure ledger được kiểm trước inference. Layout revision4/value revision2
đã chốt trước membership; không tái dùng hai gốc R4 bị trùng hoặc chỉ đổi tên/hash.
Giữ GLOBAL seed nhưng namespace R5 mới tạo per-base seeds/values mới; không nói
R4 vàR5 có cùng values. Miền giá/ngày synthetic mới áp dụng toàn bộ quần thể,
được công bố rõ trong [báo cáo R5](v1-final-r5-report.md) và [kế hoạch trước sinh](v1-final-r4-preflight-and-r5-plan.md).

Bộ chấm giữ đủ 800 records/200 baseclusters, mọi lỗi/missing/obscured và mẫu số;
không train/tune trên R5. [Ledger R5](../../datasets/manifests/v1-final-r5-exposure-20261203.json)
loại bộ đã mở này khỏi final độc lập tương lai. [Manifest đã pin](v1-acceptance/r5/final_manifest.json)
và [custody](v1-acceptance/r5/custody.json) kiểm được membership/sourcechain;
raw ảnh/gold/labels/transcript vẫn giữ ngoài Git. Synthetic PASS không là
nghiệm thu hóa đơn thật hoặc permission deploy. Các vòng lịch sử dưới đây giữ nguyên.

## Vòng R3 — final đã chấm, chỉ dùng DEV cho candidate tiếp theo

Candidate source28 đã khóa trước membership. Nguồn mới gồm 200 chứng từ gốc,
800 biến thể từ bốn bố cục receipt-h05/h06, invoice-h05/h06; mỗi họ 50 gốc,
giữ các tầng 0/1/3/12/30 dòng. Layout revision3, crop recipe revision2, seed
được ghi trước lần sinh duy nhất. Tám exposure ledger cố định bao gồm các final
đã mở và DEV H03/H04; không dùng lại chúng làm kiểm định độc lập.

Manifest `ca5c3eb28f3ff5b9e4d46e49bdf210031665e6afb6221e7e6ad7f33dcec719ca`.
Source replay, archive, receiver mới và frozen controls đã được kiểm trước inference. Ảnh và metadata
được chuyển riêng cho runtime; gold/labels/transcript/PDF giữ ở máy chấm gốc.
**R3 đạt 8/10 ngưỡng, chưa đạt V1**; xem [báo cáo](v1-final-r3-report.md). Bộ này đã mở: thêm [ledger R3](../../datasets/manifests/v1-final-r3-exposure-20261202.json) vào các lần chọn final tương lai; giữ nguyên tám ledger trong protocol lịch sử. Không suy nghiệm thu từ QA/CI.

## Vòng R2 — final đã chấm, chỉ dùng phát triển cho candidate tiếp theo

Bộ h01/h02 và các số liệu lịch sử bên dưới đã được mở; chỉ dùng làm DEV cho vòng
R2, không còn là kiểm định độc lập của candidate mới. Bộ final R2 dùng 200 chứng
từ gốc mới, 800 biến thể và bốn bố cục khác: receipt-h03/h04, invoice-h03/h04,
mỗi bố cục 50 gốc. H03 đặt metadata ở dải bên phải, tổng tiền ở khung dưới phải;
H04 dùng hai khung metadata phía trên và tổng tiền ở khung trên phải. Thứ tự
cột cũng thay đổi. Mỗi loại có 100 gốc/400 biến thể; mỗi mức 0/1/3/12/30 dòng
có 40 gốc. Các biến thể cùng gốc không phải quan sát độc lập.

Candidate model đã khóa trước membership. Trước inference, chủ repo duyệt recipe
revision 2 cho đúng 40 crop không có dòng hàng, giữ nguyên gốc và seed: 240 file
tài sản thay đổi, mọi tài sản khác giữ bytes. Số scalar hiện diện ở nhóm này tăng
từ 147 lên 237; phải báo riêng thay đổi điều kiện crop, không gọi benchmark bất
biến. Bộ R2 có clean 200, bounded 240, content-loss 160, unreadable 200. Gold và
trạng thái nhãn tiếp tục được dựng từ payload/geometry nguồn, không từ OCR/model.

QA đã dựng lại nguồn và kiểm đủ nguồn, archive, thư mục nhận mới; tiếp tục kiểm
frozen controls trong môi trường renderer/font gốc trước khi chuyển Linux.
Sáu exposure ledgers bao gồm cả dữ liệu đã mở của các vòng trước. Không tái dùng
bố cục/gốc đã lộ, không bỏ mẫu hoặc đổi seed để vượt kiểm trùng. Ngoại lệ gold
rỗng chỉ nhận sau replay biến thể từ clean đã kiểm; trùng ảnh/nội dung/nguồn
thật vẫn bị từ chối. Manifest, transfer, protocol và controls lần lượt:

- Manifest: `8e64f31b9df94c90cd6c850026ba6cbe4e98e2633ddfbe0c1e8f59b94859188a`.
- Transfer: `3999bc7dba22953417967742c1cf8c1f97c1b664f36001611c307dd3984d22dd`.
- Protocol: `3ea3962e3b798b5310faf5e7906a62eb2b0da10f11867dcb299d12f164eaf2ee`.
- Controls: `6dbaf8ccdc0805a045507835712692d4582e4cdbf7fc4368e3ce573cc2e507c5`.

OCR/model R2 đã hoàn tất một lượt và được chấm lại từ dự đoán lưu trên môi
trường nguồn: **đạt 8/10 ngưỡng, chưa đạt nghiệm thu V1**. Xem [báo cáo R2](v1-final-r2-report.md). Không suy chất lượng từ QA hoặc CI. [Final đầu](v1-final-report.md)
thất bại 4/10 giữ nguyên; báo cáo R2 phải riêng, không ghi đè kết quả lịch sử.

Bộ R2 đã được mở/chấm; không còn là untouched final cho một candidate được sửa từ kết quả này. [Exposure ledger](../../datasets/manifests/v1-final-r2-exposure-20261202.json) giữ đủ 800 identities/hashes. Một cohort tương lai phải nạp thêm ledger này cùng các ledger lịch sử; giữ nguyên bộ sáu ledger trong protocol R2 để replay lịch sử, không thay bằng chính ledger của cohort đang chấm.

## Dữ liệu và quy trình của final đầu — lưu lịch sử

Phạm vi: chứng từ tiếng Việt tổng hợp, một trang, chữ in, gồm receipt và invoice. Các ảnh là dữ liệu hư cấu, không phải hóa đơn giao dịch thật. Bộ này kiểm tra pipeline trong phạm vi đã khai báo; không đại diện cho mọi hóa đơn ngoài thực tế, ảnh viết tay hoặc chứng từ nhiều trang.

## Nguồn và nhãn

Payload nguồn được sinh trước khi render; gold, trạng thái nhãn, vùng chữ và transcript được tạo từ nguồn này. OCR và dự đoán model không được dùng làm gold. Tiền và số lượng giữ dạng chuỗi decimal; `present`, `absent`, `obscured`, `unlabeled` được phân biệt. Vùng bị che/cắt không được suy ra thành gold quan sát được.

Source renderer có phiên bản `vietdoc.holdout-source.v1`; bố cục được triển khai tại `src/vietdoc/data/generator/holdout_rendering.py`. Kiểm tra nguồn dựng lại toàn bộ kế hoạch và đối chiếu manifest/bytes, không chỉ so dữ liệu với chính bản gold đi kèm.

## Phân chia và mức độc lập

Train mở rộng có 200 chứng từ gốc/400 mẫu `clean` và `mild`, dùng một lượt 400 optimizer updates. Bộ dev dùng để chọn candidate có 80 mẫu; B0/M0/M1 dùng cùng membership, OCR và evaluator. Xem [báo cáo dev](v1-development-report.md) để biết số đo và giới hạn.

Final mới gồm **200 chứng từ gốc, 800 mẫu**, cân bằng 100 gốc/400 mẫu cho mỗi loại. Có bốn family mới, mỗi family 50 gốc:

| Family | Loại | Bố cục chính |
|---|---|---|
| receipt-h01 | receipt | Thông tin bên trái, tổng tiền ở khung bên |
| receipt-h02 | receipt | Thông tin và tổng tiền ở cuối trang |
| invoice-h01 | invoice | Thông tin bên trái, tổng tiền ở khung bên |
| invoice-h02 | invoice | Thông tin cuối trang, tổng tiền ở dải đầu trang |

Mỗi gốc có bốn biến thể `clean`, `mild`, `crop`, `unreadable`, giữ cùng split và nhóm nguồn. Các biến thể **không phải 800 chứng từ độc lập**. Có 40 gốc ở mỗi mức 0, 1, 3, 12 và 30 dòng hàng. Phân bố quality toàn bộ 800 mẫu: clean 200, bounded 250, content-loss 150, unreadable 200. Quality không đồng nghĩa tên biến thể: một lượt crop có thể còn nguyên nội dung hoặc mất nội dung tùy bố cục.

Bốn exposure ledgers được pin, gồm các nguồn D12/D22/fixture và pilot đã lộ. Kiểm tra chặn reuse hash/source/base/family/group kể cả alias ID; kế hoạch bố cục mới và QA hình học được kiểm riêng. Mức độc lập này là độc lập với các nguồn tổng hợp đã dùng; chưa chứng minh khả năng khái quát sang nhà cung cấp hóa đơn thật.

## Custody và lần mở final

Final được đóng gói riêng và kiểm từ fresh root trước khi inference. Quy mô, năm metric theo từng loại, candidate, checkpoint, OCR, source và evaluator được đóng băng trước lần chạy. Attribution ghi đúng controller thực hiện theo quyền của chủ repository; không tạo chữ ký của người chưa thực hiện review.

Manifest SHA-256: `0ffe9e794f3ef04824c00876c2685b7221ac7a3657930984d42064b48c9cccac`.

Transfer SHA-256: `3224caf1569966ac2f7a3e76b110a52e258d3205b48fa745f134eea679899e93`.

Protocol SHA-256: `9cea85f732942eff26bb24617c56457ce59200ac2ef2796f898f394e8f1dadb1`.

Controls SHA-256: `eb4d0b3f8db818f553a9a91fa0898d1f7c9742a3191ee8094a2124b8e7f4fdfb`.

Sau khi mở final không đổi checkpoint, prompt, OCR, matching, membership hoặc ngưỡng để làm kết quả đạt. Các lỗi vận hành trước model load được lưu riêng; lần inference đầu tiên thực sự sinh đủ 800 dự đoán được giữ nguyên để chấm. Kết quả chất lượng phải đọc từ báo cáo final, không suy từ custody hoặc dev.

## Tái lập và quyền truy cập

Gói `VietDoc-V1-frozen-final-replay.tar.gz` giữ archive custody gốc, toàn bộ native OCR, dự đoán/diagnostics và metadata đóng băng. Có 8.089 payload files, đã kiểm hash từng file sau tải về; archive SHA-256 `e76f0341ab8377c7f43487409f47ec4a954317b0c666ae0f41a5a0a5428abdfa`. File dữ liệu/ảnh/gold và weights nằm ngoài Git; repository chỉ giữ tooling, metadata và báo cáo phù hợp.

Exact-byte source replay dùng môi trường gốc Windows/Python 3.13.15/Pillow 12.0.0/jsonschema 4.26.0 cùng font Arial SHA-256 `edfbd22a3d088fc2f5d7c79b8c9c732df6dc878a60f0a80be0f92a3c7a634404`. Font hệ điều hành không được đóng gói lại. Linux chạy OCR/inference trên đúng ảnh đã pin; không nhận font mặc định Linux là thay thế cho exact-byte source replay. Các giới hạn native renderer khác môi trường được báo lỗi, không bỏ kiểm tra để lấy điểm.

Lần chấm final dùng lại nguyên các dự đoán đã lưu, chạy validator trong đúng môi trường render gốc. Không chạy lại model hoặc sửa gold để giải quyết khác biệt môi trường. Muốn tiếp tục tune sau khi đọc kết quả final phải công bố contamination và chuẩn bị protocol/test mới; không dùng lại final này làm kiểm định độc lập.
