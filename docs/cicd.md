# CI/CD VietDoc

## Phạm vi đang chạy

Workflow `VietDoc CI` kiểm Data/contracts, AI framework bằng fictional fixtures, Web/Java/package/assets/Docker smoke và PostgreSQL migration/job lifecycle trên cùng run. Tests PostgreSQL không chứng minh OCR/model hoặc Java–Python actual-provider. Deploy chưa được cấu hình vì chưa có server/registry/credentials được chỉ định.

```text
PR → develop: workflow + schemas/gate tests + Data matrix + PDF verification + Data wheel + AI fixtures + Web/Java/package/assets + Docker smoke + PostgreSQL jobs → ci-gate
PR → main:    các kiểm tra trên + application release checks → ci-gate
```

PR vào `develop`/`main`, push lên hai branch và manual dispatch đều được xử lý. Không paths filter, nên docs-only PR vẫn có required check. Push lên feature branch không chạy thêm một bản trùng với PR. Manual dispatch chỉ chẩn đoán, không thay check PR. Workflow dispatch cần workflow trên default branch mới được GitHub cho gọi; không tự merge lên main để kích hoạt nút này.

Gate lấy branch authority từ event thật: PR dùng base `develop`/`main`; push hoặc
manual dispatch chỉ nhận ref `develop`/`main`. Dispatch trên feature/fix branch
không có ngữ cảnh base PR và bị từ chối, kể cả các job riêng lẻ đã xanh. Không
đổi environment hoặc ghi status thủ công để gọi lượt đó là required PR check.

## Jobs và environments

| Job ID | Check hiển thị | Nội dung |
|---|---|---|
| workflow | workflow-validation | actionlint 1.7.12 và zizmor 1.31.1, tải binary upstream và kiểm SHA-256 trước khi chạy |
| contracts | schemas-and-gate-tests | 7 schemas Draft 2020-12, fixtures positive/negative, registry local không tải refs; regression gate |
| data | data-OS-pyVERSION | Ubuntu 24.04/Windows 2025 × Python 3.11/3.12, fresh Data install, tests và 20 samples |
| data-pdf | data-pdf-verification | Ubuntu 24.04/Python 3.12, Poppler (`poppler-utils`), parse/render/extract 14 generated PDFs; bắt buộc, không cho skip |
| package | data-package-smoke | Build wheel, kiểm fictional dictionary được package, cài wheel ngoài checkout, sinh 4 samples, ghi hash/source SHA |
| ai | ai-fixture-tests | Ubuntu/Python 3.12, fresh `.[serve,test,ai1]` + `numpy==2.2.6`, pip check, pipeline/ML/contracts/architecture/API và CI regressions; không cần model/weights |
| test | web-java-package-assets | Node tests, Java tests, JAR package và kiểm assets trong JAR |
| docker-smoke | docker-smoke | Build Docker image từ repo root, chạy demo container, kiểm Thymeleaf/CSRF/static assets và 401 chưa đăng nhập |
| postgres | postgres-job-lifecycle | PostgreSQL 16.6 container riêng; Flyway v1–v4, document-scoped FK/check constraints, review mutation receipts, concurrent claim, expired lease recovery và stale completion qua `PostgresJobIT` |
| backend | backend-release-evidence | Kiểm JUnit đủ mandatory classes, không failure/error/skip; source SHA, JAR và packaged asset/schema/migration hashes phải khớp build receipt |
| parity | java-python-contract-parity | Cùng16 shared positive/negative cases qua Java consumer, Python validator và oracle; Java corpus hash phải khớp |
| application-artifact | tested-application-artifact-smoke | Download đúng JAR của job test trong cùng run, verify receipt rồi boot/CSRF/static/401; không rebuild |
| e2e | actual-native-provider-and-v1-acceptance | Main: PostgreSQL riêng + Java JAR + native OCR/B0 + edit/approve/export, sau đó bắt buộc packet final/model quality. B0 smoke không thay candidate-model acceptance |
| release-readiness | release-readiness | Main candidate phải có các application jobs thực sự thành công |
| ci-gate | ci-gate | Tổng hợp required jobs; missing/failure/cancelled/skipped của job bắt buộc đều fail |

