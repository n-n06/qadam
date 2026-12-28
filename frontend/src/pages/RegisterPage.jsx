import { Anchor, Button, Checkbox, PasswordInput, Stack, Text, TextInput, Title } from "@mantine/core";
import { IconAt, IconLock, IconUser } from "@tabler/icons-react";
import { useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { api } from "../api.js";
import { AuthLayout } from "../components/AuthLayout.jsx";
import { Banner } from "../components/ui.jsx";
import { useAuth } from "../context.jsx";
import { useLoad } from "../hooks.js";
import { outsideUniversity, UNIVERSITY_DOMAIN } from "../teams.js";

/** Create an account. Next, App.jsx shows JoinTeamPage: join a team with its code or create one. */
export default function RegisterPage() {
  const { user, register } = useAuth();
  const { data: health } = useLoad(api.health, []);
  const [f, setF] = useState({ name: "", email: "", password: "", repeat: "", consent: false });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.currentTarget.value });

  if (user) return <Navigate to="/meetings" replace />;

  const closed = health?.registration_open === false;
  const mismatch = f.repeat !== "" && f.password !== f.repeat;
  const valid = f.name.trim() && f.email.trim() && f.password.length >= 8 && f.password === f.repeat && f.consent;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register({ name: f.name, email: f.email, password: f.password, consent: f.consent });
    } catch (err) {
      setError(err.status === 422 && !err.message.includes("согласие") ? "Проверьте почту и пароль (не короче 8 символов)" : err.message);
      setBusy(false);
    }
  };

  return (
    <AuthLayout>
      <Stack gap={4} mb="xl">
        <Title order={2}>Регистрация</Title>
        <Text c="dimmed" size="sm">
          Укажите университетскую почту. После регистрации вы вступите в команду по коду или создадите свою.
        </Text>
      </Stack>

      {closed ? (
        <Banner kind="warn" title="Регистрация закрыта">
          Аккаунты сейчас создаёт администратор. {health?.support ? `Напишите: ${health.support}` : null}
        </Banner>
      ) : (
        <form onSubmit={submit}>
          <Stack>
            {error ? <Banner kind="error">{error}</Banner> : null}
            <TextInput
              label="Имя и фамилия"
              description="Так вас увидят в команде и в задачах"
              leftSection={<IconUser size={16} />}
              value={f.name}
              onChange={set("name")}
              autoComplete="name"
              maxLength={80}
              required
              autoFocus
            />
            <Stack gap={6}>
              <TextInput
                label="Почта"
                placeholder={`you@${UNIVERSITY_DOMAIN}`}
                type="email"
                autoComplete="email"
                leftSection={<IconAt size={16} />}
                value={f.email}
                onChange={set("email")}
                required
              />
              {outsideUniversity(f.email) ? (
                <Banner kind="warn">
                  Это не почта KBTU (@{UNIVERSITY_DOMAIN}). Зарегистрироваться можно, но лучше указать университетскую:
                  по ней вас узнают в команде.
                </Banner>
              ) : null}
            </Stack>
            <PasswordInput
              label="Пароль"
              description="Не короче 8 символов"
              leftSection={<IconLock size={16} />}
              value={f.password}
              onChange={set("password")}
              autoComplete="new-password"
              required
            />
            <PasswordInput
              label="Пароль ещё раз"
              leftSection={<IconLock size={16} />}
              value={f.repeat}
              onChange={set("repeat")}
              autoComplete="new-password"
              error={mismatch ? "Пароли не совпадают" : undefined}
              required
            />
            <Checkbox
              checked={f.consent}
              onChange={(e) => setF({ ...f, consent: e.currentTarget.checked })}
              label={
                <>
                  Даю согласие на обработку моих персональных данных: имени, почты, а также записей, текстов и задач
                  встреч моей команды. Их видят только участники команды и администраторы Qadam. Подробнее —
                  в{" "}
                  <Anchor component={Link} to="/privacy" target="_blank" rel="noopener" inherit>
                    политике конфиденциальности
                  </Anchor>
                  .
                </>
              }
            />
            <Button type="submit" size="md" loading={busy} disabled={!valid} fullWidth mt="xs">
              Зарегистрироваться
            </Button>
          </Stack>
        </form>
      )}

      <Text size="sm" mt="lg">
        Уже есть аккаунт? <Anchor component={Link} to="/login" fw={500}>Войдите</Anchor>
      </Text>
    </AuthLayout>
  );
}
