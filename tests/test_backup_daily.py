"""The daily backup keeps the newest N backups and never touches a file it did not make."""
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import backup_daily  # noqa: E402


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    with sqlite3.connect(data / "cases.sqlite") as conn:
        conn.execute("CREATE TABLE t (x INTEGER)")
        conn.execute("INSERT INTO t VALUES (1)")
    monkeypatch.setenv("CDM_DATA_DIR", str(data))
    return data


def test_keeps_the_newest_backups_and_leaves_other_files_alone(data_dir, tmp_path):
    out = tmp_path / "backups"
    out.mkdir()
    old = [out / f"cdm-backup-2026-01-0{i}_000000.zip" for i in range(1, 4)]
    for f in old:
        f.write_bytes(b"old")
    keep_me = out / "notes.txt"
    keep_me.write_text("not a backup")
    not_ours = out / "cdm-backup-2020-01-01_000000.tar"
    not_ours.write_bytes(b"other")

    assert backup_daily.once(str(out), keep=2)

    zips = sorted(f.name for f in out.glob("cdm-backup-*.zip"))
    assert len(zips) == 2 and zips[0] == old[2].name  # the newest old one, and the one just made
    assert keep_me.exists() and not_ours.exists()
    log = (out / "backup-log.txt").read_text(encoding="utf-8")
    assert " OK cdm-backup-" in log and log.count("removed ") == 2


def test_a_failed_backup_removes_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("CDM_DATA_DIR", str(tmp_path / "missing"))
    out = tmp_path / "backups"
    out.mkdir()
    old = out / "cdm-backup-2026-01-01_000000.zip"
    old.write_bytes(b"old")

    assert not backup_daily.once(str(out), keep=1)
    assert old.exists()
    assert " FAILED cdm-backup-" in (out / "backup-log.txt").read_text(encoding="utf-8")
