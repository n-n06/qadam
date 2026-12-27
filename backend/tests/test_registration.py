"""Self-registration and team codes: other teams of the university start using Qadam without an admin.

A person registers (any e-mail; the form only warns if it is not @kbtu.kz), then either joins a team with its
12-digit code (as a member) or creates a team (and becomes its lead). The lead sees the code, issues a new one and
removes people. Existing accounts keep their team, role and password.
"""
import re

import pytest
from conftest import ADMIN, LEAD, MEMBER, PASSWORD, login
from sqlalchemy import text
from sqlmodel import Session, select

from app.config import get_settings
from app.db import engine, init_db
from app.models import Team, User
from app.security import REFRESH_COOKIE, register_throttle
from app.services import teams as team_service

CODE = re.compile(r"^\d{12}$")


def register(c, email: str, name: str = "Студент", **extra) -> dict:
    body = {"name": name, "email": email, "password": PASSWORD, "consent": True, **extra}
    r = c.post("/api/auth/register", json=body)
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def me(c, who: dict) -> dict:
    return c.get("/api/auth/me", headers=who).json()


def own_team(c, who: dict) -> dict:
    [team] = c.get("/api/teams", headers=who).json()
    return team


def start_team(c, name: str = "Команда 7", email: str = "lead7@kbtu.kz") -> tuple[dict, dict]:
    """A registered person creates a team. Returns their headers and the team (with its code)."""
    lead = register(c, email, "Асель")
    r = c.post("/api/teams/new", json={"name": name}, headers=lead)
    assert r.status_code == 201, r.text
    return lead, own_team(c, lead)


def unused_code() -> str:
    with Session(engine) as s:
        taken = set(s.exec(select(Team.code)).all())
    return next(c for c in (f"{n:012d}" for n in range(10**11, 10**11 + 100)) if c not in taken)


