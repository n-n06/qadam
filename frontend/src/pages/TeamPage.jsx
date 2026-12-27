import {
  ActionIcon,
  Badge,
  Button,
  Card,
  Group,
  Menu,
  Modal,
  PasswordInput,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
  Tooltip,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import {
  IconDots,
  IconEye,
  IconKey,
  IconPencil,
  IconPlus,
  IconRefresh,
  IconTrash,
  IconUserCheck,
  IconUserOff,
  IconUserPlus,
} from "@tabler/icons-react";
import { useState } from "react";
import { api } from "../api.js";
import { useMe } from "../context.jsx";
import { TeamCode } from "../components/TeamCode.jsx";
import { Banner, Page, UserAvatar } from "../components/ui.jsx";
import { dayMonth, ROLE_LABEL } from "../format.js";
import { useLoad } from "../hooks.js";
import { isEmptyTeam, peopleOfTeam } from "../teams.js";
import { ROLE_COLOR } from "../theme.js";

const ROLE_OPTIONS = Object.entries(ROLE_LABEL).map(([value, label]) => ({ value, label }));

const ROLE_HELP = [
  { role: "member", text: "Встречи и звонки своей команды, свои задачи. Не принимает предложения ИИ. Вступает по коду команды." },
  { role: "lead", text: "Всё, что участник, плюс проверка предложений ИИ, приоритеты, спринты и любые задачи своей команды. Видит код команды и убирает людей из неё." },
  { role: "admin", text: "Всё, что руководитель, в любой команде, плюс команды, участники и роли." },
];

const NO_TEAM = "none";

/** Name of a team: create (no `team`) or rename. */
function TeamModal({ team, onClose, onSaved }) {
  const [name, setName] = useState(team?.name ?? "");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (team) await api.renameTeam(team.id, name);
      else await api.createTeam(name);
      onSaved(team ? "Команда переименована" : `Команда «${name.trim()}» создана`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <Modal opened onClose={onClose} title={<Text fw={600}>{team ? `Переименовать: ${team.name}` : "Новая команда"}</Text>}>
      <form onSubmit={submit}>
        <Stack>
          {error ? <Banner kind="error">{error}</Banner> : null}
          <TextInput label="Название" value={name} onChange={(e) => setName(e.currentTarget.value)} required data-autofocus />
          <Text size="sm" c="dimmed">Команды не видят встреч, задач, спринтов и участников друг друга.</Text>
          <Group justify="flex-end" mt="sm">
            <Button variant="default" onClick={onClose}>Отмена</Button>
            <Button type="submit" loading={busy} disabled={!name.trim()}>{team ? "Сохранить" : "Создать"}</Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

/** mode: "create" | "edit" | "password" */
function UserModal({ mode, user, teams, defaultTeamId, onClose, onSaved }) {
  const [f, setF] = useState({
    name: user?.name ?? "",
    email: user?.email ?? "",
    role: user?.role ?? "member",
    password: "",
    team: String((mode === "create" ? defaultTeamId : user?.team_id) ?? NO_TEAM),
  });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.currentTarget.value });

  const title = { create: "Новый участник", edit: `Изменить: ${user?.name}`, password: `Новый пароль: ${user?.name}` }[mode];
  const teamOptions = [...teams.map((t) => ({ value: String(t.id), label: t.name })), { value: NO_TEAM, label: "Без команды" }];
  const team_id = f.team === NO_TEAM ? null : Number(f.team);
  const moving = mode === "edit" && team_id !== (user?.team_id ?? null);
  const valid =
    mode === "password"
      ? f.password.length >= 8
      : f.name.trim() && f.email.trim() && (mode === "edit" || f.password.length >= 8);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const profile = { name: f.name, email: f.email, role: f.role, team_id };
      if (mode === "create") await api.createUser({ ...profile, password: f.password });
      else if (mode === "edit") await api.updateUser(user.id, profile);
      else await api.updateUser(user.id, { password: f.password });
      onSaved(mode === "password" ? "Пароль изменён, сессии пользователя завершены" : "Сохранено");
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <Modal opened onClose={onClose} title={<Text fw={600}>{title}</Text>}>
      <form onSubmit={submit}>
        <Stack>
          {error ? <Banner kind="error">{error}</Banner> : null}
          {mode !== "password" ? (
            <>
              <TextInput label="Имя" value={f.name} onChange={set("name")} required data-autofocus />
              <TextInput label="Почта" type="email" value={f.email} onChange={set("email")} required />
              <Select label="Роль" data={ROLE_OPTIONS} value={f.role} onChange={(v) => v && setF({ ...f, role: v })} allowDeselect={false} />
              <Select
                label="Команда"
                data={teamOptions}
                value={teamOptions.some((o) => o.value === f.team) ? f.team : null}
                onChange={(v) => v && setF({ ...f, team: v })}
                allowDeselect={false}
                placeholder="Выберите команду"
                description={
                  !team_id && f.role !== "admin"
                    ? "Без команды человек видит только экран, где вступает в команду по коду или создаёт свою"
                    : undefined
                }
              />
              {moving && user?.team_id ? (
                <Banner kind="warn">
                  Незавершённые задачи и предложения ИИ, где {user.name} исполнитель, в прежней команде станут «не указан».
                </Banner>
              ) : null}
            </>
          ) : null}
          {mode !== "edit" ? (
            <PasswordInput
              label={mode === "create" ? "Временный пароль" : "Новый пароль"}
              description="Минимум 8 символов. Передайте его человеку лично."
              value={f.password}
              onChange={set("password")}
              autoComplete="new-password"
              required
            />
          ) : null}
          <Group justify="flex-end" mt="sm">
            <Button variant="default" onClick={onClose}>Отмена</Button>
            <Button type="submit" loading={busy} disabled={!valid}>{mode === "create" ? "Создать" : "Сохранить"}</Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function TeamsSection({ teams, current, onRename, onChanged, onError }) {
  const { setMe } = useMe();

  const renew = async (team) => {
    if (!window.confirm(`Выдать команде «${team.name}» новый код? Старый перестанет работать, участники останутся.`)) return;
    try {
      await api.renewCode(team.id);
      onChanged(`Новый код команды «${team.name}» выдан`);
    } catch (e) {
      onError(e.message);
    }
  };

  const view = async (team) => {
    try {
      setMe(await api.viewTeam(team.id));
    } catch (e) {
      onError(e.message);
    }
  };
  const remove = async (team) => {
    if (!window.confirm(`Удалить пустую команду «${team.name}»?`)) return;
    try {
      await api.deleteTeam(team.id);
      onChanged(`Команда «${team.name}» удалена`);
    } catch (e) {
      onError(e.message);
    }
  };

  return (
    <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }}>
      {teams.map((t) => (
        <Card key={t.id} padding="md">
          <Group justify="space-between" wrap="nowrap" gap="xs">
            <Text fw={600} truncate>{t.name}</Text>
            {t.id === current ? <Badge variant="light" color="teal">Открыта</Badge> : null}
          </Group>
          <Text size="sm" c="dimmed" mt={4}>
            Участников: {t.members} · встреч: {t.meetings} · задач: {t.tasks}
          </Text>
          {t.code ? (
            <Group gap={4} mt={6} wrap="nowrap">
              <Text size="sm" c="dimmed">Код:</Text>
              <TeamCode code={t.code} size="sm" />
              <Tooltip label="Выдать новый код" withArrow>
                <ActionIcon variant="subtle" color="gray" size="sm" aria-label={`Новый код команды ${t.name}`} onClick={() => renew(t)}>
                  <IconRefresh size={14} />
                </ActionIcon>
              </Tooltip>
            </Group>
          ) : null}
          <Group gap="xs" mt="sm">
            {t.id !== current ? (
              <Button size="compact-sm" variant="light" leftSection={<IconEye size={14} />} onClick={() => view(t)}>
                Открыть
              </Button>
            ) : null}
            <Button size="compact-sm" variant="default" leftSection={<IconPencil size={14} />} onClick={() => onRename(t)}>
              Переименовать
            </Button>
            {isEmptyTeam(t) && teams.length > 1 ? (
              <Button size="compact-sm" variant="subtle" color="red" leftSection={<IconTrash size={14} />} onClick={() => remove(t)}>
                Удалить
              </Button>
            ) : null}
          </Group>
        </Card>
      ))}
    </SimpleGrid>
  );
}

