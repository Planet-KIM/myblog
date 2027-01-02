"""Periodic snapshots of the SQLite database, for the ``db-backup`` compose service.

The live database sits in a Docker volume, outside the synced project folder, so
it is no longer copied anywhere by itself. This script keeps dated snapshots in a
folder that is synced (``backups/`` in the project):

    app-20270102-031500.db   (UTC time the snapshot was taken)

How a snapshot is made:
    1. The live file is opened read-only and copied with SQLite's online backup
       API, which gives a consistent copy even while the site is writing.
    2. The copy is built on the container's own disk and must pass
       ``PRAGMA integrity_check`` before it is kept.
    3. It is then placed in the backup folder under a temporary name and renamed,
       so a half-written file never carries a snapshot's name.
    4. Only the newest ``--keep`` snapshots made by this script are kept. Other
       files in the folder are never touched.

Usage:
    python scripts/backup_db.py --once                 # one snapshot, then exit
    python scripts/backup_db.py --interval-hours 24    # run forever (compose service)

The source is ``--source`` or, when omitted, the file named by ``DATABASE_URL``.

Restore (with the site stopped): copy a snapshot over the live file and remove any
journal left beside it (a journal belongs to the old file and must not be applied
to the restored one), e.g.
    docker compose stop web celery-worker
    docker compose run --rm --no-deps --entrypoint sh web \
        -c "cp /app/backups/app-<stamp>.db /data/app.db && rm -f /data/app.db-journal"
    docker compose up -d --no-deps web celery-worker
"""
from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

SNAPSHOT_PREFIX = "app-"
SNAPSHOT_SUFFIX = ".db"
STAMP_FORMAT = "%Y%m%d-%H%M%S"
PARTIAL_SUFFIX = ".partial"
SQLITE_URL_PREFIX = "sqlite:///"
BUSY_TIMEOUT_SECONDS = 30
RETRY_AFTER_FAILURE_SECONDS = 15 * 60
LONGEST_SLEEP_SECONDS = 60 * 60


def sqlite_path_from_url(url: str) -> Path:
    """Return the file a ``sqlite:///`` URL points at.

    Args:
        url: A SQLAlchemy SQLite URL such as ``sqlite:////data/app.db``
            (absolute) or ``sqlite:///./app.db`` (relative).

    Returns:
        The database file path.

    Raises:
        ValueError: If the URL is not a file-based SQLite URL.
    """
    if not url.startswith(SQLITE_URL_PREFIX) or url == SQLITE_URL_PREFIX:
        raise ValueError(f"not a file-based SQLite URL: {url!r}")
    return Path(url[len(SQLITE_URL_PREFIX):])


def snapshot_time(path: Path) -> Optional[datetime]:
    """Return the UTC time encoded in a snapshot's name, or ``None`` for other files.

    Args:
        path: A file in the backup folder.

    Returns:
        The time the snapshot was taken, or ``None`` if the name is not one this
        script writes.
    """
    name = path.name
    if not (name.startswith(SNAPSHOT_PREFIX) and name.endswith(SNAPSHOT_SUFFIX)):
        return None
    stamp = name[len(SNAPSHOT_PREFIX):-len(SNAPSHOT_SUFFIX)]
    try:
        return datetime.strptime(stamp, STAMP_FORMAT).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def list_snapshots(folder: Path) -> List[Path]:
    """Return this script's snapshots in ``folder``, oldest first.

    Args:
        folder: The backup folder. A missing folder counts as empty.

    Returns:
        Snapshot paths ordered by the time in their names.
    """
    if not folder.is_dir():
        return []
    dated = [(snapshot_time(path), path) for path in folder.iterdir() if path.is_file()]
    return [path for taken, path in sorted((t, p) for t, p in dated if t is not None)]


def seconds_until_due(folder: Path, interval_seconds: float, now: datetime) -> float:
    """Return how long to wait before the next snapshot is due.

    Args:
        folder: The backup folder.
        interval_seconds: Wanted time between snapshots.
        now: The current UTC time.

    Returns:
        Seconds to wait; 0 when a snapshot is due now (none yet, or the newest
        is older than the interval).
    """
    snapshots = list_snapshots(folder)
    if not snapshots:
        return 0.0
    age = (now - snapshot_time(snapshots[-1])).total_seconds()
    return max(0.0, interval_seconds - age)


def copy_database(source: Path, target: Path) -> None:
    """Copy the live database into ``target`` and verify the copy.

    The source is opened read-only, so this can never change the live file.

    Args:
        source: The live database file.
        target: Where to build the copy (must not exist yet).

    Raises:
        sqlite3.Error: If the source cannot be read.
        RuntimeError: If the copy fails its integrity check.
    """
    live = sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=BUSY_TIMEOUT_SECONDS)
    copy = sqlite3.connect(target)
    try:
        live.backup(copy)
        verdict = copy.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        copy.close()
        live.close()
    if verdict != "ok":
        raise RuntimeError(f"snapshot failed its integrity check: {verdict}")