`ci-gate` nhận `test`, `docker-smoke`, `postgres`, `backend`, `parity`, `application-artifact` qua `needs` cùng workflow; failure, cancel, skip hoặc thiếu một job bắt buộc đều chặn develop. Job `ai` chỉ kiểm framework/fixtures. Bốn application jobs đã được nối vào `release-readiness` trên main; chỉ wiring đầy đủ chưa đủ release: `e2e` còn từ chối khi thiếu frozen quality/actual-model packet. `postgres` riêng không thay actual-provider evidence.

Trên develop, chỉ `release-readiness` được skip có chủ đích vì chưa phải main candidate; chính trạng thái skip này cũng được aggregator kiểm. Trên main nó bắt buộc success. Docker smoke phụ thuộc `test`; nếu `test` lỗi khiến Docker bị skip, gate báo cả hai trạng thái. Không thay `always()` ở aggregator bằng điều kiện mặc định khiến prerequisite failure làm aggregator skip và bị GitHub coi là đạt.

Job `e2e` chỉ chạy cho main candidate; không nằm trong required develop jobs. Aggregator develop vẫn đòi đúng `release-readiness=skipped`; main aggregator đòi release-readiness success. Kiểm artifact/checks không lấy build từ workflow/ref khác. `java-application-${github.sha}` chứa JAR, JUnit XML và receipt của chính run; giữ7ngày và không upload logs/token/data/model weights.

Suite Data dùng runner `unittest` với mẫu `test_data*.py`, không dùng cách thu thập
hàm pytest rời. Renderer/source/custody/exposure là inventory bắt buộc; hai kiểm pin
exposure R3 nằm trong `HoldoutSourceTest`. Xóa module bắt buộc khiến runner dừng trước
khi chạy; việc thu thập test không chứng minh dữ liệu final đã độc lập hoặc model đạt.

### Điều kiện final/model vẫn phải có thật

`python -m scripts.ci.acceptance` đọc `docs/reviews/v1-acceptance/index.json` do Lead lắp sau nghiệm thu. Không có file này thì trả `V1_NOT_READY`, không tự tạo file accepted. Packet cần:

- `version=1`, `status=accepted`, `final_status=completed`, `candidate_id`; source fingerprint đủ toàn bộ runtime `src/vietdoc`, `backend/src/main`, `specs/contracts`, release tooling `scripts/ci`, entrypoint compute, `pyproject.toml` và workflow (trừ Markdown/cache), từ `scripts.ci.acceptance.fingerprint`.
- `reports`: tên→`path` tương đối trong packet/`sha256`; ít nhất `policy`, quality reports và `candidate_e2e`, giữ nguyên cấu trúc report gốc. Hash mismatch, linked/path escape hoặc source đổi đều fail.
- `policy.status=frozen`, `final_open_permitted=true`, `minimums` được Lead nhận **trước mở final**. Không dùng threshold đề xuất hay tự hạ target để CI xanh.
- `checks`: đúng10 ID `receipt|invoice` × `raw_schema_validity|present_scalar_em|total_em|matched_cell_accuracy|exact_row_accuracy`, mỗi check trỏ `report`, `value_pointer`, `support_pointer` vào report gốc. Null/zero support, bool-as-count, rate ngoài[0,1] hoặc thấp hơn minimum đều fail.
- Packet pin `source_sha`, `jar_sha256`, `release_manifest_sha256` và `candidate_pins` (config/snapshot/run hashes, OCR artifact version1/2), khớp tuyệt đối metadata trong `candidate_e2e`; M0 dùng run hash null. `model_release` phải đúng `candidate_id`.
- `candidate_e2e`: actual native provider/PostgreSQL, đúng `candidate_id`, extractor `qwen-local`, đúng hai case receipt/invoice có state `SUCCEEDED`; case thiếu state, duplicate hoặc FAILED không được nhận chỉ vì summary PASS. Baseline B0/demo/fixture không được thay. Đây là verifier packet nhận được, không chứng thực một JSON tự khai là kết quả đo thật. Lead vẫn phải review/replay raw evidence, freeze/splits/exposure, calibrated/null confidence và limitations trước nhận packet.

Runner native B0 thực có thể chạy độc lập trước khi AI2 đạt chất lượng:

```sh
VIETDOC_PG_TEST_USER=integration VIETDOC_PG_TEST_PASSWORD=<isolated-test-only> \
python -m scripts.ci.native_e2e --jar backend/target/vietdoc-backend-1.0.0.jar \
  --run-root /tmp/vietdoc-new-owned-run --database-url jdbc:postgresql://127.0.0.1:15436/isolated_db \
  --sha <tested-source-sha> --pg-bin /usr/lib/postgresql/16/bin
```

