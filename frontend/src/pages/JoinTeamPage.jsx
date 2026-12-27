import { Button, Card, Center, Group, SimpleGrid, Stack, Text, TextInput, ThemeIcon, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconKey, IconLogout, IconUsersPlus } from "@tabler/icons-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { Banner } from "../components/ui.jsx";
import { useAuth } from "../context.jsx";
import { CODE_LENGTH, codeDigits, formatCode } from "../teams.js";

/** For a signed-in person without a team (just registered, or removed from one): join a team or create one.
 *  Nothing else of the app is reachable until then; the API also refuses all team data (scope.py). */
export default function JoinTeamPage() {
  const { user, setMe, logout } = useAuth();
  const nav = useNavigate();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(null); // "join" | "new"
  const [error, setError] = useState(null); // { kind, message }

  const run = async (kind, call, done) => {
    setBusy(kind);
    setError(null);
    try {
      const me = await call();
      setMe(me); // App.jsx now shows the team's pages
      done(me);
    } catch (err) {
      setError({ kind, message: err.message });
      setBusy(null);
    }
  };

  const join = (e) => {
    e.preventDefault();
    run("join", () => api.joinTeam(code), (me) =>
      notifications.show({ color: "teal", message: `Вы в команде «${me.team.name}»` })
    );
  };

  const create = (e) => {
    e.preventDefault();
    run("new", () => api.startTeam(name), (me) => {
      notifications.show({ color: "teal", message: `Команда «${me.team.name}» создана. Пригласите людей кодом команды.` });
      nav("/team", { replace: true }); // where the code is
    });
  };

  const errorOf = (kind) => (error?.kind === kind ? <Banner kind="error">{error.message}</Banner> : null);

  return (
    <Center mih="100vh" p="md">
      <Stack maw={860} w="100%" gap="xl">
        <Stack gap={4}>
          <Title order={2}>Здравствуйте, {user.name}!</Title>
          <Text c="dimmed">
            Осталось выбрать команду. Встречи, задачи и доска видны только её участникам.
          </Text>
        </Stack>

        <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="lg">
          <Card padding="lg" withBorder>
            <form onSubmit={join}>
              <Stack>
                <Group gap="sm" wrap="nowrap">
                  <ThemeIcon variant="light" size={36} radius="md"><IconKey size={20} /></ThemeIcon>
                  <Text fw={600} size="lg">Вступить по коду</Text>
                </Group>
                <Text size="sm" c="dimmed">
                  Код из {CODE_LENGTH} цифр есть у руководителя команды. Вы вступите как участник.
                </Text>
                {errorOf("join")}
                <TextInput
                  label="Код команды"
                  placeholder="0000 0000 0000"
                  inputMode="numeric"
                  autoComplete="off"
                  value={formatCode(code)}
                  onChange={(e) => setCode(codeDigits(e.currentTarget.value))}
                  styles={{ input: { fontFamily: "var(--mantine-font-family-monospace)", letterSpacing: "0.06em" } }}
                  autoFocus
                />
                <Button type="submit" loading={busy === "join"} disabled={code.length !== CODE_LENGTH || busy === "new"}>
                  Вступить
                </Button>
              </Stack>
            </form>
          </Card>

          <Card padding="lg" withBorder>
            <form onSubmit={create}>
              <Stack>
                <Group gap="sm" wrap="nowrap">
                  <ThemeIcon variant="light" color="violet" size={36} radius="md"><IconUsersPlus size={20} /></ThemeIcon>
                  <Text fw={600} size="lg">Создать команду</Text>
                </Group>
                <Text size="sm" c="dimmed">
                  Вы станете руководителем: проверяете предложения ИИ, задаёте приоритеты и спринты, приглашаете людей кодом.
                </Text>
                {errorOf("new")}
                <TextInput
                  label="Название команды"
                  placeholder="Например, проект по ITPM"
                  value={name}
                  onChange={(e) => setName(e.currentTarget.value)}
                  maxLength={80}
                />
                <Button type="submit" variant="light" color="violet" loading={busy === "new"} disabled={!name.trim() || busy === "join"}>
                  Создать
                </Button>
              </Stack>
            </form>
          </Card>
        </SimpleGrid>

        <Group justify="space-between">
          <Text size="sm" c="dimmed">Вы вошли как {user.email}</Text>
          <Button variant="subtle" color="gray" leftSection={<IconLogout size={16} />} onClick={logout}>Выйти</Button>
        </Group>
      </Stack>
    </Center>
  );
}
