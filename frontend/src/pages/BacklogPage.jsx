import { Button, Card, Group, Select, Table, Text, TextInput } from "@mantine/core";
import { IconListDetails, IconPlus } from "@tabler/icons-react";
import { useState } from "react";
import { api } from "../api.js";
import { useMe } from "../context.jsx";
import { DeliverableIcon } from "../components/deliverable.jsx";
import { SprintSelect, SprintSuggestion, useSprintFilter } from "../components/sprints.jsx";
import { Banner, EmptyState, Page, PriorityBadge, TaskStatusBadge, UserAvatar } from "../components/ui.jsx";
import TaskModal from "../components/TaskModal.jsx";
import { dayMonth } from "../format.js";
import { useLoad } from "../hooks.js";
import { canEditTask } from "../permissions.js";
import { ANY, filterByPriority, PRIORITY_OPTIONS } from "../priority.js";
import { filterBySprint } from "../sprints.js";

export function originLabel(t) {
  return t.origin_meeting_id ? `Со встречи ${dayMonth(t.origin_meeting_date)}` : "Создано вручную";
}

export default function BacklogPage() {
  const { me, byId, can } = useMe();
  const { data: tasks, error, reload } = useLoad(api.tasks, []);
  const filter = useSprintFilter();
  const [priority, setPriority] = useState(ANY);
  const shown = tasks && filter.selected ? filterByPriority(filterBySprint(tasks, filter.selected), priority) : null;
  const [open, setOpen] = useState(null);
  const [title, setTitle] = useState("");
  const [newPriority, setNewPriority] = useState("medium");
  const canPrioritize = can("tasks.prioritize");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState(null);

  const add = async (e) => {
    e.preventDefault();
    if (!title.trim()) return;
    setBusy(true);
    try {
      // While one sprint is selected, a new task goes into it - otherwise it would vanish from the filtered list.
      await api.createTask({ title, sprint_id: filter.sprint?.id ?? null, ...(canPrioritize ? { priority: newPriority } : {}) });
      setTitle("");
      setNewPriority("medium");
      setActionError(null);
      reload(true);
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const acceptSuggestion = async (task) => {
    try {
      await api.updateTask(task.id, { sprint_id: task.suggested_sprint_id });
      setActionError(null);
    } catch (err) {
      setActionError(err.message);
    }
    reload(true);
  };

  return (
    <Page
      title="Бэклог"
      sub="Только принятые задачи — те, что человек принял из встречи или создал сам. Сначала высокий приоритет"
      actions={
        <Group gap="sm">
          <Select
            aria-label="Приоритет"
            w={190}
            data={[{ value: ANY, label: "Любой приоритет" }, ...PRIORITY_OPTIONS]}
            value={priority}
            onChange={(v) => v && setPriority(v)}
            allowDeselect={false}
          />
          <SprintSelect filter={filter} />
        </Group>
      }
    >
      {error ? <Banner kind="error">{error.message}</Banner> : null}
      {filter.error ? <Banner kind="error">{filter.error.message}</Banner> : null}
      {actionError ? <Banner kind="error">{actionError}</Banner> : null}

      {can("tasks.create") ? (
        <form onSubmit={add}>
          <Group gap="sm" wrap="nowrap">
            <TextInput
              style={{ flex: 1 }}
              value={title}
              onChange={(e) => setTitle(e.currentTarget.value)}
              placeholder={filter.sprint ? `Новая задача в «${filter.sprint.name}»…` : "Новая задача вручную…"}
              aria-label="Название новой задачи"
              leftSection={<IconPlus size={16} />}
            />
            {canPrioritize ? (
              <Select
                aria-label="Приоритет новой задачи"
                w={150}
                data={PRIORITY_OPTIONS}
                value={newPriority}
                onChange={(v) => v && setNewPriority(v)}
                allowDeselect={false}
              />
            ) : null}
            <Button type="submit" disabled={!title.trim()} loading={busy}>Добавить</Button>
          </Group>
        </form>
      ) : null}

      <Card p={0}>
        {tasks && !tasks.length ? (
          <EmptyState icon={IconListDetails} title="Задач пока нет">
            Примите предложения ИИ на странице «Проверка» или добавьте задачу вручную.
          </EmptyState>
        ) : shown && !shown.length ? (
          <EmptyState icon={IconListDetails} title="Здесь задач нет">
            Выберите другой спринт или приоритет, либо «Все задачи» и «Любой приоритет».
          </EmptyState>
        ) : (
          <Table.ScrollContainer minWidth={980}>
            <Table highlightOnHover verticalSpacing="sm" horizontalSpacing="lg">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th w={100}>Ключ</Table.Th>
                  <Table.Th w={150}>Приоритет</Table.Th>
                  <Table.Th>Задача</Table.Th>
                  <Table.Th w={160}>Исполнитель</Table.Th>
                  <Table.Th w={110}>Срок</Table.Th>
                  <Table.Th w={160}>Спринт</Table.Th>
                  <Table.Th w={150}>Статус</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {shown?.map((t) => {
                  const assignee = byId[t.assignee_id];
                  return (
                    <Table.Tr
                      key={t.id}
                      className="row-link"
                      tabIndex={0}
                      onClick={() => setOpen(t.id)}
                      onKeyDown={(e) => e.key === "Enter" && setOpen(t.id)}
                    >
                      <Table.Td><Text size="sm" c="dimmed" ff="monospace" style={{ whiteSpace: "nowrap" }}>{t.key}</Text></Table.Td>
                      <Table.Td><PriorityBadge priority={t.priority} /></Table.Td>
                      <Table.Td>
                        <Text size="sm" fw={500}>{t.title}</Text>
                        <Group gap={4} wrap="nowrap">
                          <Text size="xs" c="dimmed">{originLabel(t)}</Text>
                          <DeliverableIcon url={t.deliverable_url} size="xs" />
                        </Group>
                      </Table.Td>
                      <Table.Td>
                        {assignee ? (
                          <Group gap="xs" wrap="nowrap">
                            <UserAvatar user={assignee} size="sm" />
                            <Text size="sm">{assignee.name}</Text>
                          </Group>
                        ) : (
                          <Text size="sm" c="dimmed">—</Text>
                        )}
                      </Table.Td>
                      <Table.Td><Text size="sm" c={t.due_text ? undefined : "dimmed"}>{t.due_text ?? "—"}</Text></Table.Td>
                      <Table.Td>
                        {t.suggested_sprint_id && canEditTask(me, can, t) ? (
                          <SprintSuggestion task={t} onAccept={acceptSuggestion} />
                        ) : (
                          <Text size="sm" c={t.sprint_name ? undefined : "dimmed"}>{t.sprint_name ?? "—"}</Text>
                        )}
                      </Table.Td>
                      <Table.Td><TaskStatusBadge status={t.status} /></Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Card>
      {open ? <TaskModal taskId={open} onClose={() => setOpen(null)} onChanged={() => reload(true)} /> : null}
    </Page>
  );
}