Không trỏ vào DB nhóm/production. Không gửi password vào args/logs/report. Nếu có model OCR đúng pin trên volume, dùng `--models <models-dir> --manifest-id <release-id> --release-manifest-sha256 <sha256>` để không tải lại; runner từ chối manifest đã đổi trước khi tạo thư mục run. Windows Application Control có thể chặn native DLL; không đổi native tests thành fixtures để nhận PASS.

`--pg-bin` bật pg_dump/createdb/pg_restore trong cluster test: dừng Java, backup DB và committed storage, restore DB mới, restart cùng JAR/worker-disabled, login và đối chiếu approved head/canonical/export bytes. Không `drop`/ghi đè DB hiện hữu. Đây là same-version restore, không tự chứng minh downgrade của migration/code chưa có.

Candidate thật dùng thêm `--candidate-settings <pinned-settings.json>`: `config`, `config-sha256`, `snapshot`, `snapshot-manifest-sha256`; adapter cần cả `run-dir` và `run-manifest-sha256`, OCRv2 có `ocr-artifact-version: "2"`. Các path config/snapshot/run trong settings là path tuyệt đối để process con đọc đúng file trên checkout khác. Runner đối chiếu hash và `extractor.json` với pins trước khi chạy service. Chỉ forward các option đã định nghĩa vào server `qwen-local`, không arbitrary commands, không tải model hay fallback B0. Output ghi release digest/pins nhưng không ghi path/secret. `scripts.ci.acceptance` vẫn là gate riêng để Lead nhận candidate; B0 hoặc candidate chưa accepted không thành release-ready nhờ E2E này. Lead lắp packet sau khi nhận đúng artifacts AI2, không giao IC chờ một API mới.

Data dùng pins Pillow 10.2.0/jsonschema 4.10.3 trong `pyproject.toml`; `.github/ci-constraints.txt` pin transitive/build tools cho CI. Schema/gate tests dùng environment riêng với `.github/contract-requirements.txt`, jsonschema 4.26.0 + referencing local registry. Validator 4.10.3 đã tái hiện lỗi nested URN `$ref` giữa các shared schemas; không đổi renderer dependency để xử lý lỗi đó.

Portable Data matrix chạy `tests data --separate-pdf`: discover ít nhất 30 tests, chuyển đúng một PDF test sang job `data-pdf`, chạy 29 tests còn lại và chỉ cho skip canonical-byte test. Summary ghi rõ discovered/selected/delegated, không ghi PDF là đã pass trong matrix. Thiếu/đổi ID PDF test, module rỗng hoặc skip khác đều fail.

Job `data-pdf` cài Poppler từ Ubuntu repository rồi chạy `tests pdf`: kiểm đủ `pdfinfo`, `pdfimages`, `pdftoppm` trước discovery, chạy đúng PDF test hiện có và từ chối mọi skip/failure/error. Job là prerequisite của cả `ci-gate` và `release-readiness`; missing/failure/cancelled/skipped đều chặn gate. Không cần cài Poppler trên Windows. Local `tests data` không có cờ vẫn chạy toàn bộ 30 tests và từ chối PDF skip. Schema/gate tests không được skip. Mỗi suite ghi count/version/skip reason vào job summary.

AI dùng môi trường riêng, không cài `.[data]` cùng `.[serve,test,ai1]`. Runner
`scripts.ci.ai` yêu cầu đủ mandatory files, mỗi test module được collect, inventory
tối thiểu 720 top-level tests theo candidate PR #4 sau khi đồng bộ develop D3.2 và thêm 8 probes CI; gồm 13 file AI2 và 7 file AI1, không deselect/skip/xfail ngoài policy. Linux CI không cho skip,
kể cả symlink case. Local Windows có thể dùng explicit
`--allow-windows-symlink-skip` cho đúng ca symlink và đúng lý do thiếu quyền;
không dùng cờ này trên hosted job. Summary tách top-level tests và subtests;
JUnit chỉ gồm fixture test evidence, không là model quality report.

Canonical bytes cần đúng fingerprint ở `tests/fixtures/d12/canonical-environment.json`, kể cả native libraries và font hash. OS/Python version giống nhau chưa đủ. Khi có canonical environment đã xác minh, bật `VIETDOC_CANONICAL_BYTES=1`; mismatch phải fail. Portable green không là canonical proof.

