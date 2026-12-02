# VietDoc

Trích xuất và kiểm duyệt receipt/invoice tiếng Việt một trang: ảnh/PDF → OCR → extraction → validation → người dùng sửa/duyệt → JSON.

## Trạng thái và stack

Ứng dụng dùng Java 17/Spring Boot/Thymeleaf cho giao diện, phân quyền, revision, duyệt và xuất dữ liệu; PostgreSQL lưu business state và durable jobs. Python cung cấp OCR tiếng Việt và extraction riêng qua private HTTP compute. Model Qwen3-1.7 B nhận văn bản cùng vị trí từ OCR; không nhận ảnh trực tiếp. Data generator, training và evaluator chạy offline, tách khỏi business database.

Luồng native receipt/invoice, sửa/nhận candidate, lịch sử, duyệt/xuất, restart và backup/restore đã có bộ nghiệm thu thực thi. Kiểm thử ứng dụng và chất lượng model là hai cổng riêng: CI xanh hoặc chạy được demo không đồng nghĩa đạt final. Xem [CI/release gates](docs/cicd.md) và [chính sách confidence](docs/reviews/v1-confidence-policy.md). Kết quả dev và tài nguyên đo thực tế ở [báo cáo phát triển V1](docs/reviews/v1-development-report.md).

**Final R5 đạt 10/10 ngưỡng nghiệm thu V1** trên200 chứng từ gốc/800 biến thể synthetic độc lập với dữ liệu phát triển: schema/scalar/total100% ở cả hai loại; dòng đúng đủ5 ô đạt83,99%receipt/81,01%invoice. [Báo cáo R5](docs/reviews/v1-final-r5-report.md), [model card](docs/reviews/v1-model-card.md), [thẻ dữ liệu](docs/reviews/v1-dataset-card.md) và [acceptance packet](docs/reviews/v1-acceptance/index.json) giữ số đếm, nguồn và giới hạn. Owner review/merge cùng main release vẫn là bước riêng; chưa deploy.

Các final [đầu4/10](docs/reviews/v1-final-report.md), [R2 8/10](docs/reviews/v1-final-r2-report.md), [R3 8/10](docs/reviews/v1-final-r3-report.md) và[R4 invalid-unopened](docs/reviews/v1-final-r4-preflight-and-r5-plan.md) giữ nguyên. Điểm synthetic không chứng minh mọi hóa đơn thực tế đều đúng. Confidence vẫn null/flags, bắt buộc kiểm trước duyệt; CPU16 GB/GPUcontainer/p95 toànpipeline ≤5 giây chưa nghiệm thu.

UI Thymeleaf được người dùng chọn. Chi tiết job/transport/persistence được đề xuất trong [ADR-0009](docs/adr/0009-java-python-thymeleaf.md), cần Lead duyệt; không đổi Proposed thành Accepted vì đã có docs.

## Mở đúng hướng dẫn

| Cần làm | Đọc |
|---|---|
| Quy ước | [AGENTS](AGENTS.md), [SPEC ngay folder](SPEC.md) |
| Phạm vi/approval | [Scope](specs/scope.md), [policy](specs/approval-policy.md) |
| Kiến trúc/cấu trúc | [Architecture](docs/architecture.md), [source target](docs/source-structure.md) |
| Java ↔ Python | [Schemas](specs/contracts/README.md), [private compute protocol](specs/contracts/compute-api.md) |
| Giao việc từng người | [Team index](docs/team/README.md), [workflow/gates](docs/team/workflow.md) |
| Java Backend/UI | [backend SPEC](backend/SPEC.md), [Backend roadmap](docs/team/backend.md) |
| Python AI/Data | [Python README](src/vietdoc/README.md), SPEC trong module |
| UML | [10 UML views](docs/uml/README.md) |
| Quyết định/Git | [ADR index](docs/adr/README.md), [Git Flow](docs/git-flow.md) |
| Evidence của lượt redesign | [Review/verification](docs/reviews/architecture-redesign-2026-10-07.md) |
| Đối chiếu bản cũ | [Snapshot v1](docs/design/v1/README.md), không active stack |

## Scope và bất biến

Receipt/invoice, chữ in, một trang, selected type,≤30rows; money/quantity decimal strings, thiếu/mơ hồ null+issue. Prediction/revisions bất biến; save/adopt append draft, stale409; approve exact current head; export explicit approved revision, stable bytes/hash. Rerun candidate không ghi đè edits. Synthetic/sample đã audit; no real PII/raw dataset/weights in Git.

## Bắt đầu

1. Clone repository và mở checkout cần kiểm tra. Công việc tích hợp nằm trên `develop`; `main` chỉ nhận bản release đã nghiệm thu theo [Git Flow](docs/git-flow.md).
2. Với Java 17, chạy demo trên PowerShell:

   ```powershell
   cd backend
   .\mvnw.cmd test
   .\mvnw.cmd spring-boot:run "-Dspring-boot.run.profiles=demo"
   ```

3. Mở `http://localhost:8080/`, dùng tài khoản local `demo / demo-change-me`, tải [ảnh receipt mẫu](samples/receipt-demo.png), sửa dữ liệu rồi duyệt và xuất JSON. Profile `demo` dùng H2 và kết quả giả lập để kiểm tra workflow; không chạy OCR/model thật.
4. Để dùng PostgreSQL và private compute thật, làm theo [Backend README](backend/README.md), [Python README](src/vietdoc/README.md) và [hướng dẫn model/config](src/vietdoc/ml/configs/README.md). Cần release model/OCR có manifest đã kiểm hash, runtime riêng và shared attempt volume. Không đưa weights, token hay dữ liệu runtime vào Git.
5. Python environments tách theo nhiệm vụ: `data` cho generator/evaluator, `ai1-ocr` cho OCR, `train` cho training, `serve` cho API; candidate có schema decoder dùng thêm `grammar`. Các extra không thay thế việc kiểm tương thích/runtime và chất lượng model. Commands kiểm tra từng phần ở [CI/CD](docs/cicd.md).

Working roots: `backend/` Java; `src/vietdoc/` AI/Data; `tests/` Python/shared/E2E; `infra/` deploy config. `web/`, `migrations/` và Python business scaffold cũ có SPEC legacy; không viết implementation mới tại đó. Giữ chúng để đối chiếu, chưa xóa.

Dataset/model/runtime/secret/cache/build outputs bị ignore; tiny fictional fixtures/manifests phải review trước commit. Snapshot v1 bất biến. Docs/schema/UML checks không chứng minh app/model đã chạy; xem verification report mới.