# ------------------------------------------------------------------ registering
def test_a_person_registers_signs_in_and_sees_nothing_until_they_join_a_team(anon):
    r = anon.post(
        "/api/auth/register",
        json={"name": "  Дана  ", "email": "D.Nurlanova@KBTU.kz", "password": PASSWORD, "consent": True},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["access_token"] and REFRESH_COOKIE in r.headers.get("set-cookie", "")  # signed in, like after login
    user = body["user"]
    assert user["name"] == "Дана" and user["email"] == "d.nurlanova@kbtu.kz"
    assert user["role"] == "member" and user["team"] is None and user["team_id"] is None

    who = {"Authorization": f"Bearer {body['access_token']}"}
    assert me(anon, who)["team"] is None
    assert anon.get("/api/teams", headers=who).json() == []
    for path in ("/api/tasks", "/api/meetings", "/api/users", "/api/sprints", "/api/drafts"):
        assert anon.get(path, headers=who).status_code == 403, path
    with Session(engine) as s:
        assert s.exec(select(User).where(User.email == "d.nurlanova@kbtu.kz")).one().consented_at is not None
    assert login(anon, "d.nurlanova@kbtu.kz")  # and can sign in again later


def test_an_address_outside_kbtu_is_accepted_the_form_only_warns(anon):
    assert me(anon, register(anon, "student@gmail.com"))["email"] == "student@gmail.com"


@pytest.mark.parametrize(
    "change,status",
    [
        ({"consent": False}, 422),
        ({"email": "not-an-email"}, 422),
        ({"password": "short"}, 422),
        ({"name": "   "}, 422),
        ({"email": "ERLAN@qadam.kz"}, 409),  # an existing account, case ignored
    ],
)
def test_failure_registration_is_refused(anon, change, status):
    body = {"name": "Студент", "email": "new@kbtu.kz", "password": PASSWORD, "consent": True, **change}
    assert anon.post("/api/auth/register", json=body).status_code == status


def test_failure_nobody_registers_as_lead_or_admin(anon):
    who = register(anon, "sly@kbtu.kz", role="admin", team_id=1)
    assert me(anon, who)["role"] == "member" and me(anon, who)["team"] is None


def test_registration_can_be_closed(anon, monkeypatch):
    assert anon.get("/api/health").json()["registration_open"] is True
    monkeypatch.setattr(get_settings(), "registration_open", False)
    assert anon.get("/api/health").json()["registration_open"] is False
    body = {"name": "Студент", "email": "late@kbtu.kz", "password": PASSWORD, "consent": True}
    assert anon.post("/api/auth/register", json=body).status_code == 403
    assert login(anon, LEAD)  # existing accounts are not affected


def test_failure_too_many_registrations_from_one_address(anon, monkeypatch):
    monkeypatch.setattr(register_throttle, "max_failures", 2)
    register(anon, "a@kbtu.kz")
    register(anon, "b@kbtu.kz")
    body = {"name": "Студент", "email": "c@kbtu.kz", "password": PASSWORD, "consent": True}
    assert anon.post("/api/auth/register", json=body).status_code == 429


# ------------------------------------------------------------------ creating a team
def test_creating_a_team_makes_you_its_lead_with_a_code_to_share(anon):
    lead, team = start_team(anon)
    profile = me(anon, lead)
    assert profile["role"] == "lead" and profile["team"] == {"id": team["id"], "name": "Команда 7"}
    assert "tasks.prioritize" in profile["permissions"] and "drafts.review" in profile["permissions"]
    assert CODE.match(team["code"]) and team["members"] == 1

    assert anon.get("/api/tasks", headers=lead).json() == []  # nothing of the Qadam team
    assert anon.post("/api/meetings", json={"title": "Планёрка"}, headers=lead).status_code == 201
    assert [m["title"] for m in anon.get("/api/meetings", headers=lead).json()] == ["Планёрка"]
    assert "Планёрка" not in {m["title"] for m in anon.get("/api/meetings", headers=login(anon, LEAD)).json()}

    r = anon.post("/api/teams/new", json={"name": "Ещё одна"}, headers=lead)
    assert r.status_code == 409 and "уже в команде" in r.json()["detail"]
    other = register(anon, "copycat@kbtu.kz")
    assert anon.post("/api/teams/new", json={"name": "команда 7"}, headers=other).status_code == 409
    assert anon.post("/api/teams/new", json={"name": " "}, headers=other).status_code == 422


def test_failure_a_person_already_in_a_team_cannot_start_or_join_another(anon):
    _, team = start_team(anon)
    for who in (login(anon, MEMBER), login(anon, LEAD)):
        assert anon.post("/api/teams/new", json={"name": "Побег"}, headers=who).status_code == 409
        assert anon.post("/api/teams/join", json={"code": team["code"]}, headers=who).status_code == 409
    assert me(anon, login(anon, LEAD))["role"] == "lead"  # nothing changed for the Qadam lead


# ------------------------------------------------------------------ joining with a code
def test_joining_with_the_code_makes_you_a_member_of_that_team(anon):
    lead, team = start_team(anon)
    meeting = anon.post("/api/meetings", json={"title": "Спринт 1"}, headers=lead).json()

    student = register(anon, "timur@kbtu.kz", "Тимур")
    spaced = f"{team['code'][:4]} {team['code'][4:8]}-{team['code'][8:]}"  # as people paste it
    r = anon.post("/api/teams/join", json={"code": spaced}, headers=student)
    assert r.status_code == 200
    assert r.json()["team"] == {"id": team["id"], "name": "Команда 7"} and r.json()["role"] == "member"

    assert [m["id"] for m in anon.get("/api/meetings", headers=student).json()] == [meeting["id"]]
    assert {u["name"] for u in anon.get("/api/users", headers=lead).json()} >= {"Асель", "Тимур"}
    assert own_team(anon, student)["code"] is None  # only the lead (and admins) see the code
    assert own_team(anon, lead)["members"] == 2
    assert "drafts.review" not in me(anon, student)["permissions"]


def test_failure_a_wrong_code_does_not_open_a_team(anon):
    start_team(anon)
    student = register(anon, "guess@kbtu.kz")
    r = anon.post("/api/teams/join", json={"code": "12345"}, headers=student)
    assert r.status_code == 422 and "12 цифр" in r.json()["detail"]
    r = anon.post("/api/teams/join", json={"code": unused_code()}, headers=student)
    assert r.status_code == 404 and "не найдена" in r.json()["detail"]
    assert me(anon, student)["team"] is None


def test_failure_guessing_codes_is_stopped_after_ten_tries(anon):
    _, team = start_team(anon)
    student = register(anon, "brute@kbtu.kz")
    for _ in range(10):
        assert anon.post("/api/teams/join", json={"code": unused_code()}, headers=student).status_code == 404
    r = anon.post("/api/teams/join", json={"code": team["code"]}, headers=student)  # even the right code now
    assert r.status_code == 429
    assert me(anon, student)["team"] is None


def test_a_teamless_admin_who_joins_stays_admin(anon):
    admin = login(anon, ADMIN)
    _, team = start_team(anon)
    body = {"name": "Админ 2", "email": "admin2@kbtu.kz", "password": PASSWORD, "role": "admin", "team_id": None}
    assert anon.post("/api/users", json=body, headers=admin).status_code == 201
    second = login(anon, "admin2@kbtu.kz")
    joined = anon.post("/api/teams/join", json={"code": team["code"]}, headers=second).json()
    assert joined["role"] == "admin" and joined["team"]["id"] == team["id"]


# ------------------------------------------------------------------ codes
def test_every_team_has_its_own_random_12_digit_code(anon):
    admin = login(anon, ADMIN)
    for name in ("A", "B", "C"):
        anon.post("/api/teams", json={"name": name}, headers=admin)
    codes = [t["code"] for t in anon.get("/api/teams", headers=admin).json()]
    assert len(codes) == 4 and len(set(codes)) == 4 and all(CODE.match(c) for c in codes)


def test_a_new_code_never_repeats_another_teams_code(anon, monkeypatch):
    with Session(engine) as s:
        existing = s.exec(select(Team)).first().code
        draws = iter([int(existing), 42])
        monkeypatch.setattr(team_service.secrets, "randbelow", lambda _: next(draws))
        assert team_service.new_code(s) == "000000000042"  # the first draw was taken, so it drew again


def test_the_lead_issues_a_new_code_and_the_old_one_stops_working(anon):
    lead, team = start_team(anon)
    member = register(anon, "member7@kbtu.kz")
    anon.post("/api/teams/join", json={"code": team["code"]}, headers=member)

    renewed = anon.post(f"/api/teams/{team['id']}/code", headers=lead)
    assert renewed.status_code == 200
    new = renewed.json()["code"]
    assert CODE.match(new) and new != team["code"]
    assert me(anon, member)["team"]["id"] == team["id"]  # people already in stay

    late = register(anon, "late7@kbtu.kz")
    assert anon.post("/api/teams/join", json={"code": team["code"]}, headers=late).status_code == 404
    assert anon.post("/api/teams/join", json={"code": new}, headers=late).status_code == 200

    assert anon.post(f"/api/teams/{team['id']}/code", headers=member).status_code == 403
    assert anon.post(f"/api/teams/{team['id']}/code", headers=login(anon, LEAD)).status_code == 404  # other team
    assert anon.post(f"/api/teams/{team['id']}/code", headers=login(anon, ADMIN)).status_code == 200


# ------------------------------------------------------------------ the lead manages people
def test_the_lead_removes_a_member_who_hands_back_their_work(anon):
    lead, team = start_team(anon)
    member = register(anon, "leaver@kbtu.kz", "Ержан")
    member_id = anon.post("/api/teams/join", json={"code": team["code"]}, headers=member).json()["id"]
    task = anon.post("/api/tasks", json={"title": "Отчёт", "assignee_id": member_id}, headers=lead).json()

    assert anon.delete(f"/api/teams/{team['id']}/members/{member_id}", headers=lead).status_code == 204
    after = anon.get(f"/api/tasks/{task['id']}", headers=lead).json()
    assert after["assignee_id"] is None and "вышел из команды" in after["events"][0]["text"]
    assert me(anon, member)["team"] is None
    assert anon.get("/api/tasks", headers=member).status_code == 403
    assert anon.post("/api/teams/join", json={"code": team["code"]}, headers=member).status_code == 200  # may return


def test_failure_only_the_lead_of_the_team_removes_people(anon):
    lead, team = start_team(anon)
    member = register(anon, "m@kbtu.kz")
    member_id = anon.post("/api/teams/join", json={"code": team["code"]}, headers=member).json()["id"]
    lead_id = me(anon, lead)["id"]
    url = f"/api/teams/{team['id']}/members"

    assert anon.delete(f"{url}/{lead_id}", headers=member).status_code == 403
    assert anon.delete(f"{url}/{member_id}", headers=login(anon, LEAD)).status_code == 404  # another team's lead
    r = anon.delete(f"{url}/{lead_id}", headers=lead)
    assert r.status_code == 409 and "Себя" in r.json()["detail"]
    erlan = me(anon, login(anon, LEAD))["id"]
    assert anon.delete(f"{url}/{erlan}", headers=lead).status_code == 404  # not in this team
    with Session(engine) as s:
        aliya = s.exec(select(User).where(User.email == ADMIN)).one()
    assert anon.delete(f"/api/teams/{aliya.team_id}/members/{aliya.id}", headers=login(anon, LEAD)).status_code == 403


def test_a_removed_lead_becomes_a_member_without_a_team(anon):
    admin = login(anon, ADMIN)
    lead, team = start_team(anon)
    lead_id = me(anon, lead)["id"]
    assert anon.delete(f"/api/teams/{team['id']}/members/{lead_id}", headers=admin).status_code == 204
    profile = me(anon, lead)
    assert profile["team"] is None and profile["role"] == "member"


# ------------------------------------------------------------------ the deployed server
def test_existing_accounts_keep_team_role_and_password_after_the_update(anon):
    """The live server: five people of the Qadam team, no teams table yet. After the first start with this version
    they are all in team «Qadam», with their roles and passwords, and its lead has a code to share."""
    with engine.begin() as conn:
        for table in ("meetings", "tasks", "sprints"):
            conn.execute(text(f"UPDATE {table} SET team_id = NULL"))
        conn.execute(text("UPDATE users SET team_id = NULL, viewing_team_id = NULL"))
        conn.execute(text("DELETE FROM teams"))
    init_db()

    with Session(engine) as s:
        before = {u.email: u.role for u in s.exec(select(User)).all()}
    lead, member, admin = login(anon, LEAD), login(anon, MEMBER), login(anon, ADMIN)  # same passwords
    assert me(anon, lead)["role"] == before[LEAD] == "lead" and me(anon, member)["role"] == "member"
    team = own_team(anon, lead)
    assert team["name"] == "Qadam" and CODE.match(team["code"])
    assert len(anon.get("/api/tasks", headers=member).json()) == 3
    assert me(anon, admin)["team"]["name"] == "Qadam"  # the admin looks at it

    # People who register later are not swept into the Qadam team by the next restart.
    newcomer = register(anon, "new@kbtu.kz")
    init_db()
    assert me(anon, newcomer)["team"] is None
    assert own_team(anon, lead)["code"] == team["code"]  # and the code survives a restart
    assert me(anon, lead)["team"]["name"] == "Qadam"


def test_a_team_without_a_code_gets_one_on_startup(anon):
    with engine.begin() as conn:
        conn.execute(text("UPDATE teams SET code = NULL"))
    init_db()
    assert CODE.match(own_team(anon, login(anon, LEAD))["code"])