def take_snapshot(source: Path, folder: Path, now: datetime) -> Path:
    """Write one verified snapshot of ``source`` into ``folder``.

    Args:
        source: The live database file.
        folder: The backup folder; created if missing.
        now: The current UTC time, used for the snapshot's name.

    Returns:
        The path of the new snapshot.

    Raises:
        FileNotFoundError: If the source does not exist.
        sqlite3.Error: If the source cannot be read.
        RuntimeError: If the copy fails its integrity check.
    """
    if not source.is_file():
        raise FileNotFoundError(f"database not found: {source}")
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / f"{SNAPSHOT_PREFIX}{now.strftime(STAMP_FORMAT)}{SNAPSHOT_SUFFIX}"
    partial = final.with_name(final.name + PARTIAL_SUFFIX)
    with tempfile.TemporaryDirectory() as workdir:
        built = Path(workdir) / "snapshot.db"
        copy_database(source, built)
        shutil.copyfile(built, partial)
    os.replace(partial, final)
    return final


def prune_snapshots(folder: Path, keep: int) -> List[Path]:
    """Delete this script's oldest snapshots so that at most ``keep`` remain.

    Args:
        folder: The backup folder.
        keep: How many of the newest snapshots to keep (at least 1).

    Returns:
        The paths that were deleted.
    """
    snapshots = list_snapshots(folder)
    surplus = snapshots[:max(0, len(snapshots) - max(1, keep))]
    for path in surplus:
        path.unlink()
    return surplus


def run_once(source: Path, folder: Path, keep: int) -> Path:
    """Take a snapshot, prune old ones and report both on stdout.

    Args:
        source: The live database file.
        folder: The backup folder.
        keep: How many snapshots to keep.

    Returns:
        The path of the new snapshot.
    """
    snapshot = take_snapshot(source, folder, datetime.now(timezone.utc))
    removed = prune_snapshots(folder, keep)
    print(
        f"[db-backup] saved {snapshot.name} ({snapshot.stat().st_size} bytes, integrity ok); "
        f"removed {len(removed)} old, {len(list_snapshots(folder))} kept",
        flush=True,
    )
    return snapshot


def run_forever(source: Path, folder: Path, keep: int, interval_seconds: float) -> None:
    """Take a snapshot whenever one is due, and keep going after a failure.

    Args:
        source: The live database file.
        folder: The backup folder.
        keep: How many snapshots to keep.
        interval_seconds: Wanted time between snapshots.
    """
    while True:
        wait = seconds_until_due(folder, interval_seconds, datetime.now(timezone.utc))
        if wait > 0:
            time.sleep(min(wait, LONGEST_SLEEP_SECONDS))
            continue
        try:
            run_once(source, folder, keep)
        except Exception as exc:  # noqa: BLE001 - the service must outlive one bad run
            print(f"[db-backup] snapshot failed, retrying later: {exc!r}", flush=True)
            time.sleep(RETRY_AFTER_FAILURE_SECONDS)


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse the command line.

    Args:
        argv: Arguments without the program name.

    Returns:
        The parsed options.
    """
    parser = argparse.ArgumentParser(description="Keep dated snapshots of the SQLite database.")
    parser.add_argument("--source", help="database file (default: the file named by DATABASE_URL)")
    parser.add_argument("--dest", default="backups", help="folder for snapshots (default: backups)")
    parser.add_argument("--keep", type=int, default=14, help="snapshots to keep (default: 14)")
    parser.add_argument("--interval-hours", type=float, default=24.0, help="hours between snapshots")
    parser.add_argument("--once", action="store_true", help="take one snapshot and exit")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the backup once or as a long-lived service.

    Args:
        argv: Arguments without the program name; defaults to ``sys.argv[1:]``.

    Returns:
        Process exit status: 0 on success, 1 if a one-off snapshot failed.
    """
    args = parse_args(sys.argv[1:] if argv is None else argv)
    source = Path(args.source) if args.source else sqlite_path_from_url(os.environ.get("DATABASE_URL", ""))
    folder = Path(args.dest)
    if args.once:
        try:
            run_once(source, folder, args.keep)
        except Exception as exc:  # noqa: BLE001 - report any failure as a non-zero exit
            print(f"[db-backup] snapshot failed: {exc!r}", file=sys.stderr)
            return 1
        return 0
    print(f"[db-backup] every {args.interval_hours}h from {source} to {folder}, keeping {args.keep}", flush=True)
    run_forever(source, folder, args.keep, args.interval_hours * 3600)
    return 0


if __name__ == "__main__":
    sys.exit(main())
