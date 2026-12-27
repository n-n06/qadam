"""Sprints (US13 / F2): the sprint itself, planning tasks into it, and the proposal by due date (ST21, ST25)."""
from datetime import timedelta

import pytest
from conftest import MEMBER, login
from sqlalchemy import text

from app.db import engine, init_db
from app.models import utcnow

TODAY = utcnow().date()


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


def make_sprint(client, name="Спринт 6", start=0, end=11, goal="") -> dict:
    r = client.post("/api/sprints", json={"name": name, "goal": goal, "start_date": day(start), "end_date": day(end)})
    assert r.status_code == 201, r.text
    return r.json()


def task_by_key(client, key: str) -> dict:
    return next(t for t in client.get("/api/tasks").json() if t["key"] == key)


# ------------------------------------------------------------------ the sprint itself
def test_create_sprint_with_name_dates_and_goal(client):
    sprint = make_sprint(client, "  Спринт 6 ", goal="Планировать работу спринтами")
    assert sprint["name"] == "Спринт 6" and sprint["goal"] == "Планировать работу спринтами"
    assert (sprint["start_date"], sprint["end_date"]) == (day(0), day(11))
    assert client.get("/api/sprints").json() == [sprint]


@pytest.mark.parametrize(
    "start,end,state",
    [(1, 5, "planned"), (0, 5, "active"), (-5, 0, "active"), (0, 0, "active"), (-5, -1, "finished")],
)
def test_state_follows_the_dates_and_both_ends_are_inclusive(client, start, end, state):
    assert make_sprint(client, start=start, end=end)["state"] == state


def test_sprints_are_listed_newest_first(client):
    for name, start in [("Второй", 0), ("Первый", -14), ("Третий", 14)]:
        make_sprint(client, name, start, start + 11)
    assert [s["name"] for s in client.get("/api/sprints").json()] == ["Третий", "Второй", "Первый"]


@pytest.mark.parametrize(
    "body",
    [
        {"name": "Наоборот", "start_date": day(5), "end_date": day(1)},
        {"name": "   ", "start_date": day(0), "end_date": day(5)},
        {"name": "Без конца", "start_date": day(0)},
    ],
)
def test_failure_invalid_sprint_is_refused(client, body):
    assert client.post("/api/sprints", json=body).status_code == 422
    assert client.get("/api/sprints").json() == []


@pytest.mark.parametrize("start,end", [(-3, 0), (11, 20), (3, 5), (-3, 20)])
def test_failure_overlapping_dates_are_refused(client, start, end):
    make_sprint(client, "Спринт 6", 0, 11)
    r = client.post("/api/sprints", json={"name": "Другой", "start_date": day(start), "end_date": day(end)})
    assert r.status_code == 409 and "Спринт 6" in r.json()["detail"]


def test_edit_sprint_keeps_what_is_not_sent_and_does_not_overlap_itself(client):
    sprint = make_sprint(client, goal="Старая цель")
    make_sprint(client, "Спринт 7", 14, 25)
    url = f"/api/sprints/{sprint['id']}"

    edited = client.patch(url, json={"goal": "Новая цель", "end_date": day(12)}).json()
    assert edited == {**sprint, "goal": "Новая цель", "end_date": day(12)}

    assert client.patch(url, json={"end_date": day(14)}).status_code == 409  # runs into the next sprint
    assert client.patch(url, json={"end_date": day(-1)}).status_code == 422  # ends before it starts
    assert client.get("/api/sprints").json()[1] == edited


def test_unknown_sprint_is_404(client):
    assert client.patch("/api/sprints/999", json={"name": "x"}).status_code == 404
    assert client.delete("/api/sprints/999").status_code == 404


