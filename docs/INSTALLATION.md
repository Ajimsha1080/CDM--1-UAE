# CDM-1 Dependency and Installation Guide

## 1. System Requirements

### Hardware Requirements
- **CPU**: x86_64 or ARM64 architecture with AVX2 instruction support. Minimum 4 physical cores recommended.
- **RAM**: Minimum 8 GB system RAM.
- **Disk Space**: ~500 MB.
- **GPU**: not needed. The per-workflow networks are small and train on CPU.

### Software Environment
- **Operating System**: Linux (Ubuntu 22.04+ / Debian 12+), macOS (13+ Ventura / 14+ Sonoma), or Windows 10/11 (PowerShell 7+ / WSL2).
- **Python Version**: Python 3.10 to Python 3.14 (Verified on Python 3.14.0).
- **C Compiler**: Standard C build essentials (optional, only for building specific C extensions).

---

## 2. Installation Procedures

### Step 1: Clone Repository & Set Up Virtual Environment

```bash
# Clone the repository
git clone https://github.com/Ajimsha1080/CDM--1-UAE.git
cd CDM--1-UAE

# Create an isolated Python virtual environment
python -m venv .venv

# Activate the virtual environment
# On Linux/macOS:
source .venv/bin/activate
# On Windows (PowerShell):
.venv\Scripts\Activate.ps1
# On Windows (Command Prompt):
.venv\Scripts\activate.bat
```

### Step 2: Install Core Dependencies

#### Option A: Exact Pinned Dependencies (Recommended for Production)
```bash
pip install --upgrade pip setuptools wheel
pip install -r requirements-lock.txt
```

#### Option B: Standard Dependency Ranges (Recommended for Development)
```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### Step 3: Verify Environment Consistency
Confirm all package requirements are satisfied without conflicts:
```bash
python -m pip check
# Expected output: No broken requirements found.

python -m compileall -q .
# Expected output: (silent, exit code 0)
```

---

## 3. No Model Download

CDM ships no pretrained network, so there are no weights to download. The decision core is rules; each workflow
trains its own small network from its decided cases (`POST /v1/workflows/{name}/neural/train`).

### A text encoder, to match text by meaning

**The Docker image includes one and turns it on:** `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`,
pinned to revision `e8f8c211` and checked against its file hashes when the image is built. It reads Arabic, English
and about 50 other languages, and matches an Arabic message to an English one with the same meaning. To build without
it, pass `--build-arg TEXT_ENCODER=`; to turn it off in a running container, set `CDM_TEXT_ENCODER=` (empty). The
`Dockerfile` also lists the build arguments for the English-only `sentence-transformers/all-MiniLM-L6-v2` (22.7M
parameters against 118M, about twice as fast per text), the image's encoder before Arabic support.

Outside Docker it is off unless you name one; CDM then compares texts by their words (hashed words). To compare them
by meaning, name a Hugging Face encoder, and pin it to one exact version with `CDM_TEXT_ENCODER_REVISION` (a commit
id from the model's Hugging Face page), as the Docker image does. Without the pin, a download takes whatever the
model's main branch has that day. The revision becomes part of the name a network records, so a network trained on
one version is never scored with another.

```bash
export CDM_TEXT_ENCODER=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
export CDM_TEXT_ENCODER_REVISION=e8f8c211226b894fcb81acc59f3b34ba3efd5f42   # the version the Docker image uses
export CDM_TEXT_ENCODER_DOWNLOAD=1                                          # once, to fetch it; otherwise local files only
```

It is then used for memory search, by the per-workflow networks trained after it loads, and, if you also set them,
for `CDM_SEMANTIC_PRECEDENTS=1` (past cases) and `CDM_SEMANTIC_DOC_SEARCH=1` (documents). `GET /v1/diagnostics`
shows `model.text_encoder`: the model, or why it did not load (the server then keeps using hashed words).

A network records the encoder it was trained with, so after you change encoder, each workflow's network is retrained
(in the background, once an approver has trained it).

For Emirati customers, `CDM_NETWORK_DIALECT_READING=1` gives the per-workflow networks a dialect reader: the encoder
reads each message with its Emirati words put in formal Arabic (`cdm/language.py` `emirati_to_formal`), next to the
message's own words. It needs a text encoder; like the encoder, it is on in the Docker image (set it to `0` to turn it
off) and off outside Docker unless set. Turned on, each network retrains with it at its
next decided case, and the network in use keeps scoring until then. [ARABIC_LEARNING_CHECK.md](ARABIC_LEARNING_CHECK.md)
measures it on made-up cases; check it on your own reviewed cases before relying on it.

Which encoder is best depends on the domain and the language. On AI-made English messages of three domains
([TEXT_ENCODERS.md](TEXT_ENCODERS.md)) the multilingual encoder and MiniLM came out level overall, each ahead in some
domains, and ModernBERT-base (149M, about ten times slower than MiniLM) led on access requests. On Arabic, only the
multilingual encoder reads meaning well:

```bash
python scripts/measure_arabic_encoders.py   # how each encoder reads twelve made-up Arabic messages
```

Before turning one on, measure it on your own reviewed cases:

```bash
python scripts/export_reviewed_facts.py --workflow loan_hardship --output reviewed.jsonl
# split it into older (train) and newer (test) cases, then:
python scripts/measure_text_encoders.py --train train.jsonl --test test.jsonl --out my_encoders.md
```

### An LLM for answers from documents

Workflows and agent runs use a tenant's own LLM, or the server's (`GROQ_API_KEY`), whenever one is set. Answers from
`/v1/cognitive/process` use one only when this is also set:

```bash
export CDM_LLM_COGNITION=1   # the LLM reads questions and phrases answers from the documents found
export CDM_MAX_UPLOAD_MB=10   # largest document upload, 1 to 50 (default 10)
```

Without it, an answer quotes the most relevant passage of the tenant's documents as it is, or says nothing was found.

---

## 4. Verification and Automated Testing

Execute the test suite to verify full functionality:

```bash
# Verify test collection
pytest --collect-only -q

