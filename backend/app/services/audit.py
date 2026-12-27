"""Review log (US14, ST23): old and new values for every edit, approval and rejection of an AI draft.

    before = snapshot(draft)
    ...change the draft...
    record(session, draft, user, "edit", before)
    session.commit()

`record` does not commit, so a decision and its log entry are saved together or not at all.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Literal

from sqlmodel import Session

from ..models import DraftAudit, DraftTask, User

AuditAction = Literal["edit", "approve", "reject"]

FIELDS = ("title", "description", "acceptance_criteria", "assignee_id", "due_text", "due_date", "priority", "status")


def snapshot(draft: DraftTask) -> dict[str, Any]:
    """JSON-ready copy of the fields a reviewer can change."""
    values = {field: getattr(draft, field) for field in FIELDS}
    return {field: value.isoformat() if isinstance(value, date) else value for field, value in values.items()}


def record(session: Session, draft: DraftTask, actor: User, action: AuditAction, before: dict[str, Any]) -> None:
    after = snapshot(draft)
    changes = [{"field": f, "old": before[f], "new": after[f]} for f in FIELDS if before[f] != after[f]]
    if not changes:  # "Сохранить" without touching anything is not an edit
        return
    session.add(
        DraftAudit(
            draft_id=draft.id,
            draft_title=draft.title,
            meeting_id=draft.meeting_id,
            task_id=draft.task_id,
            actor_id=actor.id,
            action=action,
            changes=changes,
        )
    )
