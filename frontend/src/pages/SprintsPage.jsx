import { ActionIcon, Box, Button, Card, Group, Modal, SimpleGrid, Stack, Text, Textarea, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconFlag, IconLayoutKanban, IconPencil, IconPlus, IconTrash } from "@tabler/icons-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { SprintSuggestion, SprintSummary } from "../components/sprints.jsx";
import { Banner, EmptyState, Page, UserAvatar } from "../components/ui.jsx";
import { useMe } from "../context.jsx";
import { calendarDay } from "../format.js";
import { useLoad } from "../hooks.js";
import { canEditTask } from "../permissions.js";
import { filterBySprint } from "../sprints.js";

/** Create (no `sprint`) or edit. Deleting asks for a second click and says what happens to the tasks. */
function SprintModal({ sprint, taskCount, onClose, onSaved }) {
  const [f, setF] = useState({
    name: sprint?.name ?? "",
    goal: sprint?.goal ?? "",
    start_date: sprint?.start_date ?? "",
    end_date: sprint?.end_date ?? "",
  });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.currentTarget.value });

  const run = async (fn, message) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      onSaved(message);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  };

  const submit = (e) => {
    e.preventDefault();
    run(() => (sprint ? api.updateSprint(sprint.id, f) : api.createSprint(f)), sprint ? "Спринт сохранён" : "Спринт создан");
  };

  return (
    <Modal opened onClose={onClose} title={<Text fw={600}>{sprint ? "Изменить спринт" : "Новый спринт"}</Text>}>
      <form onSubmit={submit}>
        <Stack>
          {error ? <Banner kind="error">{error}</Banner> : null}
          <TextInput label="Название" value={f.name} onChange={set("name")} maxLength={80} placeholder="Спринт 6" required data-autofocus />
          <Textarea label="Цель" value={f.goal} onChange={set("goal")} maxLength={500} autosize minRows={2} placeholder="Что должно работать к концу спринта" />
          <SimpleGrid cols={2}>
            <TextInput label="Начало" type="date" value={f.start_date} onChange={set("start_date")} required />
            <TextInput label="Окончание" type="date" value={f.end_date} onChange={set("end_date")} min={f.start_date || undefined} required />
          </SimpleGrid>
          {confirmDelete ? (
            <Banner kind="warn" title="Удалить спринт?">
              <Text size="sm" mb="sm">Задачи останутся в бэклоге без спринта: {taskCount}.</Text>
              <Group gap="xs">
                <Button size="xs" color="red" loading={busy} onClick={() => run(() => api.deleteSprint(sprint.id), "Спринт удалён")}>Удалить</Button>
                <Button size="xs" variant="default" onClick={() => setConfirmDelete(false)}>Не удалять</Button>
              </Group>
            </Banner>
          ) : null}
          <Group justify="space-between" mt="sm">
            {sprint && !confirmDelete ? (
              <Button variant="subtle" color="red" leftSection={<IconTrash size={16} />} onClick={() => setConfirmDelete(true)}>Удалить</Button>
            ) : (
              <span />
            )}
            <Group gap="sm">
              <Button variant="default" onClick={onClose}>Отмена</Button>
              <Button type="submit" loading={busy} disabled={!f.name.trim() || !f.start_date || !f.end_date}>
                {sprint ? "Сохранить" : "Создать"}
              </Button>
            </Group>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

/** Unplanned tasks whose due date falls into the sprint. Nothing is planned until somebody clicks. */
function SuggestedTasks({ tasks, onPlan }) {
  const { me, can, byId } = useMe();
  const [busy, setBusy] = useState(false);
  const editable = tasks.filter((t) => canEditTask(me, can, t));

  const planAll = async () => {
    setBusy(true);
    await onPlan(editable);
    setBusy(false);
  };

  return (
    <Box mt="md" pt="md" style={{ borderTop: "1px solid var(--mantine-color-default-border)" }}>
      <Group justify="space-between" mb="xs">
        <Text size="sm" fw={600}>Подходят по сроку: {tasks.length}</Text>
        {editable.length > 1 ? (
          <Button size="compact-sm" variant="subtle" loading={busy} onClick={planAll}>Добавить все ({editable.length})</Button>
        ) : null}
      </Group>
      <Stack gap={6}>
        {tasks.map((t) => (
          <Group key={t.id} gap="sm" wrap="nowrap">
            <Text size="xs" c="dimmed" ff="monospace" style={{ whiteSpace: "nowrap" }}>{t.key}</Text>
            <Text size="sm" truncate style={{ flex: 1, minWidth: 0 }}>{t.title}</Text>
            <Text size="xs" c="dimmed" style={{ whiteSpace: "nowrap" }}>до {calendarDay(t.due_date)}</Text>
            {t.assignee_id ? <UserAvatar user={byId[t.assignee_id]} size="sm" /> : null}
            {editable.includes(t) ? <SprintSuggestion task={t} onAccept={() => onPlan([t])} /> : null}
          </Group>
        ))}
      </Stack>
    </Box>
  );
}

export default function SprintsPage() {
  const { can } = useMe();
  const { data: sprints, error, reload } = useLoad(api.sprints, []);
  const { data: tasks, error: tasksError, reload: reloadTasks } = useLoad(api.tasks, []);
  const [modal, setModal] = useState(null); // { sprint } - sprint is empty when creating
  const [planError, setPlanError] = useState(null);
  const canManage = can("sprints.manage");

  const plan = async (items) => {
    setPlanError(null);
    try {
      for (const t of items) await api.updateTask(t.id, { sprint_id: t.suggested_sprint_id });
    } catch (e) {
      setPlanError(e.message);
    }
    await reloadTasks(true);
  };

  const saved = (message) => {
    setModal(null);
    notifications.show({ color: "teal", message });
    reload(true);
    reloadTasks(true); // new dates change which tasks are proposed
  };

  return (
    <Page
      title="Спринты"
      sub="Цель, даты и прогресс. Задачи с подходящим сроком предлагаются сами, добавляет их человек"
      actions={canManage ? <Button leftSection={<IconPlus size={16} />} onClick={() => setModal({})}>Новый спринт</Button> : null}
    >
      {error ? <Banner kind="error">{error.message}</Banner> : null}
      {tasksError ? <Banner kind="error">{tasksError.message}</Banner> : null}
      {planError ? <Banner kind="error">{planError}</Banner> : null}

      {sprints && !sprints.length ? (
        <Card>
          <EmptyState icon={IconFlag} title="Спринтов пока нет">
            {canManage ? "Создайте первый спринт: название, даты и цель." : "Спринт создаёт руководитель или администратор."}
          </EmptyState>
        </Card>
      ) : null}

      {sprints?.map((s) => {
        const suggested = (tasks ?? []).filter((t) => t.suggested_sprint_id === s.id);
        return (
          <Card key={s.id}>
            <SprintSummary
              sprint={s}
              tasks={filterBySprint(tasks ?? [], String(s.id))}
              actions={
                <Group gap="xs">
                  <Button component={Link} to={`/board?sprint=${s.id}`} size="xs" variant="light" leftSection={<IconLayoutKanban size={15} />}>
                    Доска
                  </Button>
                  {canManage ? (
                    <ActionIcon variant="subtle" color="gray" aria-label={`Изменить ${s.name}`} onClick={() => setModal({ sprint: s })}>
                      <IconPencil size={17} />
                    </ActionIcon>
                  ) : null}
                </Group>
              }
            />
            {suggested.length ? <SuggestedTasks tasks={suggested} onPlan={plan} /> : null}
          </Card>
        );
      })}

      {modal ? (
        <SprintModal
          sprint={modal.sprint}
          taskCount={modal.sprint ? filterBySprint(tasks ?? [], String(modal.sprint.id)).length : 0}
          onClose={() => setModal(null)}
          onSaved={saved}
        />
      ) : null}
    </Page>
  );
}
