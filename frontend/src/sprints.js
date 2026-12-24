// Sprint selection and progress. No React here, so `npm test` can check it without a browser.

export const ALL = "all";
export const UNPLANNED = "none";

/** Tasks for a selector value: ALL, UNPLANNED (in no sprint) or a sprint id as a string, the way it is in the URL. */
export function filterBySprint(tasks, selected) {
  if (selected === ALL) return tasks;
  if (selected === UNPLANNED) return tasks.filter((t) => !t.sprint_id);
  return tasks.filter((t) => String(t.sprint_id) === selected);
}

export const activeSprint = (sprints) => sprints.find((s) => s.state === "active") ?? null;

/** What to show for `?sprint=...`. A missing value or a sprint that no longer exists gives the fallback. */
export function resolveSelection(param, sprints, fallback = ALL) {
  const known = param === ALL || param === UNPLANNED || sprints.some((s) => String(s.id) === param);
  return known ? param : fallback;
}

/** Sprints a task can be moved into: not finished ones, plus the one it is already in. */
export const plannableSprints = (sprints, currentId = null) =>
  sprints.filter((s) => s.state !== "finished" || s.id === currentId);

export function sprintProgress(tasks) {
  const done = tasks.filter((t) => t.status === "done").length;
  return { done, total: tasks.length, percent: tasks.length ? Math.round((done / tasks.length) * 100) : 0 };
}
