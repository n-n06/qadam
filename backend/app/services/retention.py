"""Retention of recordings (ST15): audio is deleted AUDIO_RETENTION_DAYS after its transcript was made.

Transcripts, drafts and tasks stay. Files that no meeting refers to (a replaced upload, a recorder's side file) are
deleted by their own age. Runs at startup and once a day, see main.py.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from sqlmodel import Session, select

from ..config import get_settings
from ..db import engine
from ..models import Meeting, utcnow

log = logging.getLogger("qadam.retention")


def _naive(moment: datetime) -> datetime:
    return moment.replace(tzinfo=None)  # all of them are UTC, SQLite returns them without the zone


def purge_recordings(now: Optional[datetime] = None) -> int:
    """Delete what is past its time and return the number of deleted recordings."""
    settings = get_settings()
    if settings.audio_retention_days <= 0:
        return 0
    cutoff = _naive(now or utcnow()) - timedelta(days=settings.audio_retention_days)
    removed = 0
    with Session(engine) as session:
        with_audio = select(Meeting).where(Meeting.audio_path.is_not(None))
        for meeting in session.exec(with_audio).all():
            # No transcript (it failed, or the meeting is older than this column): count from the meeting itself.
            since = meeting.transcribed_at or meeting.ended_at or meeting.created_at
            if meeting.status in ("live", "processing") or _naive(since) > cutoff:
                continue
            Path(meeting.audio_path).unlink(missing_ok=True)
            meeting.audio_path = None
            session.add(meeting)
            session.commit()
            removed += 1
        in_use = {Path(m.audio_path).name for m in session.exec(with_audio).all()}
    for file in Path(settings.recordings_dir).glob("*"):
        if file.is_file() and file.name not in in_use:
            if _naive(datetime.fromtimestamp(file.stat().st_mtime, timezone.utc)) <= cutoff:
                file.unlink()
                removed += 1
    if removed:
        log.info("Deleted %d recordings older than %d days", removed, settings.audio_retention_days)
    return removed
