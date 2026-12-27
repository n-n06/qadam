import { Anchor, Badge, Button, Group, Paper, PasswordInput, Stack, Text, TextInput, Title, UnstyledButton } from "@mantine/core";
import { IconAt, IconLock } from "@tabler/icons-react";
import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { AuthLayout } from "../components/AuthLayout.jsx";
import { Banner } from "../components/ui.jsx";
import { useAuth } from "../context.jsx";
import { ROLE_LABEL } from "../format.js";
import { useLoad } from "../hooks.js";
import { ROLE_COLOR } from "../theme.js";

// Seeded by the backend when SEED_DEMO=true (password = DEMO_PASSWORD). Shown in dev builds only.
const DEMO = [
  { email: "aliya@qadam.kz", name: "Алия", role: "admin" },
  { email: "erlan@qadam.kz", name: "Ерлан", role: "lead" },
  { email: "aigerim@qadam.kz", name: "Айгерим", role: "member" },
];

export default function LoginPage() {
  const { user, login } = useAuth();
  const nav = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const { data: health } = useLoad(api.health, []);

  const from = location.state?.from?.pathname || "/meetings";
  if (user) return <Navigate to={from} replace />;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      nav(from, { replace: true });
    } catch (err) {
      setError(err.status === 422 ? "Введите корректную почту" : err.message);
      setBusy(false);
    }
  };

  return (
    <AuthLayout>
      <Stack gap={4} mb="xl">
        <Title order={2}>Вход</Title>
        <Text c="dimmed" size="sm">Войдите по почте и паролю.</Text>
      </Stack>

      <form onSubmit={submit}>
        <Stack>
          {error ? <Banner kind="error">{error}</Banner> : null}
          <TextInput
            label="Почта"
            placeholder="you@kbtu.kz"
            type="email"
            autoComplete="username"
            leftSection={<IconAt size={16} />}
            value={email}
            onChange={(e) => setEmail(e.currentTarget.value)}
            required
            autoFocus
          />
          <PasswordInput
            label="Пароль"
            autoComplete="current-password"
            leftSection={<IconLock size={16} />}
            value={password}
            onChange={(e) => setPassword(e.currentTarget.value)}
            required
          />
          <Button type="submit" size="md" loading={busy} fullWidth mt="xs">Войти</Button>
        </Stack>
      </form>

      {health?.registration_open ? (
        <Text size="sm" mt="lg">
          Нет аккаунта?{" "}
          <Anchor component={Link} to="/register" fw={500}>Зарегистрируйтесь</Anchor>
          {" "}и вступите в команду по коду или создайте свою.
        </Text>
      ) : null}

      <Text size="sm" c="dimmed" mt="md">
        Не получается войти? {health?.support ? `Напишите: ${health.support}` : "Обратитесь к руководителю вашей команды."}
      </Text>

      {import.meta.env.DEV ? (
        <Paper withBorder p="md" mt="xl" radius="md">
          <Text size="xs" fw={600} c="dimmed" tt="uppercase" mb="xs">Демо-аккаунты · пароль qadam-demo</Text>
          <Stack gap={6}>
            {DEMO.map((d) => (
              <UnstyledButton
                key={d.email}
                className="demo-account"
                onClick={() => {
                  setEmail(d.email);
                  setPassword("qadam-demo");
                }}
              >
                <Group justify="space-between" wrap="nowrap">
                  <div>
                    <Text size="sm" fw={500}>{d.name}</Text>
                    <Anchor component="span" size="xs">{d.email}</Anchor>
                  </div>
                  <Badge variant="light" color={ROLE_COLOR[d.role]} tt="none">{ROLE_LABEL[d.role]}</Badge>
                </Group>
              </UnstyledButton>
            ))}
          </Stack>
        </Paper>
      ) : null}
    </AuthLayout>
  );
}
