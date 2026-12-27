"""Team separation: a team sees and changes only its own meetings, drafts, tasks, sprints, review log and people.

Team A is the seeded demo team (Алия admin, Ерлан lead, Айгерим member). Team B is created here: Дана lead,
Тимур member. Anything of another team answers 404, so a team cannot tell that it exists.
"""
from datetime import timedelta
from types import SimpleNamespace

import pytest
from conftest import ADMIN, LEAD, MEMBER, PASSWORD, login
from sqlalchemy import text
from sqlmodel import Session, select

from app.db import engine, init_db
from app.models import User, utcnow

TODAY = utcnow().date()


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


def names(people) -> set[str]:
    return {u["name"] for u in people}


@pytest.fixture()
def t(anon):
    admin = login(anon, ADMIN)
    team_a = anon.get("/api/teams", headers=admin).json()[0]
    team_b = anon.post("/api/teams", json={"name": "KTB Digital"}, headers=admin).json()
    for name, email, role in [("Дана", "dana@ktb.kz", "lead"), ("Тимур", "timur@ktb.kz", "member")]:
        body = {"name": name, "email": email, "password": PASSWORD, "role": role, "team_id": team_b["id"]}
        assert anon.post("/api/users", json=body, headers=admin).status_code == 201
    ns = SimpleNamespace(
        c=anon,
        a=team_a,
        b=team_b,
        admin=admin,
        lead_a=login(anon, LEAD),
        member_a=login(anon, MEMBER),
        lead_b=login(anon, "dana@ktb.kz"),
        member_b=login(anon, "timur@ktb.kz"),
    )
    ns.get = lambda path, who: anon.get(path, headers=who)
    return ns


def b_meeting(t, transcript: str) -> dict:
    meeting = t.c.post("/api/meetings", json={"title": "Планёрка KTB"}, headers=t.lead_b).json()
    t.c.post(f"/api/meetings/{meeting['id']}/transcript", json={"text": transcript}, headers=t.lead_b)
    return t.get(f"/api/meetings/{meeting['id']}", t.lead_b).json()


def user_id(t, name: str) -> int:
    return next(u["id"] for u in t.get("/api/users/admin", t.admin).json() if u["name"] == name)


# ------------------------------------------------------------------ what each team sees
def test_existing_data_and_people_are_in_the_default_team(t):
    assert t.a["name"] == "Qadam" and t.a["members"] == 3 and t.a["tasks"] == 3
    me = t.get("/api/auth/me", t.lead_a).json()
    assert me["team"] == {"id": t.a["id"], "name": "Qadam"} and me["team_id"] == t.a["id"]
    assert [team["name"] for team in t.get("/api/teams", t.member_a).json()] == ["Qadam"]


def test_a_new_team_sees_none_of_the_other_teams_data(t):
    for path in ("/api/meetings", "/api/tasks", "/api/drafts", "/api/sprints", "/api/audit"):
        assert t.get(path, t.lead_b).json() == [], path
    assert t.get("/api/auth/me", t.lead_b).json()["team"]["name"] == "KTB Digital"
    assert [team["name"] for team in t.get("/api/teams", t.lead_b).json()] == ["KTB Digital"]
    # Own people plus the admin (whose name shows in any team's history); never the other team's people.
    assert names(t.get("/api/users", t.member_b).json()) == {"Алия", "Дана", "Тимур"}
    assert names(t.get("/api/users", t.member_a).json()) == {"Алия", "Ерлан", "Айгерим"}


