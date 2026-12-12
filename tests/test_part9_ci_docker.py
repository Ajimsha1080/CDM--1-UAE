"""Regression tests for Part 9: CI, Docker bootstrap, and dependency pins."""

import hashlib
import os
import sqlite3
from pathlib import Path

from scripts.docker_entrypoint import bootstrap_api_key


def test_docker_entrypoint_bootstraps_api_key_idempotently(tmp_path, monkeypatch):
    db_path = tmp_path / "api_keys.sqlite"
    raw_key = "cdm_test_bootstrap_key_123456"
    key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    monkeypatch.setenv("CDM_KEY_DB", str(db_path))
    monkeypatch.setenv("CDM_BOOTSTRAP_API_KEY_HASH", key_hash)
    monkeypatch.setenv("CDM_BOOTSTRAP_TENANT_ID", "prod_tenant")
    monkeypatch.setenv("CDM_BOOTSTRAP_ROLE", "approver")

    bootstrap_api_key()
    bootstrap_api_key()  # Idempotent second call

    with sqlite3.connect(str(db_path)) as conn:
        rows = conn.execute(
            "SELECT key_hash, tenant_id, role, revoked FROM api_keys"
        ).fetchall()

    assert len(rows) == 1
    assert rows[0] == (key_hash, "prod_tenant", "approver", 0)


def test_ci_uses_bearer_auth_and_lfs_checkout():
    ci_text = Path(".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "Authorization: Bearer $RAW_KEY" in ci_text
    assert "X-API-Key:" not in ci_text
    assert "lfs: true" in ci_text


def test_dockerfile_sets_entrypoint():
    dockerfile_text = Path("Dockerfile").read_text(encoding="utf-8")
    assert "scripts/docker_entrypoint.py" in dockerfile_text
    assert "ENTRYPOINT" in dockerfile_text

    compose_text = Path("docker-compose.yml").read_text(encoding="utf-8")
    assert "CDM_BOOTSTRAP_API_KEY_HASH" in compose_text
    assert "CDM_HMAC_SECRET" in compose_text


def test_docker_entrypoint_runs_as_a_script_from_any_folder(tmp_path):
    """As in the container: run as a program (only scripts/ on the path), not imported from the project folder."""
    import subprocess
    import sys

    db_path = tmp_path / "api_keys.sqlite"
    key_hash = hashlib.sha256(b"cdm_test_bootstrap_key_654321").hexdigest()
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env.update(CDM_KEY_DB=str(db_path), CDM_BOOTSTRAP_API_KEY_HASH=key_hash)
    script = Path("scripts/docker_entrypoint.py").resolve()
    done = subprocess.run([sys.executable, str(script), sys.executable, "-c", "pass"], cwd=tmp_path, env=env,
                          capture_output=True, text=True, timeout=120)
    assert "No module named 'api'" not in done.stderr
    with sqlite3.connect(str(db_path)) as conn:
        assert conn.execute("SELECT key_hash FROM api_keys").fetchall() == [(key_hash,)]


def test_the_image_keeps_its_databases_in_one_folder_and_copies_files_once():
    dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
    # The entrypoint registers the bootstrap key in /data; the server must look there too, not in experiments/
    assert "CDM_DATA_DIR=/data" in dockerfile
    # A recursive chown after copying the libraries wrote a second full copy of them into the image
    commands = [line for line in dockerfile.splitlines() if not line.lstrip().startswith("#")]
    assert not any("chown -R" in line for line in commands)
    assert "COPY --chown=cdmuser:cdmuser --from=builder /root/.local" in dockerfile
