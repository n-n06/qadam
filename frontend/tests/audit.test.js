import assert from "node:assert/strict";
import { test } from "node:test";
import { auditChanges } from "../src/audit.js";

const USERS = { 3: { id: 3, name: "Айгерим" } };
const change = (field, before, after) => auditChanges({ changes: [{ field, old: before, new: after }] }, USERS)[0];

test("an assignee is shown by name, an empty one as not specified", () => {
  assert.deepEqual(change("assignee_id", 3, null), {
    field: "assignee_id",
    label: "Исполнитель",
    before: "Айгерим",
    after: "не указано",
  });
  assert.equal(change("assignee_id", null, 42).after, "пользователь №42");
});

test("criteria are joined, an empty list is not specified", () => {
  const c = change("acceptance_criteria", ["Файл скачивается", "Есть дата"], []);
  assert.equal(c.before, "Файл скачивается; Есть дата");
  assert.equal(c.after, "не указано");
});

test("a due date keeps its calendar day in any time zone", () => {
  assert.match(change("due_date", null, "2026-12-11").after, /^11\s/);
});

test("the status change is not repeated next to the action badge", () => {
  assert.deepEqual(auditChanges({ changes: [{ field: "status", old: "pending", new: "approved" }] }, USERS), []);
});
