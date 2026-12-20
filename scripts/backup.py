"""Backs up and restores everything CDM saves: cases, decisions, keys, documents, networks and the audit trail.

    python scripts/backup.py backup --out cdm-backup.zip           # CDM may keep running
    python scripts/backup.py restore cdm-backup.zip --to new-data  # into a new or empty folder, then start CDM on it

The data folder is CDM_DATA_DIR (default: experiments), or --data-dir. Databases are copied with SQLite's own backup,
which is consistent while CDM writes to them; each is checked, and restore checks every file against its SHA-256.
Files are copied one after another, so a decision saved during the backup may be in one file and not yet in another.

The zip is NOT encrypted and holds customers' messages: keep it on another disk, somewhere private. CDM_HMAC_SECRET and
CDM_SECRETS_KEY are not in it; keep them separately. Without them the audit trail cannot be verified and tenants' LLM
keys cannot be read.
"""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import zipfile
from contextlib import closing
from typing import Dict

MANIFEST = "cdm-backup.json"
SIDE_FILES = ("-wal", "-shm", "-journal")  # part of a database that is being written; its backup has them inside


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_database(path: str) -> bool:
    with open(path, "rb") as f:
        return f.read(16) == b"SQLite format 3\x00"


def _copy_database(source: str, target: str) -> None:
    with closing(sqlite3.connect(source, timeout=60)) as live, closing(sqlite3.connect(target)) as copy:
        live.backup(copy)
        copy.execute("PRAGMA journal_mode=DELETE")
        result = copy.execute("PRAGMA integrity_check").fetchone()[0]
    if result != "ok":
        raise RuntimeError(f"{source} is damaged: {result}")


def outside_data_dir(data_dir: str) -> list:
    """Databases that a CDM_..._DB setting puts outside the data folder: this backup would miss them."""
    root = os.path.realpath(data_dir) + os.sep
    return [f"{k}={v}" for k, v in sorted(os.environ.items())
            if k.startswith("CDM_") and k.endswith("_DB") and v and not os.path.realpath(v).startswith(root)]


def backup(data_dir: str, out: str) -> Dict[str, str]:
    """Writes the zip and returns {file: sha256}. The zip appears under its name only when it is complete."""
    if not os.path.isdir(data_dir):
        raise FileNotFoundError(f"No data folder at {data_dir}.")
    missed = outside_data_dir(data_dir)
    if missed:
        raise RuntimeError(f"Saved outside {data_dir}, so this backup would miss it: {', '.join(missed)}")
    if os.path.exists(out):
        raise FileExistsError(f"{out} exists already.")
    part = out + ".part"
    skip = {os.path.realpath(out), os.path.realpath(part)}
    files: Dict[str, str] = {}
    try:
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            copy = os.path.join(tmp, "copy")
            for folder, _, names in os.walk(data_dir):
                for name in sorted(names):
                    path = os.path.join(folder, name)
                    if os.path.realpath(path) in skip or os.path.islink(path):
                        continue
                    if name.endswith(SIDE_FILES) and os.path.exists(path[:path.rindex("-")]):
                        continue
                    if _is_database(path):
                        _copy_database(path, copy)
                    else:
                        shutil.copyfile(path, copy)
                    relative = os.path.relpath(path, data_dir).replace(os.sep, "/")
                    files[relative] = _sha256(copy)
                    z.write(copy, relative)
                    os.remove(copy)
            if not files:
                raise RuntimeError(f"{data_dir} is empty: nothing to back up.")
            z.writestr(MANIFEST, json.dumps({"made_at": time.time(), "files": files}, indent=1))
        os.replace(part, out)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return files


def restore(archive: str, to: str) -> Dict[str, str]:
    """Unpacks a backup into a new or empty folder; nothing is left there when a file does not match."""
    if os.path.exists(to) and os.listdir(to):
        raise FileExistsError(f"{to} is not empty. Restore into a new folder, so that no current data is overwritten.")
    created = not os.path.exists(to)
    os.makedirs(to, exist_ok=True)
    try:
        # Unpacked inside the folder itself: beside it, as for /data in the container, CDM may not write
        with tempfile.TemporaryDirectory(dir=to, prefix=".restore-") as tmp, zipfile.ZipFile(archive) as z:
            files = json.loads(z.read(MANIFEST))["files"]
            if set(z.namelist()) != set(files) | {MANIFEST}:
                raise RuntimeError("The backup does not hold the files it lists.")
            root = os.path.realpath(tmp) + os.sep
            for name, digest in files.items():
                path = os.path.realpath(os.path.join(tmp, name))
                if not path.startswith(root):
                    raise RuntimeError(f"Unsafe file name in the backup: {name}")
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with z.open(name) as source, open(path, "wb") as target:
                    shutil.copyfileobj(source, target)
                if _sha256(path) != digest:
                    raise RuntimeError(f"{name} does not match its checksum: the backup is damaged.")
            for name in os.listdir(tmp):
                shutil.move(os.path.join(tmp, name), os.path.join(to, name))
    except BaseException:
        if created and not os.listdir(to):
            os.rmdir(to)
        raise
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("backup")
    b.add_argument("--data-dir", default=os.environ.get("CDM_DATA_DIR", "experiments"))
    b.add_argument("--out", default=time.strftime("cdm-backup-%Y%m%d-%H%M%S.zip"))
    r = commands.add_parser("restore")
    r.add_argument("archive")
    r.add_argument("--to", required=True)
    args = parser.parse_args()
    try:
        if args.command == "backup":
            files = backup(args.data_dir, args.out)
            print(f"Backed up {len(files)} files to {args.out}. It is not encrypted: keep it somewhere private.")
        else:
            files = restore(args.archive, args.to)
            print(f"Restored and checked {len(files)} files in {args.to}. Start CDM with CDM_DATA_DIR set to it.")
    except (OSError, RuntimeError, KeyError, ValueError, sqlite3.Error, zipfile.BadZipFile) as e:
        print(f"FAILED: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
