# Java API, giao diện và vận hành V1

Java 17, Maven Wrapper 3.9.11, Spring Boot 3.5.16, JPA/Hibernate và Flyway. Java quản lý database, tài liệu/revision, durable jobs, review/approve/export; Python chỉ computation. Giao diện Thymeleaf tại `/`, API cùng origin tại `/api/v1`.

## Demo local

Từ `backend/` trên PowerShell:

```powershell
.\mvnw.cmd spring-boot:run "-Dspring-boot.run.profiles=demo"
```

Linux/macOS: `bash mvnw spring-boot:run -Dspring-boot.run.profiles=demo`. Mở `http://localhost:8080/`, dùng `demo / demo-change-me`. H2 và file lưu trong `backend/runtime/`, giữ qua restart. Demo dùng fixture, không OCR/model thật. Xem [hướng dẫn người dùng](../docs/usage.md#2-dùng-giao-diện-từ-tải-lên-đến-xuất-json).

Maven Wrapper cần mạng khi chưa có Maven/dependencies. Khi đổi migration/resource, dùng `clean` trước khi build để tránh tài nguyên cũ trong `target/classes`. Không cần chạy test mỗi lần khởi động.

## Chạy V1 với PostgreSQL và model thật

Các lệnh dưới dùng Bash trên Linux, chạy bằng user vận hành riêng. Không bật profile `demo`. Cổng Python/DB chỉ loopback hoặc mạng private; nếu mở Java cho người khác cần reverse proxy HTTPS và cookie secure. Đây là hướng dẫn khởi động, không tự triển khai dịch vụ công khai.

### 1. Chuẩn bị source, runtime và database

Cần JDK 17, Python 3.12 kèm headers/venv, PostgreSQL 16, trình biên dịch C++, `libgomp1`, `libglib2.0-0`, `libgl1` và driver NVIDIA phù hợp CUDA 12.6. Môi trường V1 đã kiểm dùng RTX 3060 12 GB và RAM 64 GB. Nếu chạy trên laptop không có GPU NVIDIA, xem [bản Windows ngoại tuyến](../docs/offline-windows.md).

Clone `develop` theo [README](../README.md) để dùng bản phát triển. Muốn tái hiện bản V1 cũ, dùng đúng mã nguồn và hướng dẫn tại thời điểm phát hành.

```bash
cd SE2026-T08
export REPO="$(pwd)"
export VD="$HOME/vietdoc-v1"
mkdir -p "$VD"
chmod 700 "$VD"
```

Nhận hai archive private từ Lead vào `$VD`; kiểm SHA-256 theo [runtime handoff](../docs/reviews/v1-runtime-handoff.md). Không có weights trong Git. Khôi phục vào thư mục **mới**, không đè runtime đang chạy. Đoạn sau kiểm cả archive, từ chối link/path traversal, chuyển base vào đúng revision directory; file trùng chỉ được giữ khi bytes giống hệt:

```bash
python3.12 - <<'PY'
import hashlib, os, shutil, tarfile
from pathlib import Path
root = Path(os.environ["VD"]).resolve()
dest = root / "runtime-kit"
dest.mkdir(exist_ok=False)
revision = "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e"
packs = [
    ("VietDoc-V1-candidate-runtime-kit.tar.gz", "731a99a4a814f06e26c5dfea1e3049ad4bcad7fc8833cd0742d96560e086af33", True),
    ("VietDoc-V1-source31-runtime-overlay.tar.gz", "9a58d63bc516d4d6aa29f3d3bdb34f489d7ac11bffcbb3acec064ee7cbc2f31c", False),
]
for name, expected, base in packs:
    archive = root / name
    with archive.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == expected, name
    seen = set()
    with tarfile.open(archive) as tar:
        for member in tar:
            path = Path(member.name)
            assert member.isfile() and not path.is_absolute() and ".." not in path.parts
            assert member.name not in seen
            seen.add(member.name)
            if base and path.parts[0] == "base":
                path = Path("base") / revision / Path(*path.parts[1:])
            target = dest / path
            assert target.resolve().is_relative_to(dest)
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as payload:
                if target.exists():
                    assert target.is_file(), str(path)
                    digest = hashlib.file_digest(payload, "sha256").hexdigest()
                    with target.open("rb") as stream:
                        assert hashlib.file_digest(stream, "sha256").hexdigest() == digest, str(path)
                else:
                    with target.open("xb") as stream:
                        shutil.copyfileobj(payload, stream, length=1024 * 1024)
print("Runtime archives verified and restored")
PY
export KIT="$VD/runtime-kit"
```

Giữ nguyên `config.yaml`, `base/<revision>/`, `run/` và release `models/v1-r4-observed-header-dev/`. Config/adapter/base manifest được strict loader kiểm lại khi nạp. Script này khôi phục các archive đã pin; không phải công cụ giải nén file bất kỳ.

PostgreSQL phải có database riêng và role có quyền migration trong database đó. Ví dụ từ tài khoản quản trị PostgreSQL (host có thể yêu cầu cấu hình xác thực riêng):

```bash
createuser -U postgres --pwprompt vietdoc
createdb -U postgres --owner=vietdoc vietdoc
```

Nhập mật khẩu trực tiếp khi được hỏi; không đưa password thật vào SQL, history hoặc Git. Không dùng database đang chứa dữ liệu khác để thử nghiệm.

### 2. Cài môi trường Python riêng

Từ `$REPO`, với các thư viện hệ thống ở bước 1 đã có:

```bash
python3.12 -m venv "$VD/venv"
"$VD/venv/bin/python" -m pip install --index-url https://download.pytorch.org/whl/cu126 torch==2.14.1 torchvision==0.29.1
"$VD/venv/bin/python" -m pip install ".[serve,train,grammar,ai1-ocr,ai1-neural]"
"$VD/venv/bin/python" -m pip install --no-index --no-deps "$KIT/models/v1-r4-observed-header-dev/ocr/neural-vietocr_infer/vietdoc_vietocr_runtime-0.3.13+ebd1a86-py3-none-any.whl"
"$VD/venv/bin/python" -m pip check
```

Nếu khôi phục môi trường từ overlay source31, phải cài lại package từ **checkout hiện tại**, không chạy wheel source31 cũ cho bản vá mới:

```bash
cd "$REPO"
"$VD/venv/bin/python" -m pip install --no-deps --no-build-isolation --force-reinstall .
"$VD/venv/bin/python" -c "from vietdoc.pipeline import service; print(service.__file__)"
```

Bộ V1 lưu cấu hình chuẩn hóa v5. Với mã hiện tại, chạy một lần từ thư mục gốc để tạo cấu hình v10 độc lập. Lệnh kiểm các mã băm gốc và từ chối ghi đè thư mục đã tồn tại. Giữ nguyên cấu hình, trọng số và báo cáo nghiệm thu V1.

```bash
"$VD/venv/bin/python" -m scripts.prepare_qwen_release "$KIT" "$VD/develop"
```

Đối chiếu mã SHA-256 của `manifest.json` vừa tạo với trường `release_manifest_sha256` trong [hồ sơ R10](../docs/reviews/v1-acceptance/index.json). [Kết quả v10](../docs/reviews/v10-final-r10-report.md) ghi rõ môi trường GPU và các bước kiểm tra PostgreSQL.

Extra `train` cung cấp loader Transformers/PEFT cho adapter; không chạy training. Không cài extra `data` vào env này vì pins Pillow/jsonschema khác nhau. Khi XGrammar cần biên dịch, headers Python phải khớp interpreter; không thay grammar decoder bằng greedy để bỏ lỗi.

### 3. Tạo token và thư mục dữ liệu

```bash
umask 077
mkdir -p "$VD/secrets" "$VD/attempts" "$VD/storage"
"$VD/venv/bin/python" - <<'PY'
import os, secrets
from pathlib import Path
path = Path(os.environ["VD"]) / "secrets/compute-token"
with path.open("x") as stream:
    stream.write(secrets.token_urlsafe(32))
PY
```

Token được tạo một lần. Khi chạy lại, dùng token hiện có; không ghi đè trong khi Java/Python đang chạy. Python được ghi attempts; Java đọc attempts và tự ghi storage. Cả hai phải nhìn thấy **cùng đường dẫn vật lý**; trong container cần mount volume tương ứng. Python không được quyền DB/originals/committed assets/exports.

### 4. Khởi động Python ở terminal thứ nhất

Mỗi terminal cần đặt lại `REPO`, `VD`, `KIT` theo bước 1. Chạy từ repository root:

```bash
cd "$REPO"
export VIETDOC_SERVICE_TOKEN_FILE="$VD/secrets/compute-token"
export VIETDOC_MODELS_DIR="$VD/develop/models"
export VIETDOC_ATTEMPTS_DIR="$VD/attempts"
export VIETDOC_CONTRACTS_DIR="$REPO/specs/contracts"
export VIETDOC_PIPELINE_MANIFEST_ID=local-qwen3-lora-v10
export VIETDOC_HOST=127.0.0.1 VIETDOC_PORT=8090
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=true OMP_NUM_THREADS=4
"$VD/venv/bin/python" scripts/serve_compute_candidate.py \
  --extractor qwen-local --ocr-artifact-version 2 \
  --decoding-profile xgrammar-json-schema.v1 \
  --config "$KIT/config.yaml" \
  --config-sha256 e2f9b16461158294c930590702d82e0d083f105c0e5bd0da4ff9c7cb45f46c6a \
  --snapshot "$KIT/base/70d244cc86ccca08cf5af4e1e306ecf908b1ad5e" \
  --snapshot-manifest-sha256 c8870c05ff050e288b18b39a819996b356d3d3268108c04ccbd2f287530e041f \
  --run-dir "$KIT/run" \
  --run-manifest-sha256 bdb576b2d7a40d8aaebf7cd046fac455d2c17b56e7ea7e16329508d2248ff772
```

Service giữ foreground. Trong terminal khác kiểm:

```bash
curl --fail http://127.0.0.1:8090/health/live
curl --fail http://127.0.0.1:8090/health/ready
```

Chỉ tiếp tục khi readiness HTTP 200, status `READY`, releases chứa `local-qwen3-lora-v10`. CLI không tự tải mô hình.

### 5. Khởi động Java ở terminal thứ hai

Đặt lại `REPO`, `VD`, `KIT` như bước 1. Ví dụ PostgreSQL local, role/database đều `vietdoc`:

```bash
export DATABASE_URL=jdbc:postgresql://127.0.0.1:5432/vietdoc
export DATABASE_USER=vietdoc
read -rsp "PostgreSQL password: " DATABASE_PASSWORD; echo
export DATABASE_PASSWORD
export SEED_USERNAME=owner
read -rsp "Mật khẩu owner mới (ít nhất 10 ký tự): " SEED_PASSWORD; echo
export SEED_PASSWORD
export STORAGE_ROOT="$VD/storage" AI_ATTEMPTS_ROOT="$VD/attempts"
export AI_MODE=http WORKER_ENABLED=true
export AI_WORKER_URL=http://127.0.0.1:8090/internal/v1/compute
export AI_WORKER_TOKEN="$(cat "$VD/secrets/compute-token")"
export PIPELINE_MANIFEST=local-qwen3-lora-v10 SERVER_PORT=8080
cd "$REPO/backend"
bash mvnw -B -DskipTests clean package
java -Dserver.address=127.0.0.1 -jar target/vietdoc-backend-1.0.0.jar
```

Lệnh đóng gói không chạy lại tests đã nghiệm thu. Nếu dùng đúng JAR private đã bàn giao, kiểm SHA `d5356dd66f6c0b25967b05cbad976e74c333987da2070422899e4a36cd791a6a` rồi chạy `$KIT/java/vietdoc-backend-1.0.0.jar` thay cho build. Không dùng JAR đó nếu đã thay Java source/resources. Flyway migrate khi startup; Hibernate chỉ validate schema.

Seed chỉ tạo tài khoản chưa tồn tại. Đổi `SEED_PASSWORD` không đặt lại mật khẩu cũ. Bản phát triển cho phép [tự đăng ký](../docs/usage.md#đăng-ký-tài-khoản). Chỉ dùng tài khoản demo trong chế độ demo.

### 6. Kiểm toàn luồng và dừng

1. Kiểm `curl --fail http://127.0.0.1:8080/health/ready`, mở `http://localhost:8080/` và đăng nhập owner.
2. Chọn receipt, tải `samples/receipt-demo.png`; thử invoice với `samples/invoice-demo.pdf`. Theo [quy trình giao diện](../docs/usage.md#2-dùng-giao-diện-từ-tải-lên-đến-xuất-json), đối chiếu ảnh, sửa, chờ lưu, xác nhận warnings, duyệt/xuất JSON.
3. Kiểm job thành công và run provenance đúng pipeline ID/OCR thực; một kết quả từ demo hoặc B0 không thay kiểm model V1.
4. Dừng Java rồi Python bằng `Ctrl+C` ở đúng terminal. Giữ DB, storage, attempts và model nếu cần tiếp tục; không xóa database/volume hoặc dừng PostgreSQL dùng chung.

## Cấu hình Java

| Biến | Ý nghĩa |
|---|---|
| `SERVER_PORT` | Cổng web, mặc định 8080 |
| `DATABASE_URL/USER/PASSWORD` | JDBC PostgreSQL và credential Java; không truyền sang Python |
| `STORAGE_ROOT` | Originals/committed assets/exports do Java quản lý |
| `AI_ATTEMPTS_ROOT` | Thư mục attempt Python ghi, Java đọc/promote |
| `AI_MODE` | `http` cho compute thật; mặc định `manual`, profile demo dùng `demo` |
| `AI_WORKER_URL/TOKEN` | Endpoint private và token; URL kết thúc `/internal/v1/compute` |
| `PIPELINE_MANIFEST` | Phải trùng release đã pin bên Python |
| `WORKER_ENABLED` | Mặc định true; false để process chỉ phục vụ API |
| `SEED_USERNAME/PASSWORD` | Tạo tài khoản local khi chưa tồn tại; password ≥10 ký tự |
| `TOKEN_HOURS` | Hạn phiên/token nội bộ, mặc định 8 giờ |

HTTP startup kiểm URL/token/attempt directory. Health `/health/live`, `/health/ready`; OpenAPI authenticated `/api/v1/openapi`. Mutations yêu cầu session/CSRF/ownership; current-head/version được CAS kiểm, stale trả 409. PDF render trong child JVM giới hạn 384 MiB/15 giây, tối đa hai renderer đồng thời. Public HTTPS phải bật `server.servlet.session.cookie.secure=true`; không expose Python và PostgreSQL công khai.

## Tests và vận hành

Các suite, actual-provider harness, release gates và backup/restore ở [CI/CD](../docs/cicd.md). Chỉ chạy checks bị ảnh hưởng khi sửa code; test H2/fake HTTP không thay PostgreSQL/native/model acceptance.

- `ContractParityTest`: Java/Python dùng chung fixture/schema.
- `PostgresJobIT`: DB test riêng, `VIETDOC_PG_TEST_URL/USER/PASSWORD`.
- `ActualProviderIT`: cần actual runtime/DB/assets; thiếu input là NOT_RUN, không thay fake provider.
- JavaScript tests tại `src/test/js/`, Java tests tại `src/test/java/`.
- [Runtime handoff](../docs/reviews/v1-runtime-handoff.md) ghi JAR/weights/pins và giới hạn downgrade; JAR cũ đã kiểm đọc dữ liệu restore, chưa kiểm old-write/compute.
- [Infrastructure](../infra/README.md) mô tả image/Compose có thật; full GPU container chưa nghiệm thu.

Nguồn cấu hình: `src/main/resources/application.yml`, `application-demo.yml`; API source `openapi.json`. Không ghi token/password vào log hoặc commit.
