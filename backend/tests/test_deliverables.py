"""The result of a task: a link to a Google Doc, a GitHub pull request or another page with the finished work.

Anybody who may edit the task sets it on the task card. Only http(s) links are accepted, because the page shows the
value as a link people click; an empty value removes it. Every change goes into the task history (F3).
"""
import pytest
from conftest import MEMBER, login
from sqlalchemy import text

from app.db import engine, init_db

PR = "https://github.com/n-n06/qadam/pull/6"
DOC = "https://docs.google.com/document/d/abc123/edit"


def task_by_key(client, key: str) -> dict:
    return next(t for t in client.get("/api/tasks").json() if t["key"] == key)


def history(client, task_id: int) -> list[str]:
    return [e["text"] for e in client.get(f"/api/tasks/{task_id}").json()["events"]]


def test_a_task_starts_without_a_result(client):
    assert {t["deliverable_url"] for t in client.get("/api/tasks").json()} == {None}
    assert client.post("/api/tasks", json={"title": "Новая"}).json()["deliverable_url"] is None


def test_set_change_and_remove_the_result_each_in_the_history(client):
    task = task_by_key(client, "QAD-9")
    r = client.patch(f"/api/tasks/{task['id']}", json={"deliverable_url": f"  {PR}  "})
    assert r.status_code == 200 and r.json()["deliverable_url"] == PR  # spaces around the link are dropped
    assert client.get(f"/api/tasks/{task['id']}").json()["deliverable_url"] == PR
    assert history(client, task["id"])[0] == f"Результат: не указан → {PR}"

    client.patch(f"/api/tasks/{task['id']}", json={"deliverable_url": DOC})
    assert history(client, task["id"])[0] == f"Результат: {PR} → {DOC}"

    count = len(history(client, task["id"]))
    client.patch(f"/api/tasks/{task['id']}", json={"deliverable_url": DOC, "status": task["status"]})
    assert len(history(client, task["id"])) == count  # the same link again: no new entry

    assert client.patch(f"/api/tasks/{task['id']}", json={"deliverable_url": ""}).json()["deliverable_url"] is None
    assert history(client, task["id"])[0] == f"Результат: {DOC} → не указан"
    assert client.patch(f"/api/tasks/{task['id']}", json={"deliverable_url": None}).json()["deliverable_url"] is None


def test_other_fields_leave_the_result_alone(client):
    task = task_by_key(client, "QAD-9")
    client.patch(f"/api/tasks/{task['id']}", json={"deliverable_url": PR})
    assert client.patch(f"/api/tasks/{task['id']}", json={"status": "done"}).json()["deliverable_url"] == PR


@pytest.mark.parametrize(
    "value",
    [
        "javascript:alert(1)",
        "data:text/html,<b>x</b>",
        "github.com/n-n06/qadam/pull/6",  # no scheme
        "ftp://example.com/file",
        "https://",
        "https://exa mple.com",
        "http://[::1",
        "https://example.com/" + "a" * 1000,
    ],
)
def test_failure_only_a_web_link_is_accepted(client, value):
    task = task_by_key(client, "QAD-9")
    r = client.patch(f"/api/tasks/{task['id']}", json={"deliverable_url": value, "status": "in_progress"})
    assert r.status_code == 422 and "https://" in r.json()["detail"]
    after = task_by_key(client, "QAD-9")
    assert after["deliverable_url"] is None and after["status"] == task["status"]  # the refused request changed nothing


def test_member_sets_the_result_only_on_own_task(anon):
    anon.headers.update(login(anon, MEMBER))  # Айгерим: QAD-7 is hers, QAD-9 is Алия's
    own, other = task_by_key(anon, "QAD-7"), task_by_key(anon, "QAD-9")
    assert anon.patch(f"/api/tasks/{own['id']}", json={"deliverable_url": PR}).json()["deliverable_url"] == PR
    assert anon.patch(f"/api/tasks/{other['id']}", json={"deliverable_url": PR}).status_code == 403
    assert task_by_key(anon, "QAD-9")["deliverable_url"] is None


def test_database_from_before_results_is_migrated_on_startup(client):
    """The live server already has `tasks` without the column: old tasks get no link, and a link can be set."""
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE tasks DROP COLUMN deliverable_url"))
    init_db()

    assert {t["deliverable_url"] for t in client.get("/api/tasks").json()} == {None}
    task = task_by_key(client, "QAD-9")
    assert client.patch(f"/api/tasks/{task['id']}", json={"deliverable_url": PR}).json()["deliverable_url"] == PR
