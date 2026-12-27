// Task priority (F1, prioritized backlog). No React here, so `npm test` can check it without a browser.
// The API already returns tasks in backlog order (high, medium, low, then newest first); this only filters.
import { TASK_PRIORITY } from "./format.js";

export const ANY = "any";

export const PRIORITY_OPTIONS = Object.entries(TASK_PRIORITY).map(([value, label]) => ({ value, label }));

/** Tasks for a selector value: ANY or one priority. The order the API gave is kept. */
export const filterByPriority = (tasks, selected) =>
  selected === ANY ? tasks : tasks.filter((t) => (t.priority ?? "medium") === selected);
