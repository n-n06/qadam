import { Anchor, Badge, Card, Group, Stack, Table, Text } from "@mantine/core";
import { IconHistory } from "@tabler/icons-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { AUDIT_ACTION, auditChanges } from "../audit.js";
import TaskModal from "../components/TaskModal.jsx";
import { Banner, EmptyState, Page, UserAvatar } from "../components/ui.jsx";
import { useMe } from "../context.jsx";
import { dateTime } from "../format.js";
import { useLoad } from "../hooks.js";
import { AUDIT_ACTION_COLOR } from "../theme.js";

/** Review log for approvers (US14): who edited, approved or rejected an AI proposal, and what changed. */
export default function AuditPage() {
  const { byId } = useMe();
  const { data: entries, error } = useLoad(api.audit, []);
  const [openTask, setOpenTask] = useState(null);

  return (
    <Page title="Журнал решений" sub="Кто изменил, принял или отклонил предложение ИИ. Записи нельзя изменить или удалить">
      {error ? <Banner kind="error">{error.message}</Banner> : null}
      <Card p={0}>
        {entries && !entries.length ? (
          <EmptyState icon={IconHistory} title="Решений пока нет">
            Запись появится, когда кто-нибудь изменит, примет или отклонит предложение на странице «Проверка».
          </EmptyState>
        ) : (
          <Table.ScrollContainer minWidth={820}>
            <Table verticalSpacing="sm" horizontalSpacing="lg">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th w={140}>Когда</Table.Th>
                  <Table.Th w={170}>Кто</Table.Th>
                  <Table.Th w={130}>Решение</Table.Th>
                  <Table.Th>Предложение и изменения</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {entries?.map((e) => {
                  const actor = byId[e.actor_id];
                  return (
                    <Table.Tr key={e.id} style={{ verticalAlign: "top" }}>
                      <Table.Td><Text size="sm" c="dimmed">{dateTime(e.created_at)}</Text></Table.Td>
                      <Table.Td>
                        <Group gap="xs" wrap="nowrap">
                          <UserAvatar user={actor} size="sm" />
                          <Text size="sm">{actor?.name ?? "—"}</Text>
                        </Group>
                      </Table.Td>
                      <Table.Td>
                        <Badge variant="light" color={AUDIT_ACTION_COLOR[e.action]}>{AUDIT_ACTION[e.action]}</Badge>
                      </Table.Td>
                      <Table.Td>
                        <Text size="sm" fw={500}>{e.draft_title}</Text>
                        <Text size="xs" c="dimmed">
                          <Anchor component={Link} to={`/meetings/${e.meeting_id}`} inherit>«{e.meeting_title}»</Anchor>
                          {e.task_id ? (
                            <>
                              {" · "}
                              <Anchor component="button" type="button" inherit onClick={() => setOpenTask(e.task_id)}>
                                открыть задачу
                              </Anchor>
                            </>
                          ) : null}
                        </Text>
                        <Stack gap={2} mt={4}>
                          {auditChanges(e, byId).map((c) => (
                            <Text key={c.field} size="sm">
                              <Text span inherit c="dimmed">{c.label}: </Text>
                              <Text span inherit td="line-through" c="dimmed">{c.before}</Text>
                              {" → "}
                              {c.after}
                            </Text>
                          ))}
                        </Stack>
                      </Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Card>
      {openTask ? <TaskModal taskId={openTask} onClose={() => setOpenTask(null)} /> : null}
    </Page>
  );
}
