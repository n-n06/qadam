import { Badge, Button, Group, Progress, Select, Text, Tooltip } from "@mantine/core";
import { IconCalendarPlus } from "@tabler/icons-react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { calendarDay, SPRINT_STATE } from "../format.js";
import { useLoad } from "../hooks.js";
import { ALL, resolveSelection, sprintProgress, UNPLANNED } from "../sprints.js";
import { SPRINT_STATE_COLOR } from "../theme.js";

/**
 * Sprints plus the selected one. The selection lives in the URL (`?sprint=`), so a filtered view can be linked to.
 * `pickDefault(sprints)` decides what to show when the URL says nothing. `selected` is null until sprints are loaded.
 */
export function useSprintFilter(pickDefault) {
  const { data, error } = useLoad(api.sprints, []);
  const [params, setParams] = useSearchParams();
  const sprints = data ?? (error ? [] : null);
  const selected = sprints ? resolveSelection(params.get("sprint"), sprints, pickDefault?.(sprints)) : null;
  return {
    sprints: sprints ?? [],
    error,
    selected,
    sprint: sprints?.find((s) => String(s.id) === selected) ?? null,
    select: (value) => setParams({ sprint: value }, { replace: true }),
  };
}

export function SprintSelect({ filter }) {
  return (
    <Select
      aria-label="Спринт"
      w={240}
      data={[
        { value: ALL, label: "Все задачи" },
        { value: UNPLANNED, label: "Без спринта" },
        ...filter.sprints.map((s) => ({ value: String(s.id), label: s.state === "active" ? `${s.name} · идёт` : s.name })),
      ]}
      value={filter.selected}
      onChange={(v) => v && filter.select(v)}
      allowDeselect={false}
    />
  );
}

/** Name, state, dates, goal and progress. `actions` go to the right of the name. */
export function SprintSummary({ sprint, tasks, actions }) {
  const { done, total, percent } = sprintProgress(tasks);
  return (
    <div>
      <Group justify="space-between" wrap="wrap" gap="xs">
        <Group gap="sm">
          <Text fw={600}>{sprint.name}</Text>
          <Badge variant="light" color={SPRINT_STATE_COLOR[sprint.state]}>{SPRINT_STATE[sprint.state]}</Badge>
          <Text size="sm" c="dimmed">{calendarDay(sprint.start_date)} – {calendarDay(sprint.end_date)}</Text>
        </Group>
        {actions}
      </Group>
      <Text size="sm" mt={6} c={sprint.goal ? undefined : "dimmed"}>
        {sprint.goal ? `Цель: ${sprint.goal}` : "Цель не указана"}
      </Text>
      <Group gap="sm" mt="sm" wrap="nowrap">
        <Progress value={percent} color="teal" style={{ flex: 1 }} aria-label={`Готово ${percent}%`} />
        <Text size="xs" c="dimmed" style={{ whiteSpace: "nowrap" }}>Готово {done} из {total}</Text>
      </Group>
    </div>
  );
}

/** One-click "plan into the sprint that contains the due date". Render only if `task.suggested_sprint_id` is set. */
export function SprintSuggestion({ task, onAccept }) {
  return (
    <Tooltip label={`Срок ${calendarDay(task.due_date)} попадает в этот спринт`} withArrow>
      <Button
        size="compact-xs"
        variant="light"
        leftSection={<IconCalendarPlus size={13} />}
        onClick={(e) => {
          e.stopPropagation(); // the backlog row underneath opens the task
          onAccept(task);
        }}
        onKeyDown={(e) => e.stopPropagation()}
      >
        В «{task.suggested_sprint_name}»
      </Button>
    </Tooltip>
  );
}
