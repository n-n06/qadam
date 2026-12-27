"""Sprints (F2, US13): name, dates and goal.

A task joins or leaves a sprint through PATCH /api/tasks/{id} (`sprint_id`), so the ownership rules and the
activity history of tasks apply to planning as well.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..db import get_session
from ..models import Sprint, Task, TaskEvent, User
from ..schemas import SprintCreate, SprintOut, SprintPatch
from ..scope import current_team_id, not_found_elsewhere
from ..security import require

router = APIRouter(prefix="/api/sprints", tags=["sprints"])


def _get_or_404(session: Session, sprint_id: int, team_id: int) -> Sprint:
    return not_found_elsewhere(session.get(Sprint, sprint_id), team_id, "Спринт не найден")


def _check_dates(session: Session, team_id: int, start: date, end: date, except_id: int | None = None) -> None:
    """Sprints of one team never overlap; other teams plan on their own calendar."""
    if end < start:
        raise HTTPException(422, "Дата окончания раньше даты начала")
    query = select(Sprint).where(Sprint.team_id == team_id, Sprint.start_date <= end, Sprint.end_date >= start)
    if except_id is not None:
        query = query.where(Sprint.id != except_id)
    other = session.exec(query).first()
    if other:
        raise HTTPException(409, f"Даты пересекаются со спринтом «{other.name}»")


@router.get("", response_model=list[SprintOut])
def list_sprints(
    session: Session = Depends(get_session),
    _: User = Depends(require("sprints.read")),
    team_id: int = Depends(current_team_id),
):
    return session.exec(select(Sprint).where(Sprint.team_id == team_id).order_by(Sprint.start_date.desc())).all()


@router.post("", response_model=SprintOut, status_code=201)
def create_sprint(
    body: SprintCreate,
    session: Session = Depends(get_session),
    user: User = Depends(require("sprints.manage")),
    team_id: int = Depends(current_team_id),
):
    _check_dates(session, team_id, body.start_date, body.end_date)
    sprint = Sprint(**body.model_dump(), team_id=team_id, created_by_id=user.id)
    session.add(sprint)
    session.commit()
    session.refresh(sprint)
    return sprint


@router.patch("/{sprint_id}", response_model=SprintOut)
def update_sprint(
    sprint_id: int,
    body: SprintPatch,
    session: Session = Depends(get_session),
    _: User = Depends(require("sprints.manage")),
    team_id: int = Depends(current_team_id),
):
    sprint = _get_or_404(session, sprint_id, team_id)
    data = body.model_dump(exclude_none=True)
    _check_dates(
        session,
        team_id,
        data.get("start_date", sprint.start_date),
        data.get("end_date", sprint.end_date),
        except_id=sprint.id,
    )
    for key, value in data.items():
        setattr(sprint, key, value)
    session.add(sprint)
    session.commit()
    session.refresh(sprint)
    return sprint


@router.delete("/{sprint_id}", status_code=204)
def delete_sprint(
    sprint_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require("sprints.manage")),
    team_id: int = Depends(current_team_id),
):
    """Tasks are never deleted with the sprint: they go back to the backlog as unplanned."""
    sprint = _get_or_404(session, sprint_id, team_id)
    for task in session.exec(select(Task).where(Task.sprint_id == sprint_id)).all():
        task.sprint_id = None
        session.add(task)
        session.add(TaskEvent(task_id=task.id, actor_id=user.id, text=f"Спринт «{sprint.name}» удалён, задача без спринта"))
    session.flush()  # detach the tasks before the row they point to disappears
    session.delete(sprint)
    session.commit()
