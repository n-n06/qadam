import {
  ActionIcon,
  AppShell,
  Badge,
  Burger,
  Group,
  Menu,
  NavLink,
  ScrollArea,
  Select,
  Text,
  ThemeIcon,
  UnstyledButton,
  useComputedColorScheme,
  useMantineColorScheme,
} from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import {
  IconCalendarEvent,
  IconChecklist,
  IconChevronDown,
  IconFlag,
  IconHistory,
  IconKey,
  IconLayoutKanban,
  IconListDetails,
  IconLogout,
  IconMoon,
  IconPhoneCall,
  IconSun,
  IconUsers,
} from "@tabler/icons-react";
import { notifications } from "@mantine/notifications";
import { NavLink as RouterLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { useAuth, useMe } from "../context.jsx";
import { useLoad } from "../hooks.js";
import { ROLE_LABEL } from "../format.js";
import { leavesItemPage } from "../teams.js";
import ChangePasswordModal from "./ChangePasswordModal.jsx";
import { UserAvatar } from "./ui.jsx";

const NAV = [
  { to: "/call", label: "Звонок", icon: IconPhoneCall },
  { to: "/meetings", label: "Встречи", icon: IconCalendarEvent },
  { to: "/review", label: "Проверка", icon: IconChecklist },
  { to: "/backlog", label: "Задачи", icon: IconListDetails },
  { to: "/sprints", label: "Спринты", icon: IconFlag },
  { to: "/board", label: "Доска", icon: IconLayoutKanban },
  { to: "/audit", label: "Журнал решений", icon: IconHistory, permission: "audit.read" },
  { to: "/team", label: (can) => (can("users.manage") ? "Команды" : "Команда"), icon: IconUsers },
];

function ThemeToggle() {
  const { setColorScheme } = useMantineColorScheme();
  const scheme = useComputedColorScheme("light");
  return (
    <ActionIcon
      variant="default"
      size="lg"
      aria-label="Сменить тему"
      onClick={() => setColorScheme(scheme === "dark" ? "light" : "dark")}
    >
      {scheme === "dark" ? <IconSun size={18} /> : <IconMoon size={18} />}
    </ActionIcon>
  );
}

/** The team whose data is shown. An admin picks any team here; everybody else just sees the name of their own. */
function TeamSwitch() {
  const { team, can, setMe } = useMe();
  const { pathname } = useLocation();
  const nav = useNavigate();
  const admin = can("teams.manage");
  const { data: teams, reload } = useLoad(() => (admin ? api.teams() : Promise.resolve(null)), [admin, team.id]);

  if (!admin || !teams)
    return (
      <Badge variant="light" color="gray" size="lg" tt="none" maw={220} visibleFrom="xs">
        {team.name}
      </Badge>
    );
  return (
    <Select
      aria-label="Команда"
      size="sm"
      w={{ base: 150, xs: 220 }}
      data={teams.map((t) => ({ value: String(t.id), label: t.name }))}
      value={String(team.id)}
      allowDeselect={false}
      onDropdownOpen={() => reload(true)} // a team created on «Команды» shows up without a page reload
      onChange={async (v) => {
        if (!v || Number(v) === team.id) return;
        try {
          setMe(await api.viewTeam(Number(v)));
          if (leavesItemPage(pathname)) nav("/meetings", { replace: true });
        } catch (e) {
          notifications.show({ color: "red", message: e.message });
        }
      }}
    />
  );
}

function UserMenu({ onChangePassword }) {
  const { me } = useMe();
  const { logout } = useAuth();
  const nav = useNavigate();
  return (
    <Menu position="top-start" width={240} withinPortal>
      <Menu.Target>
        <UnstyledButton className="user-button" w="100%" p="xs">
          <Group gap="sm" wrap="nowrap">
            <UserAvatar user={me} size="md" />
            <div style={{ flex: 1, minWidth: 0 }}>
              <Text size="sm" fw={600} truncate>{me.name}</Text>
              <Text size="xs" c="dimmed" truncate>{ROLE_LABEL[me.role]} · {me.team.name}</Text>
            </div>
            <IconChevronDown size={16} />
          </Group>
        </UnstyledButton>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Label>{me.email}</Menu.Label>
        <Menu.Item leftSection={<IconKey size={16} />} onClick={onChangePassword}>Сменить пароль</Menu.Item>
        <Menu.Divider />
        <Menu.Item
          color="red"
          leftSection={<IconLogout size={16} />}
          onClick={async () => {
            await logout();
            nav("/login", { replace: true });
          }}
        >
          Выйти
        </Menu.Item>
      </Menu.Dropdown>
    </Menu>
  );
}

export default function Layout() {
  const { can, team } = useMe();
  const { pathname } = useLocation();
  const [opened, { toggle, close }] = useDisclosure();
  const [pwOpen, pw] = useDisclosure(false);
  // pending-review count in the sidebar; refetched on every navigation and team switch
  const { data: pending } = useLoad(() => api.drafts("pending"), [pathname, team.id]);

  return (
    <AppShell
      header={{ height: 60 }}
      navbar={{ width: 260, breakpoint: "sm", collapsed: { mobile: !opened } }}
      padding={{ base: "md", sm: "xl" }}
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group gap="sm">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label="Меню" />
            <ThemeIcon size={32} radius="md" variant="gradient" gradient={{ from: "indigo", to: "violet", deg: 135 }}>
              <Text fw={800} size="md" c="white">Q</Text>
            </ThemeIcon>
            <Text fw={700} size="lg">Qadam</Text>
          </Group>
          <Group gap="sm" wrap="nowrap">
            <TeamSwitch />
            <ThemeToggle />
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="sm">
        <AppShell.Section grow component={ScrollArea}>
          {NAV.filter((item) => !item.permission || can(item.permission)).map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              component={RouterLink}
              to={to}
              label={typeof label === "function" ? label(can) : label}
              active={pathname === to || pathname.startsWith(`${to}/`)}
              leftSection={<Icon size={18} stroke={1.7} />}
              rightSection={
                to === "/review" && pending?.length ? (
                  <Badge size="sm" variant="filled" circle>{pending.length}</Badge>
                ) : null
              }
              onClick={close}
              className="nav-link"
            />
          ))}
        </AppShell.Section>
        <AppShell.Section className="navbar-footer">
          <UserMenu onChangePassword={pw.open} />
        </AppShell.Section>
      </AppShell.Navbar>

      <AppShell.Main>
        {/* A new key per team: every page loads again, nothing of the previous team stays on screen. */}
        <Outlet key={team.id} />
      </AppShell.Main>
      <ChangePasswordModal opened={pwOpen} onClose={pw.close} />
    </AppShell>
  );
}
