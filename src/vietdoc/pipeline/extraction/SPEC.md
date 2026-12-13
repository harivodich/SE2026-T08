# SPEC — src/vietdoc/pipeline/extraction

## Purpose và owner

Field/table extraction Owner: AI-2; AI-1/Backend consumer.

## Đặt gì ở đây?

Rules/model ports/adapters và versioned prompts; type/image/OCR context → payload/raw/issues.

## Ranh giới và dữ liệu

Không hard-code sample JSON, runtime UUIDs, DB writes hoặc tự fill fields nguồn không ghi. Scope chung: receipt/invoice tiếng Việt, chữ in một trang; prediction/revision bất biến, human approve trước export. File đích chưa có logic là task cần implement, không tự thêm fake implementation.

Qwen source policy v2: khi toàn bộ tiêu đề bảng không còn quan sát được, model
được dự đoán vai trò cột theo quyết định của chủ repo ngày 01/12/2026. Giá trị
phải khớp OCR và cùng hàng hình học; cần ít nhất hai ô số nguồn riêng biệt để
định vị hàng. Không dùng một ô nguồn hai lần hoặc giữa hai hàng prediction.
Không suy ra giá trị từ phép tính, sửa chữ theo gold hay bịa tọa độ/confidence.
Nếu giá trị có nhiều nguồn tương đương, giữ giá trị với `SOURCE_AMBIGUOUS`, không
gán một bbox tùy ý. Bảng có tiêu đề hoặc layout mơ hồ vẫn áp guard theo cột cũ.

Các hàng dùng vai trò model phải có `COLUMN_ROLE_INFERRED` và issue warning
`COLUMN_ROLES_INFERRED`. Java yêu cầu xác nhận đã đối chiếu và acknowledge warning
trước approve; không tự duyệt. B0 không có fallback suy luận vai trò. Thay đổi này
không hạ ngưỡng chất lượng hay sửa kết quả final đã mở.

Scalar Qwen giữ quy tắc v4 trong policy mới `schema-canonical-header-ocr-recovery.v5`: chỉ sau khi raw
model đã qua parse/schema, scalar null hoặc không khớp nguồn mới có thể lấy lại
giá trị từ đúng một nhãn có giá trị ngay trong cùng block OCR. Chuẩn hóa bằng
`vi-VND.v2`; giữ nguyên cách viết decimal của giá trị model đã được nguồn hỗ trợ.
Nhãn cạnh tranh, nhãn rời, giá trị không hợp lệ và nguồn không gắn được geometry
đều không được recovery. Không dùng số lân cận, phép tính hoặc gold để bù dữ liệu.

Recovery gắn bằng chứng của **toàn block thật**, không bịa bbox phần chuỗi giá trị;
`SOURCE_REGION_FULL_BLOCK` nêu rõ giới hạn này. `value_origin=prediction`, confidence
null, flag/issue `OCR_SCALAR_RECOVERED` và yêu cầu review giữ nguyên. Raw model bất
biến; `raw_candidates.scalar_recoveries` ghi nguồn và giá trị đã khôi phục. Không
coi output recovery là raw JSON generation. Quy tắc scalar không đổi khi thêm recovery bảng.

Recovery bảng v5 chỉ xét bảng có đủ năm vai trò header thực sự quan sát được,
không trùng/chồng cột, geometry hợp lệ. Ô phải nằm dưới toàn bộ header, cùng
hàng, tách ngang, không tái dùng block nguồn. Chỉ chuẩn hóa chuỗi OCR quan sát
được; không tính tiền, suy giá trị thiếu hoặc tạo bbox/confidence. Dòng partial
vẫn giữ ô đọc được, ô chưa có nguồn để null/unknown. Giữ giá trị model đã khớp
nguồn và cách viết decimal; ghép theo identity hàng nguồn, không zip theo index.
`raw_candidates.item_recoveries` giữ attribution nguồn; `OCR_TABLE_RECOVERED`
là flag/issue warning bắt buộc review trước approve. Raw model/schema metric
bất biến, không sửa raw JSON lỗi. B0 giữ API table_rows; parser hình học chung
phải dùng ranh giới header vật lý thay vì thứ tự OCR để chặn nội dung phía trên.
Đây là thay đổi serving có phiên bản; không biến final đã mở thành kiểm định mới.

