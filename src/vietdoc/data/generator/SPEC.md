# SPEC — src/vietdoc/data/generator

## Purpose và owner

Sinh fake documents và gold Owner: Data.

## Đặt gì ở đây?

values/render/templates: render image/PDF/transcript/regions từ cùng gold object và seed/version.

`handoff.py`: pack/verify existing D1 bytes thành ZIP cùng inventory/checksums,
relocated semantic verification; không inference hoặc render lại. Full20 là mặc
định; tiny explicit chỉ receipt-03/invoice-04. Binary bundles ở ignored artifacts,
safe inventories ở datasets/manifests; không commit toàn bộ assets.

`holdout_source.py` và `holdout_rendering.py` tạo bốn bố cục vật lý riêng cho
receipt/invoice. Kế hoạch, seed, font, vocabulary và source hashes được pin trước
khi sinh; phép verify tái tạo bytes từ kế hoạch thay vì tin vào gold đã gửi.
Rehearsal dùng split dev; holdout dùng final và chỉ nằm ở phía custodian. Sinh
hoặc kiểm dữ liệu không cấp quyền mở final, train hay nghiệm thu model.

Mặc định `layout_revision=1` giữ h01/h02 và vị trí pixel cũ. Revision 2 được chọn
tường minh trong catalog/build/render/verify, tạo h03/h04 cho mỗi loại: metadata
ở rail phải hoặc hai panel phía trên, cùng thứ tự cột khác. Giữ cỡ chữ 18, khổ
trang, vocabulary, số dòng và augmentation; không tăng cỡ chữ hoặc đổi mẫu để
làm nhẹ bài kiểm định. Revision được pin trong plan/template/source version;
verify từ chối hạ revision hoặc dùng source hash cũ làm bằng chứng cho source mới.
Fixture renderer/custody không được đưa vào OCR/model trước khi đóng băng
candidate và protocol. Final thật chỉ sinh một lần sau freeze với seed/membership
đã ghi; source QA không cấp quyền mở final.

## Ranh giới và dữ liệu

Không OCR predictions làm gold/real PII; không nhãn bị clip nhưng coi visible. Scope chung: receipt/invoice tiếng Việt, chữ in một trang; prediction/revision bất biến, human approve trước export. File đích chưa có logic là task cần implement, không tự thêm fake implementation.

## Workflow và kết quả cần kiểm

1. Nhận một task nhỏ có input/version/output/acceptance từ Lead; xem [doc vai trò](../../../../docs/team/data-engineer.md) khi cần task chi tiết.
2. Sửa đúng vùng này, báo affected consumer nếu contract/config/version đổi; không tự nhận phần module khác.
3. D1/D2: field/row/image QA, Unicode, reproducibility và schema.
4. Ghi commands/checks/output thật và limitations, peer review trước Lead duyệt; [Git Flow](../../../../docs/git-flow.md), không direct push main/develop.

## Folder liên quan

[Folder cha](../SPEC.md). [Scope](../../../../specs/scope.md).
- [templates](templates/SPEC.md)

SPEC.md là hướng dẫn local, không chứng minh app/model/CI đang chạy. .git/verification tooling/caches và immutable design snapshot không phải folders để team viết application code.


`recipe_revision=2` dùng cho physical layout revision2/3 và được pin trong
manifest plan. Quy tắc này đã được chủ repo nhận cho R2 trước inference; không
được thay recipe hoặc assets của bộ final đã khóa.
Mặc định recipe1 giữ nguyên crop180 và bytes ảnh cũ. Recipe2 giữ crop180 cho
chứng từ có dòng hàng; chứng từ0dòng cap top tại min scalar bboxY-2 để không xóa
mọi giá trị khác biệt rồi tạo ảnh giống hệt nhau. Không padding/noise/đổi seed để
qua guard. Build và custody replay tự tính lại từ clean geometry; từ chối geometry
thiếu/sai hoặc recipe lạ. Các asset clean/mild/unreadable không đổi. Thay crop có
thể đổi status/denominator; phải công khai old/new hashes và báo riêng slice0dòng,
không gọi bộ sửa là benchmark bất biến. Không tự mở final hoặc cấp nghiệm thu.

Layout revision3 thêm h05/h06 của receipt/invoice: metadata lưới hai cột với
tổng ở footer, hoặc metadata banner với tổng ở rail trái và bảng bên phải.
Plan/template version phân biệt rõ với h01–h04; wire format vẫn là
`vietdoc.holdout-source.v2`. Không đổi vocabulary, seed/value policy, biến thể
hay ngưỡng chất lượng để làm bộ mới dễ hơn. Unit/rehearsal fixtures và kiểm
capacity/geometry không phải final population hoặc bằng chứng model đạt.

## Holdout layout revision4
Revision4 tạo h07/h08 cho mỗi loại: panel metadata giữa/trên và totals footer hai cột; hoặc metadata footer ba cột, totals rail trái và bảng phía trên bên phải. Font18/page/vocabulary/row strata/variants/recipe2 giữ nguyên; revisions1-3 không đổi cách render. Khác luồng bố cục và thứ tự cột, không chỉ đổi tên family. Không dùng fixture bố cục mới để tune/OCR/model trước freeze candidate.
Custody revision4 bắt buộc chín ledger đã pin: tám ledger R3 cộng ledger của final R3 đã mở. Giữ nguyên bộ ledger/protocol lịch sử để replay các lượt cũ; thiếu/thay ledger mới bị từ chối. QA tiny fixtures không phải final membership, quyền mở final hoặc chứng minh model đạt. Final200gốc chỉ sinh một lần sau candidate+protocol freeze; không reroll/drop hoặc đổi ngưỡng sau khi xem điểm.