# Execute standard test suite (zero skips required)
pytest -rs --strict-markers -m "not requires_docker" --junitxml=test-results.xml

# Enforce zero-skips gate
python scripts/check_no_skips.py test-results.xml
```

---

## 5. Starting the Service

### Development Mode
```bash
export CDM_ENV=development
python -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

### Production Mode
```bash
export CDM_ENV=production
export CDM_HMAC_SECRET=<at least 32 bytes, from your secret store>
python -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 4
```

Verify operational health:
```bash
# Liveness probe
curl -s http://localhost:8000/v1/health

# Readiness probe
curl -s http://localhost:8000/v1/ready
```

## Backup and restore

`scripts/backup.py` copies everything CDM saves (cases, decisions, keys, documents, networks, the audit trail) into one
zip, while CDM runs. Make one every day and keep it on another computer or disk.

```bash
# Docker (docker-compose.yml)
docker exec cdm-1-api python scripts/backup.py backup --out /tmp/cdm-backup.zip
docker cp cdm-1-api:/tmp/cdm-backup.zip ./cdm-backup-$(date +%F).zip
docker exec cdm-1-api rm /tmp/cdm-backup.zip

# Docker: restore into an EMPTY data volume (a new server, or after the old volume is gone), then start CDM
docker compose run --rm --no-deps -T --entrypoint sh cdm-api \
  -c "cat > /tmp/b.zip && python scripts/backup.py restore /tmp/b.zip --to /data" < cdm-backup.zip
docker compose up -d

# Without Docker
python scripts/backup.py backup --data-dir experiments --out cdm-backup.zip

# Restore into a new folder (every file is checked), then start CDM with CDM_DATA_DIR set to it
python scripts/backup.py restore cdm-backup.zip --to restored-data
```

The zip is **not encrypted** and holds customers' messages: keep it private. `CDM_HMAC_SECRET` and `CDM_SECRETS_KEY` are not
in it; keep them separately, or the audit trail and tenants' LLM keys cannot be read after a restore. A case erased after a
backup was made is still in that backup.