def test_every_item_of_another_team_answers_404(t):
    meeting = t.get("/api/meetings", t.lead_a).json()[0]
    task = t.get("/api/tasks", t.lead_a).json()[0]
    draft = t.get("/api/drafts", t.lead_a).json()[0]
    sprint = t.c.post(
        "/api/sprints", json={"name": "Спринт A", "start_date": day(0), "end_date": day(11)}, headers=t.lead_a
    ).json()
    m, d, k, s = meeting["id"], draft["id"], task["id"], sprint["id"]
    attempts = [
        ("GET", f"/api/meetings/{m}", None),
        ("POST", f"/api/meetings/{m}/transcript", {"text": "Чужой текст"}),
        ("POST", f"/api/meetings/{m}/reprocess", None),
        ("POST", f"/api/meetings/{m}/call/token", None),
        ("POST", f"/api/meetings/{m}/call/end", None),
        ("PATCH", f"/api/drafts/{d}", {"title": "Взлом"}),
        ("POST", f"/api/drafts/{d}/approve", None),
        ("POST", f"/api/drafts/{d}/reject", None),
        ("GET", f"/api/tasks/{k}", None),
        ("PATCH", f"/api/tasks/{k}", {"status": "done"}),
        ("PATCH", f"/api/sprints/{s}", {"name": "Взлом"}),
        ("DELETE", f"/api/sprints/{s}", None),
    ]
    for method, path, body in attempts:
        r = t.c.request(method, path, json=body, headers=t.lead_b)
        assert r.status_code == 404, f"{method} {path} answered {r.status_code}"
    # Nothing changed for team A.
    assert t.get("/api/drafts", t.lead_a).json()[0]["status"] == "pending"
    assert t.get(f"/api/tasks/{k}", t.lead_a).json()["status"] == task["status"]
    assert t.get("/api/sprints", t.lead_a).json()[0]["name"] == "Спринт A"


def test_failure_a_task_cannot_get_an_assignee_or_sprint_of_another_team(t):
    aigerim = user_id(t, "Айгерим")
    sprint_a = t.c.post(
        "/api/sprints", json={"name": "Спринт A", "start_date": day(0), "end_date": day(11)}, headers=t.lead_a
    ).json()
    r = t.c.post("/api/tasks", json={"title": "x", "assignee_id": aigerim}, headers=t.lead_b)
    assert r.status_code == 422 and r.json()["detail"] == "Исполнитель не найден в команде"
    assert t.c.post("/api/tasks", json={"title": "x", "sprint_id": sprint_a["id"]}, headers=t.lead_b).status_code == 422

    task = t.c.post("/api/tasks", json={"title": "Задача KTB"}, headers=t.lead_b).json()
    assert t.c.patch(f"/api/tasks/{task['id']}", json={"assignee_id": aigerim}, headers=t.lead_b).status_code == 422
    assert t.c.patch(f"/api/tasks/{task['id']}", json={"sprint_id": sprint_a["id"]}, headers=t.lead_b).status_code == 422
    timur = user_id(t, "Тимур")
    assert t.c.patch(f"/api/tasks/{task['id']}", json={"assignee_id": timur}, headers=t.lead_b).json()["assignee_id"] == timur

    draft = b_meeting(t, "Нужно подготовить договор.")["drafts"][0]
    assert t.c.patch(f"/api/drafts/{draft['id']}", json={"assignee_id": aigerim}, headers=t.lead_b).status_code == 422


def test_approved_and_manual_tasks_stay_in_their_team(t):
    draft = b_meeting(t, "Нужно подготовить договор. Пусть сделает Тимур, срок — пятница.")["drafts"][0]
    approved = t.c.post(f"/api/drafts/{draft['id']}/approve", headers=t.lead_b).json()
    manual = t.c.post("/api/tasks", json={"title": "Ручная KTB"}, headers=t.member_b).json()
    b_keys = [x["key"] for x in t.get("/api/tasks", t.lead_b).json()]
    assert set(b_keys) == {approved["key"], manual["key"]}
    assert not {approved["key"], manual["key"]} & {x["key"] for x in t.get("/api/tasks", t.lead_a).json()}
    assert [e["draft_id"] for e in t.get("/api/audit", t.lead_b).json()] == [draft["id"]]
    assert t.get("/api/audit", t.lead_a).json() == []


# ------------------------------------------------------------------ the AI and planning
def test_the_ai_assigns_only_people_of_the_meetings_own_team(t):
    detail = b_meeting(t, "Нужно обновить прайс. Пусть сделает Айгерим.\nНужно позвонить клиенту. Пусть сделает Тимур.")
    owners = [d["assignee_id"] for d in detail["drafts"]]
    assert owners == [None, user_id(t, "Тимур")]  # Айгерим is in another team: «не указан», never a guess
    assert {d["reviewer_id"] for d in detail["drafts"]} == {user_id(t, "Дана")}  # B's own lead reviews