## Chạy local

Từ repo root, với Python 3.11/3.12. Tách hai venv, không cài schema requirements lên venv Data:

```sh
python -m venv .venv
.venv/bin/python -m pip install -c .github/ci-constraints.txt setuptools wheel
.venv/bin/python -m pip install --no-build-isolation -c .github/ci-constraints.txt '.[data]'
.venv/bin/python -m scripts.ci.checks tests data
# Hoặc cùng cách chia suite với CI; PDF tools phải có ở môi trường chạy lệnh thứ hai:
.venv/bin/python -m scripts.ci.checks tests data --separate-pdf
.venv/bin/python -m scripts.ci.checks tests evaluation
.venv/bin/python -m scripts.ci.checks tests pdf
.venv/bin/python -m scripts.ci.checks integration
.venv/bin/python -m scripts.ci.checks package
.venv/bin/python -m scripts.ci.lint

python -m venv /tmp/vietdoc-contract-env
/tmp/vietdoc-contract-env/bin/python -m pip install -r .github/contract-requirements.txt
/tmp/vietdoc-contract-env/bin/python -m scripts.ci.checks tests contracts
/tmp/vietdoc-contract-env/bin/python -m scripts.ci.checks tests ci
```

Chọn directory venv mới, không ghi đè môi trường đang dùng. Windows thay `bin/python` bằng `Scripts/python.exe`; đặt venv schema vào một directory local khác. Font được resolver tìm từ DejaVu/Arial đã có; có thể đặt `VIETDOC_DATA_FONT` là path font có license phù hợp. Không có font thì fail rõ.

AI environment riêng (dùng directory mới thay vì ghi đè venv Data):

```sh
python -m venv /tmp/vietdoc-ai-env
/tmp/vietdoc-ai-env/bin/python -m pip install '.[serve,test,ai1]' numpy==2.2.6
/tmp/vietdoc-ai-env/bin/python -m pip check
export VIETDOC_CONTRACTS_DIR="$PWD/specs/contracts"
/tmp/vietdoc-ai-env/bin/python -m scripts.ci.ai --junitxml=test-results/ai.xml
```

Runner probes trong `tests/unit/test_ci_ai.py` chạy pytest thật với assertion fail,
skip/xfail, empty/missing module; kết quả nonzero phải làm gate fail. Cần thêm
hosted run/probe trên exact head trước khi đóng R17; local probes không chứng minh
GitHub protection đã enforce.

AI job đặt `VIETDOC_CONTRACTS_DIR` tuyệt đối theo checkout. Windows dùng
`$env:VIETDOC_CONTRACTS_DIR = (Resolve-Path specs/contracts).Path`. Không dựa vào
`PYTHONPATH=src` để chứng minh installed layout. AI runner còn build wheel local
không tải dependency, cài noneditable vào temporary directory ngoài repo, rồi dùng
Python `-I`, không PYTHONPATH: thiếu config phải fail rõ; config đúng validate cả
request/response/error fixtures. Probe dùng dependencies của serve/test env hiện có,
không phải fresh dependency-resolution hoặc actual-provider evidence.

Integration tạo output/manifest trong temporary directory dưới `datasets/processed`, verify cùng manifest đủ 20 IDs/10 receipt/10 invoice rồi cleanup directory của chính lần chạy. Không đọc ignored output cũ và không sửa tracked reference manifest. `dist/` chứa đúng một wheel; dùng clean checkout/directory build để tránh nhiều versions. Artifact upload chỉ gồm `dist/*.whl` và `dist/data-package.json`, retention 7 ngày; không là GitHub Release hay bản deploy.

## Required checks và quyền Lead

Giữ hai ruleset hiện có: owner-only update `25789985` và PR review/safety `25790016`. Chỉ `harivodich` có PR-only bypass để Lead tự quyết định merge, kể cả PR do Lead tạo. Teammates có thể comment/review và push feature branches nhưng không update/merge main/develop.

Required CI phải ở **ruleset riêng**, target chính xác `refs/heads/main` và `refs/heads/develop`, không actor nào bypass. Required context là `ci-gate`, expected source là GitHub Actions app ID đọc từ successful check-run thật. Dùng strict/up-to-date check khi bật để candidate phải được kiểm với base hiện hành. Không thêm CI rule vào ruleset Lead bypass vì như vậy tick bypass approval có thể bỏ cả test.

