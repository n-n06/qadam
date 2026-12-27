import assert from "node:assert/strict";
import { test } from "node:test";
import { auditChanges } from "../src/audit.js";
import { ANY, filterByPriority, PRIORITY_OPTIONS } from "../src/priority.js";

// In the order the API returns them: high, medium, low, then newest first.
const TASKS = [
  { id: 4, priority: "high" },
  { id: 3, priority: "medium" },
  { id: 1, priority: "medium" },
  { id: 2, priority: "low" },
];
const ids = (items) => items.map((x) => x.id);

test("the selector offers the priorities in backlog order", () => {
  assert.deepEqual(PRIORITY_OPTIONS.map((o) => o.value), ["high", "medium", "low"]);
  assert.equal(PRIORITY_OPTIONS[0].label, "Высокий");
});

test("filtering keeps the API order and 'any' keeps every task", () => {
  assert.deepEqual(ids(filterByPriority(TASKS, ANY)), [4, 3, 1, 2]);
  assert.deepEqual(ids(filterByPriority(TASKS, "medium")), [3, 1]);
  assert.deepEqual(ids(filterByPriority(TASKS, "low")), [2]);
});

test("a task from an older server without a priority counts as medium", () => {
  assert.deepEqual(ids(filterByPriority([{ id: 9 }], "medium")), [9]);
});

test("a priority change in the review log is shown by name", () => {
  const [c] = auditChanges({ changes: [{ field: "priority", old: "medium", new: "high" }] }, {});
  assert.deepEqual(c, { field: "priority", label: "Приоритет", before: "Средний", after: "Высокий" });
});
