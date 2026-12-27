"""Team separation. The only place that says which team a request works in.

Every meeting, task and sprint has a `team_id`; drafts, transcript segments and the review log belong to their meeting,
task history to its task. A lead or member works in their own team. An admin manages every team and looks at one of
them at a time (`viewing_team_id`, chosen in the header).

Endpoints take `team_id: int = Depends(current_team_id)`, filter every list by it, and answer 404 for anything of
another team, so a team cannot even tell that another team's meeting or task exists.
"""
from __future__ import annotations

from typing import Optional

from fastapi import Depends, HTTPException
from sqlmodel import Session, select

from .config import get_settings
from .db import engine, get_session
from .models import Meeting, Sprint, Task, Team, User
from .security import get_current_user
from .services.teams import new_code


def first_team(session: Session) -> Optional[Team]:
    return session.exec(select(Team).order_by(Team.id)).first()


def team_scope(session: Session, user: User) -> Optional[Team]:
    """The team `user` works in right now, or None (a lead or member nobody has put into a team yet)."""
    if user.role == "admin":
        for team_id in (user.viewing_team_id, user.team_id):
            team = session.get(Team, team_id) if team_id else None
            if team:
                return team
        return first_team(session)
    return session.get(Team, user.team_id) if user.team_id else None


def current_team_id(user: User = Depends(get_current_user), session: Session = Depends(get_session)) -> int:
    team = team_scope(session, user)
    if not team:
        raise HTTPException(403, "Вы не состоите ни в одной команде. Обратитесь к администратору.")
    return team.id


def not_found_elsewhere(entity, team_id: int, message: str):
    """`entity` if it belongs to the team; 404 if it is missing or another team's."""
    if entity is None or entity.team_id != team_id:
        raise HTTPException(404, message)
    return entity


def team_members(session: Session, team_id: int, *, active_only: bool = False) -> list[User]:
    query = select(User).where(User.team_id == team_id).order_by(User.id)
    if active_only:
        query = query.where(User.is_active == True)  # noqa: E712
    return list(session.exec(query).all())


def check_member(session: Session, user_id: Optional[int], team_id: int) -> None:
    """Assignees come from the team: nobody can give a task to a person of another team."""
    if user_id is None:
        return
    user = session.get(User, user_id)
    if not user or user.team_id != team_id:
        raise HTTPException(422, "Исполнитель не найден в команде")


def check_sprint(session: Session, sprint_id: Optional[int], team_id: int) -> None:
    if sprint_id is None:
        return
    sprint = session.get(Sprint, sprint_id)
    if not sprint or sprint.team_id != team_id:
        raise HTTPException(422, "Спринт не найден")


def ensure_default_team() -> None:
    """On startup: there is always at least one team, and every team has a join code.

    The first start after teams were introduced creates the default team and moves everything there: meetings, tasks,
    sprints, leads and members. People are moved only that once. Later, a person without a team is somebody who
    registered and has not joined a team yet; moving them into the first team would show them its meetings.
    Admins without a team stay without one: they manage all teams and look at the first one until they pick another.
    """
    with Session(engine) as s:
        team = first_team(s)
        created = team is None
        if created:
            team = Team(name=get_settings().default_team_name, code=new_code(s))
            s.add(team)
            s.flush()
        for without_code in s.exec(select(Team).where(Team.code.is_(None))).all():
            without_code.code = new_code(s)
            s.add(without_code)
        for model in (Meeting, Task, Sprint):  # always created with a team; only rows from before teams lack one
            for row in s.exec(select(model).where(model.team_id.is_(None))).all():
                row.team_id = team.id
                s.add(row)
        if created:
            for user in s.exec(select(User).where(User.team_id.is_(None), User.role != "admin")).all():
                user.team_id = team.id
                s.add(user)
        s.commit()
