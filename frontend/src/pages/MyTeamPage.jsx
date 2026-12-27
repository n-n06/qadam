import { ActionIcon, Badge, Button, Card, Group, Stack, Table, Text, Tooltip } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconRefresh, IconUserMinus } from "@tabler/icons-react";
import { useState } from "react";
import { api } from "../api.js";
import { TeamCode } from "../components/TeamCode.jsx";
import { Banner, Page, UserAvatar } from "../components/ui.jsx";
import { useMe } from "../context.jsx";
import { ROLE_LABEL } from "../format.js";
import { useLoad } from "../hooks.js";
import { teamMembers } from "../teams.js";
import { ROLE_COLOR } from "../theme.js";

const ROLE_ORDER = { lead: 0, admin: 1, member: 2 };

/** «Команда» for leads and members: who is in the team; the lead also invites people by code and removes them.
 *  Admins get TeamPage, which manages every team. */
export default function MyTeamPage() {
  const { me, team, users, can, reloadUsers } = useMe();
  const { data: teams, error, reload } = useLoad(api.teams, []);
  const [actionError, setActionError] = useState(null);
  const own = teams?.find((t) => t.id === team.id);
  const leads = can("team.manage_own");
  const people = [...teamMembers(users, team.id)].sort(
    (a, b) => ROLE_ORDER[a.role] - ROLE_ORDER[b.role] || a.name.localeCompare(b.name, "ru")
  );

  const act = async (question, call, message) => {
    if (!window.confirm(question)) return;
    try {
      await call();
      setActionError(null);
      notifications.show({ color: "teal", message });
      reload(true);
      reloadUsers();
    } catch (e) {
      setActionError(e.message);
    }
  };

  const renew = () =>
    act(
      "Выдать новый код? Старый перестанет работать. Те, кто уже в команде, останутся.",
      () => api.renewCode(team.id),
      "Новый код выдан"
    );

  const remove = (u) =>
    act(
      `Убрать ${u.name} из команды? Незавершённые задачи этого человека станут «не указан». ` +
        "Аккаунт останется: вернуться можно по коду команды.",
      () => api.removeMember(team.id, u.id),
      `${u.name} больше не в команде`
    );

  return (
    <Page title={team.name} sub={leads ? "Приглашайте людей кодом команды" : "Люди вашей команды"}>
      {error ? <Banner kind="error">{error.message}</Banner> : null}
      {actionError ? <Banner kind="error">{actionError}</Banner> : null}

      <Card padding="lg">
        <Text fw={600} mb={6}>Код команды</Text>
        {leads && own?.code ? (
          <Stack gap="sm" align="flex-start">
            <TeamCode code={own.code} size="xl" ml={-10} />
            <Text size="sm" c="dimmed" maw={620}>
              Нажмите на код, чтобы скопировать, и отправьте тем, кого приглашаете. Они регистрируются в Qadam,
              вводят код и вступают как участники. Код открывает данные команды: не публикуйте его.
            </Text>
            <Button size="compact-sm" variant="default" leftSection={<IconRefresh size={14} />} onClick={renew}>
              Выдать новый код
            </Button>
          </Stack>
        ) : (
          <Text size="sm" c="dimmed">Чтобы пригласить человека, попросите код у руководителя команды.</Text>
        )}
      </Card>

      <Text fw={600} mt="sm">Участники · {people.length}</Text>
      <Card p={0}>
        <Table verticalSpacing="sm" horizontalSpacing="lg">
          <Table.Tbody>
            {people.map((u) => (
              <Table.Tr key={u.id}>
                <Table.Td>
                  <Group gap="sm" wrap="nowrap">
                    <UserAvatar user={u} size="md" />
                    <Text size="sm" fw={500}>{u.name}{u.id === me.id ? " (вы)" : ""}</Text>
                  </Group>
                </Table.Td>
                <Table.Td w={170}>
                  <Badge variant="light" color={ROLE_COLOR[u.role]} tt="none" size="md">{ROLE_LABEL[u.role] ?? u.role}</Badge>
                </Table.Td>
                <Table.Td w={60}>
                  {leads && u.id !== me.id && u.role !== "admin" ? (
                    <Tooltip label="Убрать из команды" withArrow>
                      <ActionIcon variant="subtle" color="red" aria-label={`Убрать ${u.name} из команды`} onClick={() => remove(u)}>
                        <IconUserMinus size={18} />
                      </ActionIcon>
                    </Tooltip>
                  ) : null}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Card>
    </Page>
  );
}