Trình tự bootstrap:

1. Push branch CI và mở PR develop. Xác minh hosted checks trên head/test-merge SHA của PR; không dùng manual run hoặc green SHA cũ.
2. Chạy controlled probes: prerequisite test fail phải làm ci-gate fail; main candidate chưa có application checks phải fail; docs-only update vẫn tạo check.
3. Lead merge PR CI vào develop. Không tự merge trong task triển khai CI này.
4. Xác minh workflow tồn tại trên develop và có successful check `ci-gate`; lúc đó mới bật ruleset required CI riêng. Nếu CI PR chưa merge, chuẩn bị settings/payload và báo rõ trạng thái chưa enforce; không khóa các PR cũ bằng check chưa được tích hợp.
5. Các feature branches cũ phải merge/update develop đã có workflow rồi chạy lại CI; không force-push hoặc tắt gate để vượt missing checks. Main release candidate phải chứa workflow và có release evidence.

Lead không cần teammate approve, nhưng CI gate vẫn bắt buộc với Lead. Nếu muốn emergency bypass CI sau này, đó là thay đổi policy riêng, không dùng chung bypass review hiện tại.

Khi cần khôi phục setting CI gây sự cố: chỉ Lead được disable đúng ruleset CI mới sau khi đọc lại ID/cấu hình và xác định nguyên nhân. Giữ nguyên hai ruleset owner/review. Ghi lý do/ảnh hưởng và bật lại sau khi check sửa đã thành công. Không tự disable trong workflow, không mở quyền cho write role.

## Security và tài nguyên

- PR jobs chỉ `contents: read`, checkout không lưu credential, không dùng secrets, `pull_request_target` hoặc privileged `workflow_run`.
- Actions pin full SHA; validator release binaries có hash pin. Dependency/tool updates qua PR và chạy lại checks.
- Không cache environment chung Data/AI; hiện chưa dùng cache để tránh reuse artifact không phù hợp.
- Jobs có timeout; CI runs cũ cùng event/PR bị cancel. Cancel không là success; cancelled/missing required checks vẫn chặn merge.
- JSON needs qua environment variable, đọc GitHub event file để xác định base main/develop; không nội suy title/body vào shell, không dùng workflow input để khai đã qua release.
- Không upload source workspace, datasets thật, weights, runtime storage, token hoặc browser state. Evidence chỉ fixtures synthetic/check counts và Data wheel.

## Release, delivery và deploy

Increment này chỉ tạo tested **Data package artifact**, không có app release artifact hoặc deploy. Không có credential hay secret nào cần thêm cho CI hiện tại.

Trước release ứng dụng, cần executable backend/DB/AI/parity/E2E/artifact jobs. Khi nối được, PR develop → main phải qua các gate đó. Build artifact cuối ở đúng main SHA, smoke chính artifact ấy, ghi checksum/image digest/schema/model release IDs. Publish/promote cùng artifact đã kiểm, không rebuild khác rồi gắn evidence cũ.

Tag theo `BUILD_VietDoc_<version>` / `RELEASE_VietDoc_<version>`; không reuse/di chuyển tag. Task này chưa tạo tag, GitHub Release, registry publish hoặc deployment.

Khi có đích deploy, Lead cung cấp tên host/environment, registry, phương thức auth và vị trí lưu artifact; không dán secrets vào chat. Đặt credential giá trị trong GitHub environment secrets theo tên config đã chọn, tối thiểu quyền. Chưa có đích deploy nên không đoán tên secret hoặc tạo workflow deployment TODO.

Production environment chỉ chọn reviewer `harivodich`, giới hạn main/release tag đã kiểm, không bật Prevent self-review làm Lead tự khóa khi kích hoạt workflow. Kiểm plan hỗ trợ trước khi cấu hình. Deploy jobs serialize theo environment, không tự cancel deploy đang thay đổi DB/app. Publish/deploy chỉ từ trusted event và candidate đã qua gate, không từ PR.

Runbook deploy cần: artifact digest/source SHA → backup/restore evidence → forward Flyway migration → start → readiness/health → smoke upload/review/approve/export → ghi kết quả. Rollback app về artifact đã phát hành trước; migration DB cần kế hoạch tương thích/forward repair đã kiểm, không rollback destructive tự động.