def test_a_namesake_in_another_team_does_not_block_assignment(t):
    body = {"name": "Айгерим", "email": "aigerim@ktb.kz", "password": PASSWORD, "role": "member", "team_id": t.b["id"]}
    assert t.c.post("/api/users", json=body, headers=t.admin).status_code == 201
    meeting = t.c.post("/api/meetings", json={"title": "Стендап"}, headers=t.lead_a).json()
    text_ = "Нужно обновить документацию. Пусть сделает Айгерим."
    t.c.post(f"/api/meetings/{meeting['id']}/transcript", json={"text": text_}, headers=t.lead_a)
    draft = t.get(f"/api/meetings/{meeting['id']}", t.lead_a).json()["drafts"][0]
    assert draft["assignee_id"] == t.get("/api/auth/me", t.member_a).json()["id"]


def test_sprints_overlap_only_within_one_team_and_proposals_stay_in_the_team(t):
    dates = {"start_date": day(0), "end_date": day(11)}
    assert t.c.post("/api/sprints", json={"name": "A1", **dates}, headers=t.lead_a).status_code == 201
    sprint_b = t.c.post("/api/sprints", json={"name": "B1", **dates}, headers=t.lead_b)
    assert sprint_b.status_code == 201  # same dates, other team: allowed
    assert t.c.post("/api/sprints", json={"name": "B2", **dates}, headers=t.lead_b).status_code == 409
    task = t.c.post("/api/tasks", json={"title": "К пятнице", "due_text": "пятница"}, headers=t.lead_b).json()
    assert task["suggested_sprint_id"] == sprint_b.json()["id"]


# ------------------------------------------------------------------ the admin
def test_admin_switches_team_and_sees_only_that_team(t):
    assert t.get("/api/auth/me", t.admin).json()["team"]["id"] == t.a["id"]
    me = t.c.post(f"/api/teams/{t.b['id']}/view", headers=t.admin).json()
    assert me["team"]["name"] == "KTB Digital" and me["team_id"] == t.a["id"]  # still a member of A
    assert t.get("/api/tasks", t.admin).json() == []
    assert names(t.get("/api/users", t.admin).json()) == {"Алия", "Дана", "Тимур"}

    made = t.c.post("/api/meetings", json={"title": "Созвон админа"}, headers=t.admin).json()
    assert [m["id"] for m in t.get("/api/meetings", t.lead_b).json()] == [made["id"]]
    assert made["id"] not in [m["id"] for m in t.get("/api/meetings", t.lead_a).json()]

    t.c.post(f"/api/teams/{t.a['id']}/view", headers=t.admin)
    assert len(t.get("/api/tasks", t.admin).json()) == 3
    assert {u["name"] for u in t.get("/api/users/admin", t.admin).json()} >= {"Ерлан", "Дана"}  # admin list: all teams


def test_a_new_person_joins_the_team_the_admin_is_looking_at(t):
    t.c.post(f"/api/teams/{t.b['id']}/view", headers=t.admin)
    body = {"name": "Ержан", "email": "erzhan@ktb.kz", "password": PASSWORD, "role": "member"}
    assert t.c.post("/api/users", json=body, headers=t.admin).json()["team_id"] == t.b["id"]

    no_team = {**body, "email": "x@ktb.kz", "team_id": None}  # allowed: they join a team with its code later
    assert t.c.post("/api/users", json=no_team, headers=t.admin).json()["team_id"] is None
    assert t.c.post("/api/users", json={**no_team, "email": "z@ktb.kz", "role": "admin"}, headers=t.admin).json()["team_id"] is None
    assert t.c.post("/api/users", json={**body, "email": "y@ktb.kz", "team_id": 999}, headers=t.admin).status_code == 422


