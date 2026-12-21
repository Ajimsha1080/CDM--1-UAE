"""Backs up CDM once a day into a folder, keeping the newest N backups: the backup service of deploy/.

    python scripts/backup_daily.py --to /backups --keep 30

Each backup is scripts/backup.py's zip. A line per attempt goes to backup-log.txt in the same folder. Only files this
script names (cdm-backup-*.zip) in that folder are ever removed, oldest first, and only after a new backup succeeded.
"""
import argparse
import datetime
import os
import subprocess
import sys
import time

PREFIX, SUFFIX = "cdm-backup-", ".zip"


def log(folder: str, line: str) -> None:
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(os.path.join(folder, "backup-log.txt"), "a", encoding="utf-8") as f:
        f.write(f"{stamp} {line}\n")
    print(f"{stamp} {line}", flush=True)


def once(folder: str, keep: int) -> bool:
    name = PREFIX + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d_%H%M%S") + SUFFIX
    out = os.path.join(folder, name)
    done = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "backup.py"), "backup", "--out", out])
    if done.returncode != 0:
        log(folder, f"FAILED {name}")
        return False
    log(folder, f"OK {name}")
    ours = sorted(f for f in os.listdir(folder) if f.startswith(PREFIX) and f.endswith(SUFFIX))
    for old in ours[:-keep]:
        os.remove(os.path.join(folder, old))
        log(folder, f"removed {old}, older than the newest {keep}")
    return True


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--to", required=True)
    a.add_argument("--keep", type=int, default=30)
    a.add_argument("--every-hours", type=float, default=24.0)
    a.add_argument("--first-after-seconds", type=float, default=60.0)
    a.add_argument("--once", action="store_true", help="one backup, then stop")
    args = a.parse_args()
    if args.keep < 1:
        sys.exit("--keep must be at least 1")
    os.makedirs(args.to, exist_ok=True)
    if args.once:
        sys.exit(0 if once(args.to, args.keep) else 1)
    time.sleep(args.first_after_seconds)
    while True:
        once(args.to, args.keep)
        time.sleep(args.every_hours * 3600)


if __name__ == "__main__":
    main()
