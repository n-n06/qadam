"""Backlog / board tasks (F1) with activity history (F3)."""
from typing import Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case
from sqlmodel import Session, func, select

from ..db import get_session
from ..models import Sprint, Task, TaskEvent, User, utcnow
from ..permissions import has_permission
from ..schemas import EventOut, TaskCreate, TaskDetail, TaskOut, TaskPatch
from ..scope import check_member, check_sprint, current_team_id, not_found_elsewhere
from ..security import require
from ..serializers import task_out
from ..services.rules import resolve_due_text

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

STATUS_LABEL = {"todo": "К выполнению", "in_progress": "В работе", "done": "Готово"}
PRIORITY_LABEL = {"high": "Высокий", "medium": "Средний", "low": "Низкий"}
# Backlog order: high, medium, low; within one priority the newest task first.
BACKLOG_ORDER = (case({"high": 0, "medium": 1, "low": 2}, value=Task.priority, else_=1), Task.number.desc())
DELIVERABLE_MAX = 1000


def _get_or_404(session: Session, task_id: int, team_id: int) -> Task:
    return not_found_elsewhere(session.get(Task, task_id), team_id, "Задача не найдена")


def _person(session: Session, user_id) -> str:
    user = session.get(User, user_id) if user_id else None
    return user.name if user else "не указан"


def _check_can_edit(user: User, task: Task) -> None:
    """Leads/admins edit any task; members only tasks assigned to them or created by them."""
    if has_permission(user.role, "tasks.update"):
        return
    if has_permission(user.role, "tasks.update_own") and user.id in (task.assignee_id, task.created_by_id):
        return
    raise HTTPException(403, "Менять эту задачу может исполнитель, автор или руководитель")


def _check_can_prioritize(user: User) -> None:
    """The order of the backlog is the Product Owner's call: leads and admins set priorities, members do not."""
    if not has_permission(user.role, "tasks.prioritize"):
        raise HTTPException(403, "Приоритет задаёт руководитель")


def _deliverable(value) -> Optional[str]:
    """A link to the result of the task, or None. Only http(s): the page shows it as a link people click."""
    url = (value or "").strip()
    if not url:
        return None
    try:
        parts = urlsplit(url)
        is_web = parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:  # e.g. a broken IPv6 address
        is_web = False
    if not is_web or len(url) > DELIVERABLE_MAX or any(c.isspace() for c in url):
        raise HTTPException(422, "Результат: нужна ссылка, которая начинается с https://")
    return url


def _sprint_name(session: Session, sprint_id) -> str:
    sprint = session.get(Sprint, sprint_id) if sprint_id else None
    return f"«{sprint.name}»" if sprint else "без спринта"


@router.get("", response_model=list[TaskOut])
def list_tasks(
    session: Session = Depends(get_session),
    _: User = Depends(require("tasks.read")),
    team_id: int = Depends(current_team_id),
):
    tasks = session.exec(select(Task).where(Task.team_id == team_id).order_by(*BACKLOG_ORDER)).all()
    return [task_out(session, t) for t in tasks]


@router.post("", response_model=TaskOut, status_code=201)
def create_task(
    body: TaskCreate,
    session: Session = Depends(get_session),
    user: User = Depends(require("tasks.create")),
    team_id: int = Depends(current_team_id),
):
    """Manual creation - the pilot fallback when the AI pipeline is unavailable."""
    check_member(session, body.assignee_id, team_id)
    check_sprint(session, body.sprint_id, team_id)
    if body.priority != "medium":
        _check_can_prioritize(user)
    number = (session.exec(select(func.max(Task.number))).one() or 0) + 1
    due_text = (body.due_text or "").strip() or None
    task = Task(
        number=number,
        team_id=team_id,
        title=body.title.strip(),
        description=body.description.strip(),
        assignee_id=body.assignee_id,
        due_text=due_text,
        due_date=resolve_due_text(due_text, utcnow().date()),
        sprint_id=body.sprint_id,
        priority=body.priority,
        created_by_id=user.id,
    )
    session.add(task)
    session.flush()
    created = "Задача создана вручную"
    if task.priority != "medium":
        created += f", приоритет: {PRIORITY_LABEL[task.priority].lower()}"
    session.add(TaskEvent(task_id=task.id, actor_id=user.id, text=created))
    session.commit()
    session.refresh(task)
    return task_out(session, task)