def test_moving_a_person_hands_back_their_open_work(t):
    erlan = user_id(t, "Ерлан")
    open_task = next(x for x in t.get("/api/tasks", t.lead_a).json() if x["assignee_id"] == erlan)
    assert t.c.patch(f"/api/users/{erlan}", json={"team_id": t.b["id"]}, headers=t.admin).json()["team_id"] == t.b["id"]

    after = t.get(f"/api/tasks/{open_task['id']}", t.admin).json()
    assert after["assignee_id"] is None and "перешёл в другую команду" in after["events"][0]["text"]
    assert t.get("/api/drafts", t.admin).json()[0]["reviewer_id"] is None  # he no longer reviews team A's drafts
    assert "Ерлан" not in names(t.get("/api/users", t.member_a).json())
    assert t.get("/api/tasks", t.lead_a).json() == []  # same login, now team B's (empty) backlog
    out = t.c.patch(f"/api/users/{erlan}", json={"team_id": None}, headers=t.admin)
    assert out.status_code == 200 and out.json()["team_id"] is None
    assert t.get("/api/auth/me", t.lead_a).json()["team"] is None  # he sees the screen to join or create a team


def test_failure_only_an_admin_manages_teams(t):
    for who in (t.lead_a, t.member_b):
        assert t.c.post("/api/teams", json={"name": "Новая"}, headers=who).status_code == 403
        assert t.c.patch(f"/api/teams/{t.b['id']}", json={"name": "Взлом"}, headers=who).status_code == 403
        assert t.c.delete(f"/api/teams/{t.b['id']}", headers=who).status_code == 403
        assert t.c.post(f"/api/teams/{t.a['id']}/view", headers=who).status_code == 403
    assert t.get("/api/users/admin", t.lead_b).status_code == 403


def test_team_names_are_unique_and_only_an_empty_team_can_be_deleted(t):
    assert t.c.post("/api/teams", json={"name": "ktb digital"}, headers=t.admin).status_code == 409
    assert t.c.post("/api/teams", json={"name": "  "}, headers=t.admin).status_code == 422
    renamed = t.c.patch(f"/api/teams/{t.b['id']}", json={"name": "KTB"}, headers=t.admin).json()
    assert renamed["name"] == "KTB" and renamed["members"] == 2
    r = t.c.delete(f"/api/teams/{t.b['id']}", headers=t.admin)
    assert r.status_code == 409 and "участники" in r.json()["detail"]

    empty = t.c.post("/api/teams", json={"name": "Пустая"}, headers=t.admin).json()
    t.c.post(f"/api/teams/{empty['id']}/view", headers=t.admin)
    assert t.c.delete(f"/api/teams/{empty['id']}", headers=t.admin).status_code == 204
    assert t.get("/api/auth/me", t.admin).json()["team"]["id"] == t.a["id"]  # back to her own team
    assert t.c.delete(f"/api/teams/{empty['id']}", headers=t.admin).status_code == 404


def test_failure_a_person_without_a_team_reaches_no_data(t):
    with Session(engine) as s:
        timur = s.exec(select(User).where(User.email == "timur@ktb.kz")).one()
        timur.team_id = None
        s.add(timur)
        s.commit()
    assert t.get("/api/auth/me", t.member_b).json()["team"] is None
    assert t.get("/api/teams", t.member_b).json() == []
    r = t.get("/api/tasks", t.member_b)
    assert r.status_code == 403 and "команде" in r.json()["detail"]


# ------------------------------------------------------------------ deployed databases
def test_database_from_before_teams_is_moved_into_a_default_team_on_startup(anon):
    """The live server has data without teams: startup puts it all into one team, leads and members included."""
    with engine.begin() as conn:
        for table in ("meetings", "tasks", "sprints"):
            conn.execute(text(f"UPDATE {table} SET team_id = NULL"))
        conn.execute(text("UPDATE users SET team_id = NULL, viewing_team_id = NULL"))
        conn.execute(text("DELETE FROM teams"))
    init_db()

    lead = login(anon, LEAD)
    assert len(anon.get("/api/tasks", headers=lead).json()) == 3
    assert len(anon.get("/api/meetings", headers=lead).json()) == 1
    admin = login(anon, ADMIN)
    teams = anon.get("/api/teams", headers=admin).json()
    assert [x["name"] for x in teams] == ["Qadam"] and teams[0]["members"] == 2  # the admin stays outside
    assert len(anon.get("/api/tasks", headers=admin).json()) == 3  # and looks at the first team
