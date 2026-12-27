// Turns review-log entries (US14) into readable text. No React here, so `npm test` can check it without a browser.
import { calendarDay, TASK_PRIORITY } from "./format.js";

export const AUDIT_ACTION = { edit: "Изменено", approve: "Принято", reject: "Отклонено" };

const FIELD_LABEL = {
  title: "Название",
  description: "Описание",
  acceptance_criteria: "Критерии готовности",
  assignee_id: "Исполнитель",
  due_text: "Срок",
  due_date: "Дата срока",
  priority: "Приоритет",
};

function valueText(field, value, usersById) {
  if (value === null || value === "" || (Array.isArray(value) && !value.length)) return "не указано";
  if (field === "assignee_id") return usersById[value]?.name ?? `пользователь №${value}`;
  if (field === "due_date") return calendarDay(value);
  if (field === "priority") return TASK_PRIORITY[value] ?? String(value);
  return Array.isArray(value) ? value.join("; ") : String(value);
}

/** [{ field, label, before, after }]. The status change is left out: the action badge already says it. */
export function auditChanges(entry, usersById) {
  return entry.changes
    .filter((c) => c.field !== "status")
    .map((c) => ({
      field: c.field,
      label: FIELD_LABEL[c.field] ?? c.field,
      before: valueText(c.field, c.old, usersById),
      after: valueText(c.field, c.new, usersById),
    }));
}
