"""Review log (US14): who edited, approved or rejected an AI draft, with old and new values (ST23, ST24)."""
from datetime import datetime, timedelta, timezone

from conftest import ADMIN, LEAD, MEMBER, login

LEAD_ID, AIGERIM_ID = 2, 3  # seeded: Алия, Ерлан, Айгерим


def seeded_draft(client) -> dict:
    return client.get("/api/drafts").json()[0]


def audit_log(client, **kwargs) -> list[dict]:
    r = client.get("/api/audit", **kwargs)
    assert r.status_code == 200, r.text
    return r.json()


def changes(entry: dict) -> dict:
    return {c["field"]: (c["old"], c["new"]) for c in entry["changes"]}


# ------------------------------------------------------------------ one entry per action
def test_edit_is_logged_with_user_time_and_old_and_new_values(client):
    draft = seeded_draft(client)
    r = client.patch(
        f"/api/drafts/{draft['id']}",
        json={"title": "Выгрузка в Excel", "assignee_id": None, "acceptance_criteria": ["Файл скачивается"]},
    )
    assert r.status_code == 200

    [entry] = audit_log(client)
    assert (entry["action"], entry["actor_id"], entry["draft_id"]) == ("edit", LEAD_ID, draft["id"])
    assert entry["meeting_title"] == "Планирование спринта" and entry["draft_title"] == "Выгрузка в Excel"
    assert entry["task_id"] is None
    assert changes(entry) == {
        "title": ("Выгрузка недельного отчёта", "Выгрузка в Excel"),
        "acceptance_criteria": (draft["acceptance_criteria"], ["Файл скачивается"]),
        "assignee_id": (AIGERIM_ID, None),
    }
    logged_at = datetime.fromisoformat(entry["created_at"]).replace(tzinfo=timezone.utc)
    assert abs(datetime.now(timezone.utc) - logged_at) < timedelta(minutes=1)


def test_retyped_due_wording_logs_the_recomputed_date_too(client):
    draft = seeded_draft(client)
    client.patch(f"/api/drafts/{draft['id']}", json={"due_text": "когда получится"})
    assert changes(audit_log(client)[0]) == {
        "due_text": ("пятница", "когда получится"),
        "due_date": (draft["due_date"], None),
    }


def test_approval_is_logged_with_the_task_it_created(client):
    draft = seeded_draft(client)
    task = client.post(f"/api/drafts/{draft['id']}/approve").json()
    [entry] = audit_log(client)
    assert (entry["action"], entry["actor_id"], entry["task_id"]) == ("approve", LEAD_ID, task["id"])
    assert changes(entry) == {"status": ("pending", "approved")}


def test_rejection_is_logged_without_a_task(client):
    draft = seeded_draft(client)
    client.post(f"/api/drafts/{draft['id']}/reject")
    [entry] = audit_log(client)
    assert (entry["action"], entry["actor_id"], entry["task_id"]) == ("reject", LEAD_ID, None)
    assert changes(entry) == {"status": ("pending", "rejected")}


def test_each_action_adds_an_entry_and_the_newest_is_first(client):
    draft = seeded_draft(client)
    client.patch(f"/api/drafts/{draft['id']}", json={"title": "Первая правка"})
    admin = login(client, ADMIN)
    client.patch(f"/api/drafts/{draft['id']}", headers=admin, json={"title": "Вторая правка"})
    client.post(f"/api/drafts/{draft['id']}/approve")

    log = audit_log(client)
    assert [(e["action"], e["actor_id"]) for e in log] == [("approve", LEAD_ID), ("edit", 1), ("edit", LEAD_ID)]
    assert changes(log[1])["title"] == ("Первая правка", "Вторая правка")


# ------------------------------------------------------------------ what must not be logged
def test_saving_without_changes_is_not_an_edit(client):
    draft = seeded_draft(client)
    same = {k: draft[k] for k in ("title", "description", "acceptance_criteria", "assignee_id", "due_text")}
    assert client.patch(f"/api/drafts/{draft['id']}", json=same).status_code == 200
    assert audit_log(client) == []


def test_failure_refused_actions_leave_no_entry(client):
    draft = seeded_draft(client)
    url = f"/api/drafts/{draft['id']}"
    member = login(client, MEMBER)
    assert client.post(f"{url}/approve", headers=member).status_code == 403
    assert client.patch(url, json={"title": "  "}).status_code == 422
    assert audit_log(client) == []

    client.post(f"{url}/reject")
    assert client.post(f"{url}/approve").status_code == 409
    assert [e["action"] for e in audit_log(client)] == ["reject"]


# ------------------------------------------------------------------ access and lifetime
def test_only_approvers_read_the_log(anon):
    assert anon.get("/api/audit", headers=login(anon, MEMBER)).status_code == 403
    assert anon.get("/api/audit", headers=login(anon, LEAD)).status_code == 200
    assert anon.get("/api/audit", headers=login(anon, ADMIN)).status_code == 200


def test_log_survives_reprocessing_that_deletes_the_pending_draft(client):
    draft = seeded_draft(client)
    client.patch(f"/api/drafts/{draft['id']}", json={"title": "Моя правка"})
    assert client.post(f"/api/meetings/{draft['meeting_id']}/reprocess").status_code == 202
    assert "Моя правка" not in [d["title"] for d in client.get("/api/drafts").json()]  # the draft was replaced

    [entry] = audit_log(client)
    assert entry["draft_title"] == "Моя правка" and entry["meeting_title"] == "Планирование спринта"


# ------------------------------------------------------------------ regression of the main journey (ST24)
def test_main_journey_from_meeting_to_a_finished_sprint_task(client):
    """Transcript -> draft -> edit -> approve -> proposed sprint -> planned -> done, traceable at every step."""
    today = datetime.now(timezone.utc).date()
    sprint = client.post(
        "/api/sprints",
        json={"name": "Спринт 6", "start_date": str(today), "end_date": str(today + timedelta(days=11))},
    ).json()

    meeting = client.post("/api/meetings", json={"title": "Стендап"}).json()
    text = "Ерлан: Нужно обновить документацию. Пусть сделает Айгерим, срок — завтра."
    assert client.post(f"/api/meetings/{meeting['id']}/transcript", json={"text": text}).status_code == 202
    [draft] = client.get(f"/api/meetings/{meeting['id']}").json()["drafts"]
    assert (draft["assignee_id"], draft["due_text"]) == (AIGERIM_ID, "завтра")
    assert len(client.get("/api/tasks").json()) == 3  # nothing on the board before the review

    client.patch(f"/api/drafts/{draft['id']}", json={"title": "Обновить документацию API"})
    task = client.post(f"/api/drafts/{draft['id']}/approve").json()
    assert task["title"] == "Обновить документацию API" and task["suggested_sprint_id"] == sprint["id"]

    member = login(client, MEMBER)  # the assignee plans and finishes the task
    url = f"/api/tasks/{task['id']}"
    assert client.patch(url, headers=member, json={"sprint_id": sprint["id"]}).status_code == 200
    assert client.patch(url, headers=member, json={"status": "done"}).json()["sprint_name"] == "Спринт 6"

    history = [(e["text"], e["actor_id"]) for e in client.get(url).json()["events"]]
    assert history == [
        ("Статус: К выполнению → Готово", AIGERIM_ID),
        ("Спринт: без спринта → «Спринт 6»", AIGERIM_ID),
        ("Принято со встречи «Стендап»", LEAD_ID),
    ]
    assert [(e["action"], e["draft_title"]) for e in audit_log(client)] == [
        ("approve", "Обновить документацию API"),
        ("edit", "Обновить документацию API"),
    ]