## Việc nối tiếp theo role

| Owner | Đầu ra cần thêm |
|---|---|
| Backend | Java tests/package/JAR/assets/Docker job; PostgreSQL/Flyway claim/CAS/race; browser workflow; release artifact; cùng Lead chọn đích deploy |
| Data | Duy trì test inventory, manifests/labels và isolated render dependencies; cung cấp canonical environment có fingerprint nếu cần byte proof |
| AI-1 | Preprocess/geometry/OCR tests và provider evidence không tải model trong default CI |
| AI-2 | Python service/unit/contract/lifecycle tests, environment riêng; Java/Python parity và actual-provider smoke có model version/hardware |
| Lead | Review/merge workflow và role PRs; bật required CI khi bootstrap đủ; duyệt scope release, environment và deploy |

Không cần thay đổi topology/Kubernetes/self-hosted runner để hoàn tất foundation này. Khi module chưa được merge, trạng thái của module là chưa tích hợp, không là skipped-but-release-complete.

## Bằng chứng foundation ngày 25/10/2026

- [PR #17](https://github.com/harivodich/SE2026-T08/pull/17), head `bf17dea`: [hosted CI thành công](https://github.com/harivodich/SE2026-T08/actions/runs/40182526548). Bốn tổ hợp Linux/Windows × Python 3.11/3.12 đạt; schema/gate/package/workflow jobs và ci-gate đạt. Canonical-byte test được báo skip, không coi là đã chứng minh bytes chuẩn.
- Artifact Data đã kiểm được tạo từ PR test-merge SHA `689c9ef3a4a6c3cbdd8cc1bb99549045fd2d4605`, khác branch head theo cơ chế test merge của GitHub. Wheel SHA-256 `b3beb77f909a3206954941b48359df23583ba8477cf11678bf53fd31909a6256`. Không dùng hash artifact ZIP thay cho hash wheel.
- [Draft probe #18](https://github.com/harivodich/SE2026-T08/pull/18), source tree trùng CI foundation nhưng parent main để tách vấn đề lịch sử squash: [release run](https://github.com/harivodich/SE2026-T08/actions/runs/40182704326) có tất cả core jobs xanh; release-readiness/ci-gate đỏ đúng kỳ vọng, nêu sáu application checks còn thiếu. Probe không là release PR và không được merge.
- Ruleset `25817175` — `VietDoc - required CI gate (no bypass)` đã chuẩn bị ở trạng thái **Disabled**, context `ci-gate`, source GitHub Actions app `15368`, strict/up-to-date, bypass list rỗng. Hai ruleset quyền cũ không thay đổi. Chưa enforce CI trên main/develop cho đến khi hoàn tất bootstrap ở trên.
- Lịch sử #15 squash vẫn giữ nguyên. Mô phỏng merge main với branch CI phát hiện conflicts ở `.github/SPEC.md`, `SPEC.md`, `docs/SPEC.md`, `docs/git-flow.md`; đó là việc nối baseline dài hạn riêng, không sửa lịch sử hoặc giải quyết bằng force-push trong PR CI.

Các run trên gắn với SHA tương ứng. Mỗi update sau đó phải xem run mới nhất của PR, không dùng bảng này để xác nhận một SHA mới chưa chạy.

## Nguồn chính thức

[GitHub required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) giải thích latest SHA, workflow path filtering và việc skipped check không chặn merge. [GitHub Actions security](https://docs.github.com/en/actions/reference/security/secure-use) là nguồn về token scope/action pinning. [Deployment environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) mô tả reviewer/self-review và branch restrictions. [jsonschema referencing](https://python-jsonschema.readthedocs.io/en/stable/referencing/) mô tả registry in-memory dùng trong schema suite.
## V1 numeric acceptance

Release acceptance enforces the owner's per-type floors: raw strict schema 98%,
present scalar 85%, total 95%, matched cells 85% and exact rows 75%. Final must contain
200 independent bases across 4 new layouts, 100 bases/type and all 4 variants
(`clean`, `mild`, `crop`, `unreadable`); schema validity accounts for 400 cases/type.
A packet cannot lower these floors or substitute a tiny population. The actual
fine-tuned Qwen run, configuration, release, source and tested JAR must match, with
successful receipt/invoice jobs, restart/idempotency replay and PostgreSQL/storage
backup restore. A structural validator or baseline smoke does not establish model
quality. Final stays closed until the candidate and policy are frozen.

The native candidate must also pass browser upload, immutable edit/rerun/adopt
history, required-field approval blocking and approved export on the same Java,
PostgreSQL and native compute instance. `scripts/ci/native_e2e.py --browser-review`
pauses for at most 600 seconds before restart/restore checks. It creates an
owner-only `browser-private.json` containing ephemeral synthetic-account access,
then removes it on success or failure. Never publish or commit that file. The
controller returns a nonce-bound `browser-result.json`; the harness verifies its
document/export against the actual API before recording browser acceptance.
Demo/H2 browser results cannot replace this candidate-bound evidence.

Candidate pins retain explicit `decoding-profile` when schema-guided generation
is selected. Unknown decoder profiles, omitted or mismatched browser checks and
reports from a different candidate/source/JAR fail the release gate.

The packet retains exact D3.2 aggregate counts and a separate `raw_schema`
report. R5 publishes a projection with all 800 sample identities and the required
per-type table metrics; document values, raw OCR/model text and per-cell evidence
stay in the immutable private report, whose original SHA-256 is recorded. This
projection is not a new scoring run or a substitute for retained raw replay.
Metric pointers are fixed by `scripts/ci/acceptance.py`; reported ratios
must match their numerators/denominators, including failed and missing cases.
The received `final_protocol`, `final_controls`, `final_scores`, `custody`,
`final_manifest`, `source_inventory` and `ocr_identity` reports must agree on
hashes, exact sample IDs, document types and the native E2E source/OCR identity.
These checks bind the received evidence; actual inference and raw replay still
require the recorded runtime checks and Lead review.

## Snapshot R5 — 03/12/2026

[Final R5](reviews/v1-final-r5-report.md) đạt đủ 10 ngưỡng và
[packet source-bound](reviews/v1-acceptance/index-r5.json) đã qua validator thực tế.
Các bước owner review, merge develop/main và hosted release checks vẫn riêng;
không dùng CI source31 trước publication làm CI của một commit mới. Khi chỉ cập
nhật báo cáo và fingerprint runtime còn nguyên, giữ lại model/native/Docker/DEV
evidence đã kiểm thay vì chạy lại inference. Main-only jobs phải chạy trong
release PR/main thực tế; hai job skip trên development PR không phải main PASS.

## Phát hành giao diện sau PR #150

Gói Java mới chỉ khác bản R10 ở `BOOT-INF/classes/static/app.js`. Để kiểm lại,
mở hai JAR dưới dạng ZIP, từ chối tên trùng, đối chiếu tập tên rồi tính SHA-256
từng mục sau giải nén. Giá trị `unchanged_entries_sha256` là SHA-256 của đối tượng
JSON ánh xạ 308 tên còn lại sang mã băm, sắp khóa và dùng dấu phân cách
`(',', ':')` của Python. CI ràng buộc cả tệp JAR bằng SHA-256.

[Hồ sơ kiểm tra giao diện](reviews/v1-acceptance/review-ui-20261224.json)
ghi nhận JAR do CI tạo cho `74d311f`, mã ứng dụng đã ghép ở `fa4c977`
và bản chạy CPU v10.5.4 trên Windows. Bộ kiểm thử dùng PostgreSQL 16 riêng,
hai mẫu tổng hợp trong `samples/` và Chrome. Bộ chạy cục bộ dùng
`scripts/ci/native_e2e.py` với tiến trình OCR và Qwen Q8 của gói Windows
trên cổng tạm. Ngoài luồng duyệt và xuất, bộ thử so tệp tải với SHA-256 của
máy chủ, gửi lại yêu cầu sau khi khởi động lại Java và khôi phục cơ sở dữ liệu
cùng kho tệp.

`python -m scripts.ci.acceptance` kiểm riêng hồ sơ này và toàn bộ
[hồ sơ R10](reviews/v1-acceptance/index.json). Kết quả chất lượng R10 vẫn
thuộc về cấu hình GPU đã đo. Lượt CPU chỉ kiểm tích hợp ứng dụng.
Bất kỳ thay đổi nào khác trong danh mục nguồn, gói Java, bộ chạy CPU hoặc
hồ sơ kiểm thử đều cần xác minh lại. Khi đối chiếu trên Windows, dùng bản
checkout sạch theo `.gitattributes` để giữ nguyên byte xuống dòng.
