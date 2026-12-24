import assert from "node:assert/strict";
import { test } from "node:test";
import {
  activeSprint,
  ALL,
  filterBySprint,
  plannableSprints,
  resolveSelection,
  sprintProgress,
  UNPLANNED,
} from "../src/sprints.js";

const TASKS = [
  { id: 1, sprint_id: 6, status: "done" },
  { id: 2, sprint_id: 6, status: "in_progress" },
  { id: 3, sprint_id: 7, status: "todo" },
  { id: 4, sprint_id: null, status: "todo" },
];
const SPRINTS = [
  { id: 7, state: "planned" },
  { id: 6, state: "active" },
  { id: 5, state: "finished" },
];
const ids = (items) => items.map((x) => x.id);

test("the board shows only the tasks of the selected sprint", () => {
  assert.deepEqual(ids(filterBySprint(TASKS, "6")), [1, 2]);
  assert.deepEqual(ids(filterBySprint(TASKS, "5")), []);
});

test("all tasks and unplanned tasks can be selected", () => {
  assert.deepEqual(ids(filterBySprint(TASKS, ALL)), [1, 2, 3, 4]);
  assert.deepEqual(ids(filterBySprint(TASKS, UNPLANNED)), [4]);
});

test("selection comes from the URL, a deleted or missing sprint falls back", () => {
  assert.equal(resolveSelection("7", SPRINTS, "6"), "7");
  assert.equal(resolveSelection(ALL, SPRINTS, "6"), ALL);
  assert.equal(resolveSelection(UNPLANNED, SPRINTS, "6"), UNPLANNED);
  assert.equal(resolveSelection("99", SPRINTS, "6"), "6");
  assert.equal(resolveSelection(null, SPRINTS), ALL);
});

test("active sprint is found, or null when no sprint is running", () => {
  assert.equal(activeSprint(SPRINTS).id, 6);
  assert.equal(activeSprint([{ id: 5, state: "finished" }]), null);
});

test("a finished sprint is offered only to a task that is already in it", () => {
  assert.deepEqual(ids(plannableSprints(SPRINTS)), [7, 6]);
  assert.deepEqual(ids(plannableSprints(SPRINTS, 5)), [7, 6, 5]);
});

test("progress counts done tasks and survives an empty sprint", () => {
  assert.deepEqual(sprintProgress(filterBySprint(TASKS, "6")), { done: 1, total: 2, percent: 50 });
  assert.deepEqual(sprintProgress([]), { done: 0, total: 0, percent: 0 });
});
