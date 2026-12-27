"""Backup and restore of everything Qadam stores: the database and the recordings (ST15).

    python -m app.backup create-db > db.tgz                  # safe while the app is running
    python -m app.backup create-recordings > recordings.tgz
    python -m app.backup verify < db.tgz                     # unpacks and checks an archive, touches nothing
    python -m app.backup restore < db.tgz                    # stop the app first

The database part is for SQLite (local runs). Production runs Postgres: deploy/stand/backup.sh copies it with pg_dump
and uses this module for the recordings only; the steps are in deploy/README.md.
"""
from __future__ import annotations

import argparse
import gzip
import os
import shutil
import sqlite3
import sys
import tarfile
import tempfile
import zlib
from contextlib import closing
from pathlib import Path
from typing import BinaryIO, Optional

from .config import get_settings

DB = "qadam.db"  # names inside an archive
RECORDINGS = "recordings"
SQLITE_EXTRAS = ("-wal", "-shm", "-journal")


class BackupError(RuntimeError):
    pass


def _sqlite_file() -> Optional[Path]:
    url = get_settings().database_url
    return Path(url.removeprefix("sqlite:///")) if url.startswith("sqlite:///") else None


def _database() -> Path:
    path = _sqlite_file()
    if path is None:
        raise BackupError("the database is not SQLite: back it up with pg_dump (deploy/stand/backup.sh)")
    return path


def _recordings() -> Path:
    folder = Path(get_settings().recordings_dir)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def create_db(out: BinaryIO) -> None:
    source = _database()
    if not source.exists():
        raise BackupError(f"{source} does not exist")
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / DB
        # SQLite's own online backup: a consistent copy even while the app is writing. Copying the file is not.
        with closing(sqlite3.connect(source)) as live, closing(sqlite3.connect(copy)) as target:
            live.backup(target)
        with tarfile.open(fileobj=out, mode="w|gz") as tar:
            tar.add(copy, DB)


def create_recordings(out: BinaryIO) -> None:
    folder = _recordings()
    with tarfile.open(fileobj=out, mode="w|gz") as tar:
        tar.add(folder, RECORDINGS, recursive=False)  # without any recording it is still a valid archive
        for file in sorted(folder.iterdir()):
            try:
                if file.is_file():
                    tar.add(file, f"{RECORDINGS}/{file.name}")
            except FileNotFoundError:
                continue  # deleted by the retention rule meanwhile


def _check_database(path: Path) -> dict[str, int]:
    with closing(sqlite3.connect(path)) as db:
        answer = db.execute("PRAGMA integrity_check").fetchone()[0]
        if answer != "ok":
            raise BackupError(f"the database in the archive is damaged: {answer}")
        return {t: db.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in ("users", "meetings", "tasks")}


def _unpack(archive: BinaryIO, database: Path, recordings: Optional[Path]) -> dict[str, int]:
    """Read the whole archive. The database goes to `database` and is checked, recordings go to the folder
    (None: they are only read). Returns what was found, e.g. {"users": 5, "meetings": 12, "tasks": 40}."""
    found: dict[str, int] = {}
    try:
        with gzip.open(archive) as gz, tarfile.open(fileobj=gz, mode="r|") as tar:
            for member in tar:
                folder, _, name = member.name.rpartition("/")
                if member.name == DB and member.isfile():
                    with tar.extractfile(member) as source, database.open("wb") as target:
                        shutil.copyfileobj(source, target)
                    found |= _check_database(database)
                elif member.name == RECORDINGS and member.isdir():
                    found.setdefault(RECORDINGS, 0)
                elif folder == RECORDINGS and member.isfile():
                    part = recordings / f"{name}.part" if recordings else Path(os.devnull)
                    with tar.extractfile(member) as source, part.open("wb") as target:
                        shutil.copyfileobj(source, target)
                    if recordings:
                        part.replace(recordings / name)
                    found[RECORDINGS] = found.get(RECORDINGS, 0) + 1
            while gz.read(1024 * 1024):  # to the very end: gzip checks the length and the checksum there
                pass
    except (tarfile.TarError, EOFError, zlib.error, gzip.BadGzipFile, sqlite3.DatabaseError) as exc:
        raise BackupError(f"the archive is damaged: {exc}") from exc
    if not found:
        raise BackupError("the archive has neither a Qadam database nor recordings")
    return found


def verify(archive: BinaryIO) -> dict[str, int]:
    with tempfile.TemporaryDirectory() as tmp:
        return _unpack(archive, Path(tmp) / DB, recordings=None)


def restore(archive: BinaryIO) -> dict[str, int]:
    """Replace the database and add the recordings. The live database is touched only after the new one passed the
    check, and is kept next to it as `*.before-restore`. On Postgres only recordings are restored here (the database:
    pg_restore, deploy/README.md)."""
    if _sqlite_file() is None:
        with tempfile.TemporaryDirectory() as tmp:
            found = _unpack(archive, Path(tmp) / DB, _recordings())
        if "users" in found:
            raise BackupError("this is a SQLite database archive, the database is Postgres: nothing was restored")
        return found
    live = _database()
    live.parent.mkdir(parents=True, exist_ok=True)
    incoming, previous = live.with_name(live.name + ".incoming"), live.with_name(live.name + ".before-restore")
    try:
        found = _unpack(archive, incoming, _recordings())
        if incoming.exists():
            for suffix in ("", *SQLITE_EXTRAS):  # a leftover journal would be replayed into the restored database
                old, kept = live.with_name(live.name + suffix), previous.with_name(previous.name + suffix)
                kept.unlink(missing_ok=True)
                if old.exists():
                    old.replace(kept)
            incoming.replace(live)
    finally:
        incoming.unlink(missing_ok=True)
    return found


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser("python -m app.backup", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("create-db", "create-recordings", "verify", "restore"))
    command = parser.parse_args(argv).command
    try:
        if command == "create-db":
            create_db(sys.stdout.buffer)
        elif command == "create-recordings":
            create_recordings(sys.stdout.buffer)
        else:
            found = (verify if command == "verify" else restore)(sys.stdin.buffer)
            print(f"{command}: ok, " + ", ".join(f"{k} {v}" for k, v in found.items()), file=sys.stderr)
    except BackupError as exc:
        print(f"{command}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