## Workflow và kết quả cần kiểm

Policy `schema-receipt-layout-evidence.v6` giữ các guard v5 và thêm hai kiểm chứng
chỉ cho receipt, dùng cùng hàm ở compute và evaluator serving. Một block ngày–giờ
đầy đủ, duy nhất, nằm trước bảng và không có nhãn/context ngày khác chỉ hỗ trợ
cặp giá trị model đã khớp cả ngày lẫn giờ; không điền null hoặc sửa giá trị model.
Bind toàn block, giữ raw token và `SOURCE_REGION_FULL_BLOCK`; warning
`TRANSACTION_ROLE_INFERRED` yêu cầu xác nhận vai trò giao dịch.

Bảng có đúng ba header số `unit_price/quantity/line_total`, cùng band hình học
và tách cột, có thể hỗ trợ tên món ở dòng ngay phía trên band số kế tiếp. Giới
hạn gap theo chiều cao chữ, duy nhất một tên, ba ô số riêng biệt, tối đa 30 dòng;
không vượt footer, mượn ô hoặc chọn nguồn trùng. Chỉ kiểm các dòng model đã sinh;
ô không khớp nguồn (kể cả đơn vị model tự thêm) để null. Không tạo header mô tả
giả, không mở rộng recovery năm cột. `COLUMN_ROLES_INFERRED`/`COLUMN_ROLE_INFERRED`
bắt buộc review. Invoice và B0 giữ nguyên. Không tự chọn block đầu làm tên quán
hoặc nối các dòng địa chỉ chưa có liên kết ngữ nghĩa. Bằng chứng nghiệm thu V1
đã đóng băng vẫn mang phiên bản cũ; một ảnh chụp để debug không là benchmark mới.

`schema-receipt-merchant-evidence.v7` thêm receipt header không nhãn theo cụm đầy
đủ: một title duy nhất, 1–4 dòng có dấu hiệu địa chỉ, điện thoại, heading chứng từ,
metadata và bảng phía dưới. Thứ tự theo geometry, khoảng cách theo chiều cao chữ,
các dòng phải liên tục và có giao nhau theo trục ngang. Không chọn block đầu
đơn lẻ; header cạnh tranh, ngữ cảnh người mua/giao hàng, thiếu anchor, geometry
hoặc vùng không đọc được trong header đều từ chối. Nhãn merchant rõ ràng vẫn ưu
tiên và không được bypass bằng suy luận bố cục. Ngoại lệ scope: nhãn địa chỉ trống
trong form người mua chỉ bị loại khỏi scope merchant khi có duy nhất anchor
`buyer_name` gần trước nó, nằm sau heading/trước bảng và cùng cột; cả hai anchor
phải bind. Nhãn địa chỉ không rõ scope hoặc có value vẫn chặn header inference.

Từng dòng value và anchor phải bind thành công với đúng block ID. Địa chỉ giữ
toàn bộ các dòng bằng dấu cách, một vùng nguồn thật cho mỗi dòng; không tạo quad
bao ngoài. Có thể thay null/giá trị model gán nhầm bằng nguyên văn OCR, giữ raw
model và attribution ở `scalar_recoveries`. `MERCHANT_ROLE_INFERRED`, confidence
null và yêu cầu review vẫn bắt buộc cả khi model đã đoán đúng. Quy tắc này sửa
vai trò trường; không sửa chính tả địa danh hoặc suy ra tên merchant theo từ điển.

`schema-receipt-layout-evidence.v8` bổ sung adapter receipt bốn cột quan sát được
(description/quantity/unit_price/line_total), có thể có cột CK riêng bị loại khỏi
business payload. Không mở rộng parser B0/invoice hoặc bỏ guard năm cột hiện hữu.
Chỉ nhận một band header đầy đủ, role duy nhất; alias bỏ dấu chỉ dùng cho header
trong adapter này, không sửa chữ tên riêng. Cột unit không quan sát được giữ null.
Ô không normalize được giữ unknown; không tính số lượng hay số tiền để bù ô lỗi.

