"""Recordings are deleted 30 days after the transcript, everything made from them stays (ST15)."""
import os
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.config import get_settings
from app.db import engine
from app.main import app
from app.models import Meeting, utcnow
from app.services import pipeline
from app.services.drafting import SegmentIn
from app.services.retention import purge_recordings
from app.services.transcription import TranscriptionResult


def ago(days: float):
    return utcnow() - timedelta(days=days)


def recording(name: str, days: float = 0) -> Path:
    path = Path(get_settings().recordings_dir) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"audio")
    os.utime(path, (ago(days).timestamp(),) * 2)
    return path


def meeting(audio: Path, **values) -> int:
    with Session(engine) as session:
        row = Meeting(**{"title": "Созвон", "status": "ready", "audio_path": str(audio), **values})
        session.add(row)
        session.commit()
        return row.id


def audio_path(meeting_id: int):
    with Session(engine) as session:
        return session.get(Meeting, meeting_id).audio_path


def test_audio_goes_30_days_after_the_transcript(anon):
    old, fresh = recording("old.ogg"), recording("fresh.ogg")
    old_id = meeting(old, created_at=ago(40), transcribed_at=ago(31))
    # An old meeting that was transcribed recently: the days count from the transcript.
    fresh_id = meeting(fresh, created_at=ago(40), transcribed_at=ago(29))
    assert purge_recordings() == 1
    assert not old.exists() and audio_path(old_id) is None
    assert fresh.exists() and audio_path(fresh_id) == str(fresh)
    assert purge_recordings(now=utcnow() + timedelta(days=2)) == 1 and not fresh.exists()


def test_failed_transcription_does_not_keep_the_audio_forever(anon):
    audio = recording("failed.ogg")
    meeting(audio, status="failed", created_at=ago(31))
    assert purge_recordings() == 1 and not audio.exists()


@pytest.mark.parametrize("status", ["live", "processing"])
def test_audio_in_use_is_never_deleted(anon, status):
    audio = recording(f"{status}.ogg", days=90)
    meeting(audio, status=status, created_at=ago(90))
    assert purge_recordings() == 0 and audio.exists()
    audio.unlink()


def test_files_without_a_meeting_go_by_their_age(anon):
    replaced, being_written = recording("replaced.ogg", days=31), recording("being-written.ogg")
    assert purge_recordings() == 1
    assert not replaced.exists() and being_written.exists()
    being_written.unlink()


def test_zero_days_keeps_everything(anon, monkeypatch):
    audio = recording("kept.ogg", days=400)
    monkeypatch.setattr(get_settings(), "audio_retention_days", 0)
    assert purge_recordings() == 0 and audio.exists()
    audio.unlink()


def test_the_app_deletes_old_audio_when_it_starts(anon):
    audio = recording("before-start.ogg", days=31)
    with TestClient(app):
        assert not audio.exists()


def test_transcript_and_drafts_outlive_the_audio(client, monkeypatch):
    result = TranscriptionResult([SegmentIn(0, None, "Нужно подготовить релиз.")], 60.0, "ru")
    monkeypatch.setattr(pipeline, "transcribe_file", lambda path: result)
    created = client.post("/api/meetings", json={"title": "Звонок"}).json()
    client.post(f"/api/meetings/{created['id']}/audio", files={"file": ("call.ogg", b"fake", "audio/ogg")})
    before = client.get(f"/api/meetings/{created['id']}").json()

    purge_recordings(now=utcnow() + timedelta(days=31))
    assert audio_path(created["id"]) is None
    after = client.get(f"/api/meetings/{created['id']}").json()
    assert after["segments"] == before["segments"] and after["drafts"] == before["drafts"]
    assert client.post(f"/api/meetings/{created['id']}/reprocess").status_code == 202  # needs the text only


def test_login_page_gets_the_support_contact_and_the_retention_rule(anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "support_contact", "Служба поддержки, доб. 100")
    health = anon.get("/api/health").json()  # no login: the page is needed most by those who cannot log in
    assert health["support"] == "Служба поддержки, доб. 100" and health["audio_retention_days"] == 30
