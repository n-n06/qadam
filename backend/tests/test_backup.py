"""Backup with a tested restore (ST15, MVP 1 criterion M5): the data is really lost and really comes back."""
import io
import os
import sys
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlmodel import SQLModel

from app import backup
from app.config import get_settings
from app.db import engine

# app.backup copies a SQLite database; on Postgres deploy/stand/backup.sh uses pg_dump (deploy/stand/test.sh).
sqlite_only = pytest.mark.skipif(
    not get_settings().database_url.startswith("sqlite"), reason="SQLite backup; Postgres is backed up with pg_dump"
)


def archive(create) -> bytes:
    out = io.BytesIO()
    create(out)
    return out.getvalue()


@pytest.fixture()
def recording():
    path = Path(get_settings().recordings_dir) / "call-backup.ogg"
    path.parent.mkdir(parents=True, exist_ok=True)  # do not rely on an earlier test having made the folder
    path.write_bytes(os.urandom(300_000))
    yield path
    path.unlink(missing_ok=True)


@sqlite_only
def test_a_lost_database_comes_back(client):
    draft = client.get("/api/drafts").json()[0]
    client.post(f"/api/drafts/{draft['id']}/approve")
    tasks, log = client.get("/api/tasks").json(), client.get("/api/audit").json()
    copy = archive(backup.create_db)

    SQLModel.metadata.drop_all(engine)
    engine.dispose()
    found = backup.restore(io.BytesIO(copy))

    assert found["tasks"] == len(tasks) == 4 and found["users"] == 3
    assert client.get("/api/tasks").json() == tasks
    assert client.get("/api/audit").json() == log and log  # the newer tables are in the copy too


def test_lost_recordings_come_back_and_newer_ones_stay(recording):
    content = recording.read_bytes()
    copy = archive(backup.create_recordings)
    newer = recording.with_name("call-newer.ogg")
    newer.write_bytes(b"recorded after the backup")
    recording.unlink()
    try:
        assert backup.restore(io.BytesIO(copy))["recordings"] >= 1
        assert recording.read_bytes() == content
        assert newer.exists() and not list(recording.parent.glob("*.part"))
    finally:
        newer.unlink()


@sqlite_only
def test_verify_reads_everything_and_changes_nothing(client, recording):
    before = client.get("/api/tasks").json()
    db, recordings = archive(backup.create_db), archive(backup.create_recordings)
    client.post("/api/tasks", json={"title": "После копии"})
    recording.unlink()

    assert backup.verify(io.BytesIO(db))["tasks"] == len(before)
    assert backup.verify(io.BytesIO(recordings))["recordings"] >= 1
    assert len(client.get("/api/tasks").json()) == len(before) + 1 and not recording.exists()


def foreign_archive() -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        tar.addfile(tarfile.TarInfo("notes.txt"))
    return out.getvalue()


@sqlite_only
@pytest.mark.parametrize("damage", ["cut", "cut-at-the-end", "not-an-archive", "empty", "foreign"])
def test_a_bad_archive_is_refused_and_the_live_data_stays(client, damage):
    good = archive(backup.create_db)
    bad = {
        "cut": good[: len(good) // 2],
        "cut-at-the-end": good[:-4],  # the last bytes are gzip's checksum
        "not-an-archive": b"<html>404</html>",
        "empty": b"",
        "foreign": foreign_archive(),
    }[damage]
    tasks = client.get("/api/tasks").json()
    for use in (backup.verify, backup.restore):
        with pytest.raises(backup.BackupError):
            use(io.BytesIO(bad))
    assert client.get("/api/tasks").json() == tasks


@sqlite_only
def test_command_line_reports_success_and_failure(client, monkeypatch, capsys):
    def run(command: str, data: bytes) -> int:
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(data)))
        return backup.main([command])

    assert run("verify", archive(backup.create_db)) == 0
    assert "tasks 3" in capsys.readouterr().err
    assert run("verify", b"junk") == 1
    assert "damaged" in capsys.readouterr().err