# ------------------------------------------------------------------ planning tasks
def test_add_and_remove_a_task_is_logged_in_its_history(client):
    sprint = make_sprint(client)
    task = task_by_key(client, "QAD-11")
    assert task["sprint_id"] is None and task["sprint_name"] is None
    url = f"/api/tasks/{task['id']}"

    added = client.patch(url, json={"sprint_id": sprint["id"]}).json()
    assert added["sprint_id"] == sprint["id"] and added["sprint_name"] == "Спринт 6"
    assert [t["key"] for t in client.get("/api/tasks").json() if t["sprint_id"] == sprint["id"]] == ["QAD-11"]

    removed = client.patch(url, json={"sprint_id": None}).json()
    assert removed["sprint_id"] is None and removed["sprint_name"] is None

    events = [e["text"] for e in client.get(url).json()["events"]]
    assert events[:2] == ["Спринт: «Спринт 6» → без спринта", "Спринт: без спринта → «Спринт 6»"]


def test_other_task_edits_do_not_touch_the_sprint(client):
    sprint = make_sprint(client)
    url = f"/api/tasks/{task_by_key(client, 'QAD-11')['id']}"
    client.patch(url, json={"sprint_id": sprint["id"]})
    assert client.patch(url, json={"status": "done"}).json()["sprint_id"] == sprint["id"]


def test_task_can_be_created_inside_a_sprint(client):
    sprint = make_sprint(client)
    task = client.post("/api/tasks", json={"title": "Сразу в спринт", "sprint_id": sprint["id"]}).json()
    assert task["sprint_name"] == "Спринт 6"


def test_failure_unknown_sprint_is_refused(client):
    task = task_by_key(client, "QAD-11")
    assert client.patch(f"/api/tasks/{task['id']}", json={"sprint_id": 999}).status_code == 422
    assert client.post("/api/tasks", json={"title": "x", "sprint_id": 999}).status_code == 422
    assert task_by_key(client, "QAD-11")["sprint_id"] is None and len(client.get("/api/tasks").json()) == 3


def test_deleting_a_sprint_returns_its_tasks_to_the_backlog(client):
    sprint = make_sprint(client)
    task = task_by_key(client, "QAD-11")
    client.patch(f"/api/tasks/{task['id']}", json={"sprint_id": sprint["id"]})

    assert client.delete(f"/api/sprints/{sprint['id']}").status_code == 204
    assert client.get("/api/sprints").json() == []
    detail = client.get(f"/api/tasks/{task['id']}").json()
    assert detail["sprint_id"] is None and "Спринт 6" in detail["events"][0]["text"]


# ------------------------------------------------------------------ roles
def test_member_sees_sprints_but_cannot_manage_them(client):
    sprint = make_sprint(client)
    member = login(client, MEMBER)
    url = f"/api/sprints/{sprint['id']}"
    assert client.get("/api/sprints", headers=member).json() == [sprint]
    new = {"name": "Свой", "start_date": day(20), "end_date": day(25)}
    assert client.post("/api/sprints", headers=member, json=new).status_code == 403
    assert client.patch(url, headers=member, json={"name": "x"}).status_code == 403
    assert client.delete(url, headers=member).status_code == 403


def test_member_plans_only_own_tasks(client):
    sprint = make_sprint(client)
    member = login(client, MEMBER)  # Айгерим: QAD-7 is hers, QAD-9 is Алия's
    for key, status in [("QAD-7", 200), ("QAD-9", 403)]:
        url = f"/api/tasks/{task_by_key(client, key)['id']}"
        assert client.patch(url, headers=member, json={"sprint_id": sprint["id"]}).status_code == status


# ------------------------------------------------------------------ proposal by due date (ST25)
def approve_seeded_draft(client, **edit) -> dict:
    """The seeded draft is due on the coming Friday, i.e. within the next 7 days."""
    draft = client.get("/api/drafts").json()[0]
    if edit:
        assert client.patch(f"/api/drafts/{draft['id']}", json=edit).status_code == 200
    r = client.post(f"/api/drafts/{draft['id']}/approve")
    assert r.status_code == 201, r.text
    return r.json()


def test_approved_task_is_proposed_for_the_sprint_with_its_due_date(client):
    make_sprint(client, "Следующий", 12, 20)
    sprint = make_sprint(client)
    task = approve_seeded_draft(client)
    assert task["due_date"] is not None
    assert (task["suggested_sprint_id"], task["suggested_sprint_name"]) == (sprint["id"], "Спринт 6")
    assert task["sprint_id"] is None  # a proposal, not an automatic assignment

    accepted = client.patch(f"/api/tasks/{task['id']}", json={"sprint_id": task["suggested_sprint_id"]}).json()
    assert accepted["sprint_id"] == sprint["id"] and accepted["suggested_sprint_id"] is None


