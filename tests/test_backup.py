"""Backup and restore of CDM's data folder (scripts/backup.py)."""

import importlib.util
import os
import sqlite3
import zipfile
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("cdm_backup", Path(__file__).parent.parent / "scripts" / "backup.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


@pytest.fixture
def data(tmp_path, monkeypatch):
    for name in [k for k in os.environ if k.startswith("CDM_") and k.endswith("_DB")]:
        monkeypatch.delenv(name)
    folder = tmp_path / "data"
    (folder / "agent_runs").mkdir(parents=True)
    (folder / "agent_runs" / "run.jsonl").write_text("سطر", encoding="utf-8")
    return folder


def test_a_database_in_use_is_backed_up_whole_and_restored(data, tmp_path):
    live = sqlite3.connect(data / "cases.db")
    live.execute("PRAGMA journal_mode=WAL")
    live.execute("CREATE TABLE cases (text TEXT)")
    live.execute("INSERT INTO cases VALUES ('المكيف مب شغال')")
    live.commit()  # still only in the -wal file: copying cases.db alone would lose it
    assert (data / "cases.db-wal").stat().st_size > 0
    files = tool.backup(str(data), str(tmp_path / "b.zip"))
    live.close()
    assert set(files) == {"cases.db", "agent_runs/run.jsonl"}
    tool.restore(str(tmp_path / "b.zip"), str(tmp_path / "new"))
    back = sqlite3.connect(tmp_path / "new" / "cases.db")
    assert back.execute("SELECT text FROM cases").fetchall() == [("المكيف مب شغال",)]
    back.close()
    assert (tmp_path / "new" / "agent_runs" / "run.jsonl").read_text(encoding="utf-8") == "سطر"


def test_current_data_and_earlier_backups_are_never_overwritten(data, tmp_path):
    out = str(tmp_path / "b.zip")
    tool.backup(str(data), out)
    with pytest.raises(FileExistsError):
        tool.backup(str(data), out)
    with pytest.raises(FileExistsError):
        tool.restore(out, str(data))
    assert (data / "agent_runs" / "run.jsonl").exists()


def test_a_changed_backup_is_refused_and_leaves_nothing(data, tmp_path):
    out = str(tmp_path / "b.zip")
    tool.backup(str(data), out)
    with zipfile.ZipFile(out) as z:
        manifest = z.read(tool.MANIFEST)
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(tool.MANIFEST, manifest)
        z.writestr("agent_runs/run.jsonl", "changed")
    with pytest.raises(RuntimeError, match="checksum"):
        tool.restore(out, str(tmp_path / "new"))
    assert not (tmp_path / "new").exists()


def test_restore_writes_only_inside_the_folder(data, tmp_path, monkeypatch):
    """Found in the container: /data may be written to, the folder that holds it may not."""
    out = str(tmp_path / "b.zip")
    tool.backup(str(data), out)
    (tmp_path / "new").mkdir()
    used = []
    real = tool.tempfile.TemporaryDirectory
    monkeypatch.setattr(tool.tempfile, "TemporaryDirectory", lambda **kw: used.append(kw["dir"]) or real(**kw))
    tool.restore(out, str(tmp_path / "new"))
    assert used == [str(tmp_path / "new")] and os.listdir(tmp_path / "new") == ["agent_runs"]


def test_a_file_name_cannot_leave_the_folder(tmp_path):
    out = tmp_path / "b.zip"
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(tool.MANIFEST, '{"files": {"../outside.txt": "x"}}')
        z.writestr("../outside.txt", "x")
    with pytest.raises(RuntimeError, match="Unsafe"):
        tool.restore(str(out), str(tmp_path / "deep" / "new") if (tmp_path / "deep").mkdir() is None else "")
    assert not (tmp_path / "outside.txt").exists() and not (tmp_path / "deep" / "outside.txt").exists()


def test_a_database_kept_elsewhere_stops_the_backup(data, tmp_path, monkeypatch):
    monkeypatch.setenv("CDM_KEY_DB", str(tmp_path / "keys.sqlite"))
    with pytest.raises(RuntimeError, match="CDM_KEY_DB"):
        tool.backup(str(data), str(tmp_path / "b.zip"))
    assert not (tmp_path / "b.zip").exists()
