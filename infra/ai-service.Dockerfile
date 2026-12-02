# syntax=docker/dockerfile:1
# Private Python compute service (CPU inference). Build context: repository root.
#   docker build -f infra/ai-service.Dockerfile --target test .     # run Python tests in Linux
#   docker build -f infra/ai-service.Dockerfile -t vietdoc-ai-service:dev .
# No model weights, datasets or secrets are copied: models come from a read-only volume.

FROM python:3.12.15-slim-bookworm AS deps
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
# Dependency layer: rebuilt only when pyproject.toml changes.
COPY pyproject.toml ./
RUN mkdir -p src/vietdoc && touch src/vietdoc/__init__.py \
 && pip install ".[serve]" \
 && pip uninstall -y vietdoc && rm -rf src

FROM deps AS base
COPY src ./src
COPY specs/contracts ./specs/contracts
RUN pip install --no-deps . && rm -rf build src/*.egg-info
ENV VIETDOC_CONTRACTS_DIR=/app/specs/contracts

FROM base AS test
RUN pip install ".[test,ai1]" numpy==2.2.6
COPY tests ./tests
COPY scripts/ci ./scripts/ci
COPY scripts/provision_vietocr_runtime.py ./scripts/provision_vietocr_runtime.py
COPY docs/design/v1/examples ./docs/design/v1/examples
# Data rendering has its own pinned environment; do not collect its Pillow tests here.
RUN python -m pip check && python -m scripts.ci.ai --junitxml=/app/test-results/ai.xml

# Explicit native target: large pinned CUDA dependencies stay out of the CPU default.
FROM deps AS native-deps
ARG TORCH_INDEX=cu126
ENV PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=true
RUN case "$TORCH_INDEX" in cpu|cu126) ;; *) exit 2 ;; esac \
 && apt-get update \
 && apt-get install -y --no-install-recommends g++ libgomp1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --index-url "https://download.pytorch.org/whl/${TORCH_INDEX}" "torch==2.14.1" "torchvision==0.29.1" \
 && mkdir -p src/vietdoc && touch src/vietdoc/__init__.py \
 && pip install ".[train,grammar,ai1-ocr,ai1-neural]" \
 && pip uninstall -y vietdoc && rm -rf src

FROM native-deps AS native
# The pinned non-headless OpenCV wheel requires libGL for native OCR imports.
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 \
 && rm -rf /var/lib/apt/lists/*
COPY src ./src
COPY specs/contracts ./specs/contracts
COPY scripts/serve_compute_candidate.py scripts/provision_vietocr_runtime.py ./scripts/
RUN pip install --no-deps . \
 && python scripts/provision_vietocr_runtime.py --output-dir /tmp/vietdoc-neural-runtime \
 && pip install --no-index --no-deps /tmp/vietdoc-neural-runtime/*.whl \
 && python -c "import torch,torchvision,cv2,paddle,tesserocr,xgrammar,transformers,peft; from paddleocr import TextDetection; from vietdoc.pipeline.ocr.neural_runtime import verified_runtime; verified_runtime()" \
 && pip check \
 && rm -rf /tmp/vietdoc-neural-runtime build src/*.egg-info \
 && groupadd --gid 10001 app \
 && useradd --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app \
 && mkdir -p /models /attempts && chown app:app /attempts
ENV VIETDOC_HOST=0.0.0.0 \
    VIETDOC_PORT=8090 \
    VIETDOC_CONTRACTS_DIR=/app/specs/contracts \
    VIETDOC_MODELS_DIR=/models \
    VIETDOC_ATTEMPTS_DIR=/attempts \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
    HF_HOME=/tmp/huggingface \
    XDG_CACHE_HOME=/tmp/cache \
    TORCH_HOME=/tmp/torch \
    HOME=/tmp \
    OMP_NUM_THREADS=4
USER app
EXPOSE 8090
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8090/health/live', timeout=2).status == 200 else 1)"]
ENTRYPOINT ["python", "/app/scripts/serve_compute_candidate.py"]
CMD ["--ocr-artifact-version", "2"]

# Keep the unconfigured, lightweight CPU service as the default final stage.
FROM base AS runtime
RUN groupadd --gid 10001 app \
 && useradd --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app \
 && mkdir -p /models /attempts \
 && chown app:app /attempts
ENV VIETDOC_HOST=0.0.0.0 \
    VIETDOC_PORT=8090 \
    VIETDOC_MODELS_DIR=/models \
    VIETDOC_ATTEMPTS_DIR=/attempts \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
    LOG_LEVEL=INFO
USER app
EXPOSE 8090
# Liveness only: readiness (/health/ready) stays 503 until a pipeline and release exist.
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8090/health/live', timeout=2).status == 200 else 1)"]
CMD ["python", "-m", "vietdoc.entrypoints.api"]
