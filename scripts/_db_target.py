"""Check, for maintenance scripts, that the configured database is really there.

With Docker Compose the live database is in a volume and is visible only inside
the containers (``/data/app.db``). Run on the host, a script falls back to
``./app.db``: SQLite would create an empty file there and the script would fail
on a missing table, or, if an old copy is lying around, change that copy and
report success while the site stays as it was. ``require_database`` stops the
script before it opens anything and prints the command that reaches the live
database.

Usage (in a script run as ``python3 scripts/<name>.py``):
    from _db_target import require_database
    ...
    require_database()          # before the first SessionLocal()
"""
from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path
from typing import List, Optional

from backup_db import sqlite_path_from_url

EXIT_NO_DATABASE = 2


def missing_database_file(url: str) -> Optional[Path]:
    """Return the SQLite file ``url`` names if that file does not exist.

    Args:
        url: The configured SQLAlchemy database URL.

    Returns:
        The absolute path of the missing file, or ``None`` when the file exists
        or the URL is not a file-based SQLite URL (nothing to check then).
    """
    try:
        path = sqlite_path_from_url(url)
    except ValueError:
        return None
    return None if path.is_file() else Path(os.path.abspath(path))


def container_command(argv: List[str]) -> str:
    """Return the command that runs the same script inside the ``web`` container.

    Args:
        argv: The script's own ``sys.argv``.

    Returns:
        A shell command line, with the script's arguments quoted.
    """
    script = f"scripts/{Path(argv[0]).name}"
    return shlex.join(["docker", "compose", "exec", "web", "python3", script, *argv[1:]])


def require_database() -> None:
    """Stop the script if the configured database file does not exist.

    Reads ``settings.DATABASE_URL``, so the ``app`` package must be importable.

    Raises:
        SystemExit: With status 2 and an explanation on stderr when the file is
            missing.
    """
    from app.config import settings

    missing = missing_database_file(settings.DATABASE_URL)
    if missing is None:
        return
    print(
        f"DB 파일이 없습니다: {missing}\n"
        "운영 DB 는 Docker 볼륨에 있어 컨테이너 안에서만 보입니다. 이렇게 실행하세요:\n"
        f"    {container_command(sys.argv)}",
        file=sys.stderr,
    )
    raise SystemExit(EXIT_NO_DATABASE)
