# CDM-1 — Production Multi-Stage Container

# Stage 1: Build stage with compiler toolchain
FROM python:3.11-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-lock.txt ./
RUN pip install --no-cache-dir --user -r requirements-lock.txt

# The text encoder, so the server reads messages by meaning (memory, past cases, networks, world model).
# Pinned to one exact version and checked against its file hashes: a changed model is never used silently.
# To build without it, pass --build-arg TEXT_ENCODER= and the server reads hashed words.
# The default reads Arabic, English and about 50 other languages, and matches an Arabic message to an English one with
# the same meaning; on English it measured level with the English-only MiniLM (docs/TEXT_ENCODERS.md). For the
# smaller, English-only MiniLM (about twice as fast per text, 22.7M parameters against 118M):
#   docker build \
#     --build-arg TEXT_ENCODER=sentence-transformers/all-MiniLM-L6-v2 \
#     --build-arg TEXT_ENCODER_REVISION=1110a243fdf4706b3f48f1d95db1a4f5529b4d41 \
#     --build-arg TEXT_ENCODER_WEIGHTS_SHA256=53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db \
#     --build-arg TEXT_ENCODER_TOKENIZER_SHA256=be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037 \
#     --build-arg TEXT_ENCODER_DIR=/opt/text-encoders/all-MiniLM-L6-v2@1110a243 .
ARG TEXT_ENCODER=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
ARG TEXT_ENCODER_REVISION=e8f8c211226b894fcb81acc59f3b34ba3efd5f42
ARG TEXT_ENCODER_WEIGHTS_SHA256=eaa086f0ffee582aeb45b36e34cdd1fe2d6de2bef61f8a559a1bbc9bd955917b
ARG TEXT_ENCODER_TOKENIZER_SHA256=2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8
RUN mkdir -p /build/text-encoder && if [ -n "$TEXT_ENCODER" ]; then         python -c "import sys; from huggingface_hub import snapshot_download; snapshot_download(sys.argv[1], revision=sys.argv[2], local_dir='/build/text-encoder', allow_patterns=['config.json', 'model.safetensors', 'tokenizer.json', 'tokenizer_config.json', 'special_tokens_map.json', 'vocab.txt'])" "$TEXT_ENCODER" "$TEXT_ENCODER_REVISION"         && rm -rf /build/text-encoder/.cache         && echo "$TEXT_ENCODER_WEIGHTS_SHA256  /build/text-encoder/model.safetensors" | sha256sum -c -         && echo "$TEXT_ENCODER_TOKENIZER_SHA256  /build/text-encoder/tokenizer.json" | sha256sum -c - ;     fi

# Stage 2: Minimal hardened runtime image (no build tools, non-root user)
FROM python:3.11-slim AS runtime

# Create dedicated non-root application user and group
RUN groupadd -r -g 10001 cdmuser && \
    useradd -r -u 10001 -g cdmuser -d /app -s /sbin/nologin cdmuser

WORKDIR /app

# Copy installed python dependencies from builder. Owned by the app user as they are copied: a chown -R afterwards
# made Docker write a second full copy of every library (several GB, and most of the build time).
COPY --chown=cdmuser:cdmuser --from=builder /root/.local /home/cdmuser/.local

# The pinned text encoder. Its folder names model and version, and networks record that name, so a network is never
# scored with a different encoder than the one it learned from. Set CDM_TEXT_ENCODER= (empty) to turn it off.
ARG TEXT_ENCODER_DIR=/opt/text-encoders/paraphrase-multilingual-MiniLM-L12-v2@e8f8c211
COPY --chown=cdmuser:cdmuser --from=builder /build/text-encoder ${TEXT_ENCODER_DIR}
ENV CDM_TEXT_ENCODER=${TEXT_ENCODER_DIR}
# The networks read Emirati words as their formal Arabic ones (docs/ARABIC_LEARNING_CHECK.md). Set 0 to turn it off.
ENV CDM_NETWORK_DIALECT_READING=1

# Ensure path includes user site-packages
ENV PATH=/home/cdmuser/.local/bin:$PATH \
    PYTHONUSERBASE=/home/cdmuser/.local \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    CDM_ENV=production \
    CDM_DATA_DIR=/data \
    PORT=8000

# Copy application source code
COPY --chown=cdmuser:cdmuser cdm/ ./cdm/
COPY --chown=cdmuser:cdmuser sdk/ ./sdk/
COPY --chown=cdmuser:cdmuser api/ ./api/
COPY --chown=cdmuser:cdmuser scripts/docker_entrypoint.py ./scripts/docker_entrypoint.py
COPY --chown=cdmuser:cdmuser scripts/backup.py ./scripts/backup.py
COPY --chown=cdmuser:cdmuser scripts/backup_daily.py ./scripts/backup_daily.py

ENV HF_HOME=/home/cdmuser/.cache/huggingface

# Writable folders for the non-root user. Everything copied above is already its own; these are new and empty. All
# databases live in /data (CDM_DATA_DIR), where the entrypoint also registers the bootstrap key.
RUN mkdir -p /app/experiments /data /home/cdmuser/.cache/huggingface \
    && chown cdmuser:cdmuser /app /app/experiments /data /home/cdmuser /home/cdmuser/.cache /home/cdmuser/.cache/huggingface

USER cdmuser

EXPOSE 8000

# Python-native healthcheck without external curl or build tools
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/v1/health')" || exit 1

ENTRYPOINT ["python", "scripts/docker_entrypoint.py"]
# Run API server
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
