"""Teams: names, join codes and what happens to a person's work when they leave a team."""
from __future__ import annotations

import secrets
from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session, func, or_, select

from ..models import DraftTask, Meeting, Task, TaskEvent, Team, User

CODE_LENGTH = 12


def normalize_code(text: str) -> str:
    """People paste "1234 5678 9012" or "1234-5678-9012": only the digits count."""
    return "".join(ch for ch in text if ch.isdigit())


def new_code(session: Session) -> str:
    """12 random digits (secrets, not random) that no other team has."""
    while True:
        code = f"{secrets.randbelow(10**CODE_LENGTH):0{CODE_LENGTH}d}"
        if not session.exec(select(Team.id).where(Team.code == code)).first():
            return code


def name_taken(session: Session, name: str, except_id: Optional[int] = None) -> bool:
    query = select(Team.id).where(func.lower(Team.name) == name.lower())
    if except_id is not None:
        query = query.where(Team.id != except_id)
    return session.exec(query).first() is not None


def make_team(session: Session, name: str) -> Team:
    """A new team with its join code. Not committed."""
    if name_taken(session, name):
        raise HTTPException(409, "Команда с таким названием уже есть")
    team = Team(name=name, code=new_code(session))
    session.add(team)
    session.flush()
    return team


def hand_back_work(session: Session, user: User, actor: User, reason: str = "вышел из команды") -> None:
    """Before a person leaves their team: their unfinished tasks and pending drafts there become «не указан», so no team
    keeps the name of somebody who can no longer see it. Not committed."""
    old_team = user.team_id
    if old_team is None:
        return
    tasks = session.exec(
        select(Task).where(Task.team_id == old_team, Task.assignee_id == user.id, Task.status != "done")
    ).all()
    for task in tasks:
        task.assignee_id = None
        session.add(task)
        session.add(
            TaskEvent(task_id=task.id, actor_id=actor.id, text=f"Исполнитель: {user.name} → не указан ({reason})")
        )
    drafts = session.exec(
        select(DraftTask)
        .join(Meeting, Meeting.id == DraftTask.meeting_id)
        .where(Meeting.team_id == old_team, DraftTask.status == "pending")
        .where(or_(DraftTask.assignee_id == user.id, DraftTask.reviewer_id == user.id))
    ).all()
    for draft in drafts:
        if draft.assignee_id == user.id:
            draft.assignee_id = None
        if draft.reviewer_id == user.id:
            draft.reviewer_id = None
        session.add(draft)