export default function TeamPage() {
  const { me, team, reloadUsers } = useMe();
  const { data: users, error, reload } = useLoad(api.usersAdmin, []);
  const { data: teams, error: teamsError, reload: reloadTeams } = useLoad(api.teams, []);
  const [shownTeam, setShownTeam] = useState(String(team.id));
  const [modal, setModal] = useState(null); // { mode, user } | { mode: "team", team }
  const [actionError, setActionError] = useState(null);
  const teamName = Object.fromEntries((teams ?? []).map((t) => [t.id, t.name]));
  const shown = users ? peopleOfTeam(users, shownTeam) : null;

  const refresh = (message) => {
    setModal(null);
    setActionError(null);
    if (message) notifications.show({ color: "teal", message });
    reload(true);
    reloadTeams(true);
    reloadUsers();
  };

  const toggleActive = async (u) => {
    try {
      await api.updateUser(u.id, { is_active: !u.is_active });
      setActionError(null);
      refresh(u.is_active ? `${u.name} отключён(а)` : `${u.name} снова активен(на)`);
    } catch (e) {
      setActionError(e.message);
    }
  };

  return (
    <Page
      title="Команды и участники"
      sub="Каждая команда видит только свои встречи, задачи, спринты и людей. Люди вступают по коду команды или создают свою"
      actions={
        <Group gap="sm">
          <Button variant="default" leftSection={<IconPlus size={16} />} onClick={() => setModal({ mode: "team" })}>
            Новая команда
          </Button>
          <Button leftSection={<IconUserPlus size={16} />} onClick={() => setModal({ mode: "create" })}>Добавить участника</Button>
        </Group>
      }
    >
      {error ? <Banner kind="error">{error.message}</Banner> : null}
      {teamsError ? <Banner kind="error">{teamsError.message}</Banner> : null}
      {actionError ? <Banner kind="error">{actionError}</Banner> : null}

      {teams ? (
        <TeamsSection
          teams={teams}
          current={team.id}
          onRename={(t) => setModal({ mode: "team", team: t })}
          onChanged={refresh}
          onError={setActionError}
        />
      ) : null}

      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        {ROLE_HELP.map(({ role, text }) => (
          <Card key={role} padding="md">
            <Badge variant="light" color={ROLE_COLOR[role]} tt="none" size="md" mb={6}>{ROLE_LABEL[role]}</Badge>
            <Text size="sm" c="dimmed">{text}</Text>
          </Card>
        ))}
      </SimpleGrid>

      <Group justify="space-between" mt="sm">
        <Text fw={600}>Участники</Text>
        <Select
          aria-label="Команда участников"
          w={240}
          data={[
            { value: "all", label: "Все команды" },
            ...(teams ?? []).map((t) => ({ value: String(t.id), label: t.name })),
            { value: NO_TEAM, label: "Без команды" },
          ]}
          value={shownTeam}
          onChange={(v) => v && setShownTeam(v)}
          allowDeselect={false}
        />
      </Group>

      <Card p={0}>
        <Table.ScrollContainer minWidth={820}>
          <Table verticalSpacing="sm" horizontalSpacing="lg">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Участник</Table.Th>
                <Table.Th w={160}>Роль</Table.Th>
                <Table.Th w={180}>Команда</Table.Th>
                <Table.Th w={150}>Статус</Table.Th>
                <Table.Th w={130}>Добавлен</Table.Th>
                <Table.Th w={60} />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {shown?.map((u) => (
                <Table.Tr key={u.id} opacity={u.is_active ? 1 : 0.55}>
                  <Table.Td>
                    <Group gap="sm" wrap="nowrap">
                      <UserAvatar user={u} size="md" />
                      <div>
                        <Text size="sm" fw={500}>{u.name}{u.id === me.id ? " (вы)" : ""}</Text>
                        <Text size="xs" c="dimmed">{u.email ?? "без входа"}</Text>
                      </div>
                    </Group>
                  </Table.Td>
                  <Table.Td><Badge variant="light" color={ROLE_COLOR[u.role]} tt="none" size="md">{ROLE_LABEL[u.role] ?? u.role}</Badge></Table.Td>
                  <Table.Td>
                    <Text size="sm" c={u.team_id ? undefined : "dimmed"}>{u.team_id ? teamName[u.team_id] ?? "—" : "Без команды"}</Text>
                  </Table.Td>
                  <Table.Td>
                    <Badge variant="dot" color={u.is_active ? "teal" : "gray"} tt="none" size="md">{u.is_active ? "Активен" : "Отключён"}</Badge>
                  </Table.Td>
                  <Table.Td><Text size="sm" c="dimmed">{u.created_at ? dayMonth(u.created_at) : "—"}</Text></Table.Td>
                  <Table.Td>
                    <Menu position="bottom-end" withinPortal>
                      <Menu.Target>
                        <ActionIcon variant="subtle" color="gray" aria-label="Действия"><IconDots size={18} /></ActionIcon>
                      </Menu.Target>
                      <Menu.Dropdown>
                        <Menu.Item leftSection={<IconPencil size={16} />} onClick={() => setModal({ mode: "edit", user: u })}>Изменить</Menu.Item>
                        <Menu.Item leftSection={<IconKey size={16} />} onClick={() => setModal({ mode: "password", user: u })}>Задать пароль</Menu.Item>
                        {u.id !== me.id ? (
                          <>
                            <Menu.Divider />
                            <Menu.Item
                              color={u.is_active ? "red" : "teal"}
                              leftSection={u.is_active ? <IconUserOff size={16} /> : <IconUserCheck size={16} />}
                              onClick={() => toggleActive(u)}
                            >
                              {u.is_active ? "Отключить доступ" : "Вернуть доступ"}
                            </Menu.Item>
                          </>
                        ) : null}
                      </Menu.Dropdown>
                    </Menu>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      </Card>

      {modal?.mode === "team" ? <TeamModal team={modal.team} onClose={() => setModal(null)} onSaved={refresh} /> : null}
      {modal && modal.mode !== "team" && teams ? (
        <UserModal
          {...modal}
          teams={teams}
          defaultTeamId={shownTeam !== "all" && shownTeam !== NO_TEAM ? Number(shownTeam) : team.id}
          onClose={() => setModal(null)}
          onSaved={refresh}
        />
      ) : null}
    </Page>
  );
}
