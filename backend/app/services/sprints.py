"""Which sprint an unplanned task belongs to, judging by its due date (US13, ST25)."""
from __future__ import annotations

from typing import Optional

from sqlmodel import Session, select

from ..models import Sprint, Task, utcnow


def suggest_sprint(session: Session, task: Task) -> Optional[Sprint]:
    """The current or upcoming sprint that contains the task's due date, or None.

    Never a guess: a task whose due date is "not specified" or vague ("на следующей неделе") has no `due_date`
    and stays unplanned. Computed on every read, so it follows later changes of the due date and of the sprints.
    """
    if task.sprint_id is not None or task.due_date is None or task.status == "done":
        return None
    return session.exec(
        select(Sprint).where(
            Sprint.team_id == task.team_id,  # only the task's own team's sprints
            Sprint.start_date <= task.due_date,
            Sprint.end_date >= task.due_date,
            Sprint.end_date >= utcnow().date(),  # nothing new can be planned into a finished sprint
        )
    ).first()
