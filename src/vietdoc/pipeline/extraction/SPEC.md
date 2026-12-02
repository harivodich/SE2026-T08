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

1. Nhận một task nhỏ có input/version/output/acceptance từ Lead; xem [doc vai trò](../../../../docs/team/ai-2-extraction.md) khi cần task chi tiết.
2. Sửa đúng vùng này, báo affected consumer nếu contract/config/version đổi; không tự nhận phần module khác.
3. M2/M3/M4: schema/missing/table/false-fill/B0-M0-M1 reports.
4. Ghi commands/checks/output thật và limitations, peer review trước Lead duyệt; [Git Flow](../../../../docs/git-flow.md), không direct push main/develop.

## Folder liên quan

[Folder cha](../SPEC.md). [Scope](../../../../specs/scope.md).
- [prompts](prompts/SPEC.md)

SPEC.md là hướng dẫn local, không chứng minh app/model/CI đang chạy. .git/verification tooling/caches và immutable design snapshot không phải folders để team viết application code.