@pytest.mark.parametrize("due_text", [None, "когда получится", "на следующей неделе"])
def test_unspecified_or_vague_due_date_stays_unplanned(client, due_text):
    make_sprint(client)
    task = approve_seeded_draft(client, due_text=due_text)
    assert task["due_date"] is None and task["suggested_sprint_id"] is None


@pytest.mark.parametrize("due,proposed", [(4, False), (5, True), (9, True), (10, False)])
def test_first_and_last_day_of_the_sprint_are_included(client, due, proposed):
    sprint = make_sprint(client, start=5, end=9)
    task = approve_seeded_draft(client, due_date=day(due))
    assert task["suggested_sprint_id"] == (sprint["id"] if proposed else None)


def test_nothing_is_proposed_for_a_finished_sprint_or_a_done_task(client):
    make_sprint(client, "Прошлый", -10, -1)
    sprint = make_sprint(client)
    overdue = approve_seeded_draft(client, due_date=day(-3))
    assert overdue["suggested_sprint_id"] is None

    task = client.post("/api/tasks", json={"title": "Скоро", "due_text": "завтра"}).json()
    assert task["suggested_sprint_id"] == sprint["id"]
    done = client.patch(f"/api/tasks/{task['id']}", json={"status": "done"}).json()
    assert done["suggested_sprint_id"] is None


def test_proposal_appears_when_the_sprint_is_created_after_the_task(client):
    task = approve_seeded_draft(client)
    assert task["suggested_sprint_id"] is None
    sprint = make_sprint(client)
    assert task_by_key(client, task["key"])["suggested_sprint_id"] == sprint["id"]


def test_retyped_due_wording_of_a_task_moves_the_date_and_the_proposal(client):
    sprint = make_sprint(client)
    task = client.post("/api/tasks", json={"title": "Руками", "due_text": "завтра"}).json()
    assert task["due_date"] == day(1) and task["suggested_sprint_id"] == sprint["id"]

    url = f"/api/tasks/{task['id']}"
    assert client.patch(url, json={"due_text": "послезавтра"}).json()["due_date"] == day(2)
    cleared = client.patch(url, json={"due_text": ""}).json()
    assert cleared["due_date"] is None and cleared["suggested_sprint_id"] is None


# ------------------------------------------------------------------ deployed databases
def test_database_from_before_sprints_is_migrated_on_startup(client):
    """The live server already has a `tasks` table: init_db() must add the column and keep the rows."""
    cascade = " CASCADE" if engine.dialect.name == "postgresql" else ""  # Postgres: other tables' foreign keys go too
    with engine.begin() as conn:
        conn.execute(text(f"DROP TABLE tasks{cascade}"))
        conn.execute(text(f"DROP TABLE sprints{cascade}"))
        conn.execute(
            text(
                "CREATE TABLE tasks (id INTEGER PRIMARY KEY, number INTEGER NOT NULL, title VARCHAR NOT NULL, "
                "description VARCHAR NOT NULL, acceptance_criteria JSON, assignee_id INTEGER, due_text VARCHAR, "
                "due_date DATE, status VARCHAR NOT NULL, origin_meeting_id INTEGER, origin_quote VARCHAR NOT NULL, "
                "created_by_id INTEGER, created_at TIMESTAMP NOT NULL)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO tasks (id, number, title, description, acceptance_criteria, status, origin_quote, created_at) "
                "VALUES (1, 5, 'Старая задача', '', '[]', 'todo', '', '2026-11-20 10:00:00.000000')"
            )
        )
    init_db()

    old = task_by_key(client, "QAD-5")
    assert old["title"] == "Старая задача" and old["sprint_id"] is None
    sprint = make_sprint(client)
    assert client.patch(f"/api/tasks/{old['id']}", json={"sprint_id": sprint["id"]}).json()["sprint_name"] == "Спринт 6"
