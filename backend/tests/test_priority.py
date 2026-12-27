"""Prioritized backlog (F1, Practice 2 and Class Work Week 4 must-have): high / medium / low priority on tasks.

The backlog is ordered by priority, then newest first. The AI never sets a priority: a lead chooses it on the review
card or on the task, and only leads and admins may change it, because the order of the backlog is the Product Owner's
decision. Every change is written to the task history, and a change on a draft to the review log (US14).
"""
import pytest
from conftest import MEMBER, login
from sqlalchemy import text

from app.db import engine, init_db


def keys(client) -> list[str]:
    return [t["key"] for t in client.get("/api/tasks").json()]


def task_by_key(client, key: str) -> dict:
    return next(t for t in client.get("/api/tasks").json() if t["key"] == key)


def test_new_tasks_and_drafts_start_at_medium(client):
    assert {t["priority"] for t in client.get("/api/tasks").json()} == {"medium"}
    assert client.get("/api/drafts").json()[0]["priority"] == "medium"  # the AI does not choose a priority
    assert client.post("/api/tasks", json={"title": "Без приоритета"}).json()["priority"] == "medium"


def test_backlog_is_ordered_by_priority_then_newest_first(client):
    assert keys(client) == ["QAD-11", "QAD-9", "QAD-7"]  # all medium: newest first, as before
    client.patch(f"/api/tasks/{task_by_key(client, 'QAD-7')['id']}", json={"priority": "high"})
    client.patch(f"/api/tasks/{task_by_key(client, 'QAD-11')['id']}", json={"priority": "low"})
    created = client.post("/api/tasks", json={"title": "Срочно", "priority": "high"}).json()
    assert created["key"] == "QAD-12" and created["priority"] == "high"
    assert keys(client) == ["QAD-12", "QAD-7", "QAD-9", "QAD-11"]


def test_priority_change_is_written_to_the_task_history(client):
    task = task_by_key(client, "QAD-9")
    r = client.patch(f"/api/tasks/{task['id']}", json={"priority": "high"})
    assert r.status_code == 200 and r.json()["priority"] == "high"
    events = client.get(f"/api/tasks/{task['id']}").json()["events"]
    assert events[0]["text"] == "Приоритет: Средний → Высокий"

    client.patch(f"/api/tasks/{task['id']}", json={"priority": "high", "title": "Подключить выгрузку CSV"})
    assert len(client.get(f"/api/tasks/{task['id']}").json()["events"]) == len(events)  # same value: no new entry


def test_manual_task_with_a_priority_says_so_in_its_history(client):
    task = client.post("/api/tasks", json={"title": "Срочно", "priority": "low"}).json()
    events = client.get(f"/api/tasks/{task['id']}").json()["events"]
    assert events[-1]["text"] == "Задача создана вручную, приоритет: низкий"


@pytest.mark.parametrize("value", ["urgent", "", 3, "HIGH"])
def test_failure_unknown_priority_is_refused(client, value):
    task = task_by_key(client, "QAD-9")
    assert client.patch(f"/api/tasks/{task['id']}", json={"priority": value}).status_code == 422
    assert client.post("/api/tasks", json={"title": "x", "priority": value}).status_code == 422
    assert task_by_key(client, "QAD-9")["priority"] == "medium"


def test_null_priority_keeps_the_current_one(client):
    task = task_by_key(client, "QAD-9")
    client.patch(f"/api/tasks/{task['id']}", json={"priority": "low"})
    assert client.patch(f"/api/tasks/{task['id']}", json={"priority": None}).json()["priority"] == "low"


def test_failure_member_cannot_change_a_priority_even_on_own_task(anon):
    anon.headers.update(login(anon, MEMBER))  # Айгерим, assignee of QAD-7
    own = task_by_key(anon, "QAD-7")
    r = anon.patch(f"/api/tasks/{own['id']}", json={"priority": "high", "status": "todo"})
    assert r.status_code == 403 and r.json()["detail"] == "Приоритет задаёт руководитель"
    after = task_by_key(anon, "QAD-7")
    assert (after["priority"], after["status"]) == ("medium", "done")  # the refused request changed nothing

    assert anon.patch(f"/api/tasks/{own['id']}", json={"status": "todo"}).status_code == 200  # other fields still hers
    assert anon.post("/api/tasks", json={"title": "Моя", "priority": "high"}).status_code == 403
    assert anon.post("/api/tasks", json={"title": "Моя"}).json()["priority"] == "medium"
    assert "tasks.prioritize" not in anon.get("/api/auth/me").json()["permissions"]


def test_reviewer_sets_the_priority_before_approving_and_the_task_keeps_it(client):
    draft = client.get("/api/drafts").json()[0]
    edited = client.patch(f"/api/drafts/{draft['id']}", json={"priority": "high"})
    assert edited.status_code == 200 and edited.json()["priority"] == "high"
    assert client.patch(f"/api/drafts/{draft['id']}", json={"priority": None}).json()["priority"] == "high"

    task = client.post(f"/api/drafts/{draft['id']}/approve").json()
    assert task["priority"] == "high" and keys(client)[0] == task["key"]

    log = client.get("/api/audit").json()
    edit = next(e for e in log if e["action"] == "edit")
    assert {"field": "priority", "old": "medium", "new": "high"} in edit["changes"]


def test_failure_unknown_priority_on_a_draft_is_refused(client):
    draft = client.get("/api/drafts").json()[0]
    assert client.patch(f"/api/drafts/{draft['id']}", json={"priority": "urgent"}).status_code == 422
    assert client.get("/api/drafts").json()[0]["priority"] == "medium"


def test_database_from_before_priorities_is_migrated_on_startup(client):
    """The live server already has `tasks` and `draft_tasks` without the column: old rows become medium."""
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE tasks DROP COLUMN priority"))
        conn.execute(text("ALTER TABLE draft_tasks DROP COLUMN priority"))
    init_db()

    assert {t["priority"] for t in client.get("/api/tasks").json()} == {"medium"}
    assert client.get("/api/drafts").json()[0]["priority"] == "medium"
    task = task_by_key(client, "QAD-9")
    assert client.patch(f"/api/tasks/{task['id']}", json={"priority": "high"}).json()["priority"] == "high"
    assert keys(client)[0] == "QAD-9"