Adapter dùng hướng cạnh dài của nhiều quad, tính trong pixel có width/height thực,
đồng thuận ít nhất 75% trong 3 độ và độ nghiêng tối đa 15 độ. Góc không ổn định
không kích hoạt adapter. Projection chỉ dùng cho grouping trong layout bốn cột;
OCR gốc, ảnh, PreparedPage và mọi vùng evidence xuất ra giữ nguyên. Layout ba/năm
cột cũ giữ đường chạy cũ. Giới hạn 30 dòng, ownership duy nhất và binding theo
block ID vẫn bắt buộc; hình học không phân biệt được hàng thì không chọn ô.

Timestamp `Thời gian: HH.MM.SS - DD/MM/YYYY` phía trên bảng được giữ chỉ khi cặp
model đã khớp giá trị ngày–giờ hợp lệ, không có ngữ cảnh giao hàng/in/hạn hoặc
nguồn cạnh tranh. Header không có heading chứng từ cần model name khớp đúng một
block, địa chỉ Đc có giá trị, điện thoại, timestamp và bảng rõ phía dưới; buyer,
delivery, branch, duplicate title/address hoặc binding thiếu đều không suy luận.
Địa chỉ Đc chỉ được nhận trong header đã bind đủ các anchor, không tự gán mọi Đc
trên ảnh cho merchant. Có `MERCHANT_ROLE_INFERRED` và review bắt buộc.

Nhãn tổng tiền đứng riêng chỉ khôi phục bằng cột line_total, ownership hàng gần
nhất giữa các nhãn footer (gồm discount/tender/change), khoảng cách tách biệt và
binding cả label/value. Nhiều tổng chỉ được nhận khi tất cả khớp cùng giá trị và
có nguồn riêng; giữ tất cả vùng corroboration, không chọn ngẫu nhiên một box.
Tổng mâu thuẫn/không rõ/binding lỗi giữ null. Raw model luôn giữ riêng; thay đổi
có scalar/item recovery attribution và cảnh báo, không là dữ liệu người đã duyệt.

`schema-receipt-context-evidence.v9` giữ quy tắc v8 và cho phép mép các footprint
crop của bảng bốn cột chia sẻ nền. Vẫn cần tâm ở cột riêng, không tâm ô nào nằm
trong footprint theo trục ngang của ô khác; source ID/row ownership, binding,
header, ambiguity và review guard giữ nguyên. Bảng năm cột cũ vẫn yêu cầu quads
tách biệt hoàn toàn. Chỉ nới geometry của vùng quan sát bối cảnh, không suy ra
giá trị ô hay dùng arithmetic để chọn số.

`schema-invoice-header-evidence.v10` giữ cách xử lý receipt của v9. Với invoice,
năm ô tách biệt trên cùng dòng được xét khi tâm ô nằm dưới mép tiêu đề và
phần chạm mép tối đa 15% chiều cao nhỏ hơn giữa ô và tiêu đề thấp nhất.
Cần đủ năm tiêu đề riêng, các ô thẳng cột và ba cột số có định dạng hợp lệ.
Giá trị của mô hình vẫn phải khớp nội dung OCR. Không tự tạo dòng bị thiếu
từ các ô chạm mép. Nếu nhãn và giá trị nằm chung trong một khối duy nhất,
vùng nguồn có thể bao trọn khối với cờ `SOURCE_REGION_FULL_BLOCK`.
Không suy ra tọa độ riêng cho giá trị và không đổi độ tin cậy thành điểm số.

1. Nhận một task nhỏ có input/version/output/acceptance từ Lead; xem [doc vai trò](../../../../docs/team/ai-2-extraction.md) khi cần task chi tiết.
2. Sửa đúng vùng này, báo affected consumer nếu contract/config/version đổi; không tự nhận phần module khác.
3. M2/M3/M4: schema/missing/table/false-fill/B0-M0-M1 reports.
4. Ghi commands/checks/output thật và limitations, peer review trước Lead duyệt; [Git Flow](../../../../docs/git-flow.md), không direct push main/develop.

## Folder liên quan

[Folder cha](../SPEC.md). [Scope](../../../../specs/scope.md).
- [prompts](prompts/SPEC.md)

SPEC.md là hướng dẫn local, không chứng minh app/model/CI đang chạy. .git/verification tooling/caches và immutable design snapshot không phải folders để team viết application code.
