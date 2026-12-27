"""Teams.

- Everyone sees their own team; an admin manages every team and picks which one to look at.
- A person without a team (just registered, or removed from one) joins a team with its 12-digit code, or creates a
  team and becomes its lead.
- A lead sees the code of their own team, issues a new one, and removes people from the team.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, func, select

from ..db import get_session
from ..models import Meeting, Sprint, Task, Team, User
from ..permissions import has_permission
from ..schemas import JoinIn, MeOut, TeamAdminOut, TeamIn
from ..scope import team_scope
from ..security import get_current_user, join_throttle, require
from ..services.teams import CODE_LENGTH, hand_back_work, make_team, name_taken, new_code, normalize_code
from .auth import me_out

router = APIRouter(prefix="/api/teams", tags=["teams"])


def _count(session: Session, model, team_id: int) -> int:
    return session.exec(select(func.count()).select_from(model).where(model.team_id == team_id)).one()


def _manages(user: User, team: Team) -> bool:
    """Admins manage every team; a lead manages their own."""
    if has_permission(user.role, "teams.manage"):
        return True
    return has_permission(user.role, "team.manage_own") and user.team_id == team.id


def _team_out(session: Session, team: Team, viewer: User) -> TeamAdminOut:
    return TeamAdminOut.model_validate(team).model_copy(
        update={
            "members": _count(session, User, team.id),
            "meetings": _count(session, Meeting, team.id),
            "tasks": _count(session, Task, team.id),
            "code": team.code if _manages(viewer, team) else None,  # the code is a key to the team's data
        }
    )


def _get_or_404(session: Session, team_id: int) -> Team:
    team = session.get(Team, team_id)
    if not team:
        raise HTTPException(404, "Команда не найдена")
    return team


def _managed_or_error(session: Session, team_id: int, user: User) -> Team:
    """The team, if `user` manages it. Somebody else's team answers 404, a member of this team 403."""
    team = session.get(Team, team_id)
    if not team or (team.id != user.team_id and not has_permission(user.role, "teams.manage")):
        raise HTTPException(404, "Команда не найдена")
    if not _manages(user, team):
        raise HTTPException(403, "Это может руководитель команды")
    return team


def _without_team(session: Session, user: User) -> None:
    if user.team_id is not None:
        team = session.get(Team, user.team_id)
        raise HTTPException(409, f"Вы уже в команде «{team.name if team else '?'}». Попросите руководителя убрать вас из неё.")


@router.get("", response_model=list[TeamAdminOut])
def list_teams(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    """An admin gets every team; anybody else only their own (or nothing, before they join one)."""
    if has_permission(user.role, "teams.manage"):
        teams = session.exec(select(Team).order_by(Team.name)).all()
    else:
        own = team_scope(session, user)
        teams = [own] if own else []
    return [_team_out(session, t, user) for t in teams]


@router.post("", response_model=TeamAdminOut, status_code=201)
def create_team(body: TeamIn, session: Session = Depends(get_session), admin: User = Depends(require("teams.manage"))):
    team = make_team(session, body.name)
    session.commit()
    session.refresh(team)
    return _team_out(session, team, admin)


# ------------------------------------------------------------------ joining
@router.post("/join", response_model=MeOut)
def join_team(body: JoinIn, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    """Join the team whose code this is. Always as a member: a lead role is given in the team, not brought along."""
    _without_team(session, user)
    key = f"{user.id}"
    if join_throttle.blocked(key):
        raise HTTPException(429, "Слишком много неверных кодов. Попробуйте через 15 минут.")
    code = normalize_code(body.code)
    if len(code) != CODE_LENGTH:
        raise HTTPException(422, f"Код команды — {CODE_LENGTH} цифр")
    team = session.exec(select(Team).where(Team.code == code)).first()
    if not team:
        join_throttle.fail(key)
        raise HTTPException(404, "Команда с таким кодом не найдена. Проверьте код у руководителя команды.")
    user.team_id = team.id
    user.viewing_team_id = None
    if user.role != "admin":
        user.role = "member"
    session.add(user)
    session.commit()
    session.refresh(user)
    join_throttle.reset(key)
    return me_out(session, user)


@router.post("/new", response_model=MeOut, status_code=201)
def start_team(body: TeamIn, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    """Create a team and lead it. For a person without a team; share the code to bring the others in."""
    _without_team(session, user)
    team = make_team(session, body.name)
    user.team_id = team.id
    user.viewing_team_id = None
    if user.role != "admin":
        user.role = "lead"
    session.add(user)
    session.commit()
    session.refresh(user)
    return me_out(session, user)


# ------------------------------------------------------------------ managing a team
@router.post("/{team_id}/code", response_model=TeamAdminOut)
def renew_code(team_id: int, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    """A new join code, e.g. after the old one was shared too widely. The old one stops working; members stay."""
    team = _managed_or_error(session, team_id, user)
    team.code = new_code(session)
    session.add(team)
    session.commit()
    session.refresh(team)
    return _team_out(session, team, user)


@router.delete("/{team_id}/members/{user_id}", status_code=204)
def remove_member(team_id: int, user_id: int, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    """Take a person out of the team. Their unfinished work there becomes «не указан»; they can join a team again
    with a code. Their account stays."""
    team = _managed_or_error(session, team_id, user)
    person = session.get(User, user_id)
    if not person or person.team_id != team.id:
        raise HTTPException(404, "Такого участника в команде нет")
    if person.id == user.id:
        raise HTTPException(409, "Себя убрать нельзя")
    if person.role == "admin" and not has_permission(user.role, "teams.manage"):
        raise HTTPException(403, "Администратора из команды убирает администратор")
    hand_back_work(session, person, user)
    person.team_id = None
    if person.role == "lead":
        person.role = "member"
    session.add(person)
    session.commit()


# ------------------------------------------------------------------ admin
@router.patch("/{team_id}", response_model=TeamAdminOut)
def rename_team(
    team_id: int,
    body: TeamIn,
    session: Session = Depends(get_session),
    admin: User = Depends(require("teams.manage")),
):
    team = _get_or_404(session, team_id)
    if name_taken(session, body.name, except_id=team.id):
        raise HTTPException(409, "Команда с таким названием уже есть")
    team.name = body.name
    session.add(team)
    session.commit()
    session.refresh(team)
    return _team_out(session, team, admin)


@router.delete("/{team_id}", status_code=204)
def delete_team(team_id: int, session: Session = Depends(get_session), _: User = Depends(require("teams.manage"))):
    """Only an empty team: deleting never takes anybody's meetings, tasks or account with it."""
    team = _get_or_404(session, team_id)
    if any(_count(session, model, team.id) for model in (User, Meeting, Task, Sprint)):
        raise HTTPException(409, "В команде есть участники, встречи, задачи или спринты. Сначала перенесите или удалите их.")
    if session.exec(select(func.count()).select_from(Team)).one() <= 1:
        raise HTTPException(409, "Нельзя удалить последнюю команду")
    for admin in session.exec(select(User).where(User.viewing_team_id == team.id)).all():
        admin.viewing_team_id = None
        session.add(admin)
    session.flush()
    session.delete(team)
    session.commit()


@router.post("/{team_id}/view", response_model=MeOut)
def view_team(
    team_id: int,
    session: Session = Depends(get_session),
    admin: User = Depends(require("teams.manage")),
):
    """The admin switches to another team's data. Returns the profile with the new current team."""
    team = _get_or_404(session, team_id)
    admin.viewing_team_id = team.id
    session.add(admin)
    session.commit()
    session.refresh(admin)
    return me_out(session, admin)