@router.get("/{task_id}", response_model=TaskDetail)
def get_task(
    task_id: int,
    session: Session = Depends(get_session),
    _: User = Depends(require("tasks.read")),
    team_id: int = Depends(current_team_id),
):
    task = _get_or_404(session, task_id, team_id)
    events = session.exec(select(TaskEvent).where(TaskEvent.task_id == task_id).order_by(TaskEvent.id.desc())).all()
    return TaskDetail(**task_out(session, task).model_dump(), events=[EventOut.model_validate(e) for e in events])


@router.patch("/{task_id}", response_model=TaskOut)
def patch_task(
    task_id: int,
    body: TaskPatch,
    session: Session = Depends(get_session),
    user: User = Depends(require("tasks.read")),
    team_id: int = Depends(current_team_id),
):
    task = _get_or_404(session, task_id, team_id)
    _check_can_edit(user, task)
    data = body.model_dump(exclude_unset=True)
    if data.get("priority") is None:  # null is not a priority; keep the current one
        data.pop("priority", None)
    elif data["priority"] != task.priority:
        _check_can_prioritize(user)  # before anything changes, so a refused request changes nothing
    if "deliverable_url" in data:
        data["deliverable_url"] = _deliverable(data["deliverable_url"])  # also before anything changes
    actor_id = user.id
    notes: list[str] = []

    if "status" in data and data["status"] and data["status"] != task.status:
        notes.append(f"Статус: {STATUS_LABEL[task.status]} → {STATUS_LABEL[data['status']]}")
        task.status = data["status"]
    if "assignee_id" in data and data["assignee_id"] != task.assignee_id:
        check_member(session, data["assignee_id"], team_id)
        notes.append(f"Исполнитель: {_person(session, task.assignee_id)} → {_person(session, data['assignee_id'])}")
        task.assignee_id = data["assignee_id"]
    if "due_text" in data:
        new_due = (data["due_text"] or "").strip() or None
        if new_due != task.due_text:
            notes.append(f"Срок: {task.due_text or 'не указан'} → {new_due or 'не указан'}")
            task.due_text = new_due
            task.due_date = resolve_due_text(new_due, utcnow().date())  # the old date no longer matches the wording
    if "priority" in data and data["priority"] != task.priority:
        notes.append(f"Приоритет: {PRIORITY_LABEL[task.priority]} → {PRIORITY_LABEL[data['priority']]}")
        task.priority = data["priority"]
    if "sprint_id" in data and data["sprint_id"] != task.sprint_id:
        check_sprint(session, data["sprint_id"], team_id)
        notes.append(f"Спринт: {_sprint_name(session, task.sprint_id)} → {_sprint_name(session, data['sprint_id'])}")
        task.sprint_id = data["sprint_id"]
    if data.get("title") and data["title"].strip() != task.title:
        notes.append("Название изменено")
        task.title = data["title"].strip()
    if "description" in data and data["description"] is not None and data["description"] != task.description:
        notes.append("Описание изменено")
        task.description = data["description"]
    if "deliverable_url" in data and data["deliverable_url"] != task.deliverable_url:
        notes.append(f"Результат: {task.deliverable_url or 'не указан'} → {data['deliverable_url'] or 'не указан'}")
        task.deliverable_url = data["deliverable_url"]

    session.add(task)
    for text in notes:
        session.add(TaskEvent(task_id=task.id, actor_id=actor_id, text=text))
    session.commit()
    session.refresh(task)
    return task_out(session, task)
