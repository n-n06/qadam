import { Alert, Center, Loader } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, refreshSession, setAccessToken, setSessionLostHandler } from "./api.js";
import { teamMembers } from "./teams.js";

const AuthCtx = createContext(null);
const TeamCtx = createContext(null);

/** { user, login, register, logout, can, setSession, setMe } - `user` is null when logged out, undefined while booting.
 *  A user without a team (`user.team === null`) sees only the screen to join or create one (App.jsx). */
export const useAuth = () => useContext(AuthCtx);

/** { me, team, users, activeUsers, byId, can, reloadUsers, setMe } - only inside the logged-in part of the app.
 *  `team` is the team whose data the app shows; `activeUsers` are the people who can be picked in it. */
export const useMe = () => useContext(TeamCtx);

export const FullScreenLoader = () => (
  <Center h="100vh">
    <Loader />
  </Center>
);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined);

  const setSession = useCallback((session) => {
    setAccessToken(session.access_token);
    setUser(session.user);
  }, []);

  useEffect(() => {
    setSessionLostHandler(() => {
      setUser(null);
      notifications.show({ color: "orange", title: "Сессия завершена", message: "Войдите снова, чтобы продолжить." });
    });
    // Restore the session from the httpOnly refresh cookie, if there is one.
    refreshSession()
      .then((session) => setUser(session.user))
      .catch(() => setUser(null));
  }, []);

  const value = useMemo(
    () => ({
      user,
      setSession,
      setMe: setUser, // a fresh profile, e.g. after the admin switched teams
      can: (permission) => Boolean(user?.permissions?.includes(permission)),
      login: async (email, password) => setSession(await api.login(email, password)),
      register: async (body) => setSession(await api.register(body)), // signed in at once, without a team yet
      logout: async () => {
        try {
          await api.logout();
        } finally {
          setAccessToken(null);
          setUser(null);
        }
      },
    }),
    [user, setSession]
  );

  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

/** Loads the directory of the current team (names for avatars / assignee pickers); again when the team changes.
 *  Rendered only for a user with a team: App.jsx shows JoinTeamPage to the others. */
export function TeamProvider({ children }) {
  const { user, can, setMe } = useAuth();
  const [users, setUsers] = useState(null);
  const [error, setError] = useState(null);
  const teamId = user?.team?.id ?? null;

  const reloadUsers = useCallback(() => api.users().then(setUsers).catch(setError), []);
  useEffect(() => {
    if (teamId) reloadUsers();
  }, [reloadUsers, teamId]);

  const value = useMemo(() => {
    if (!users) return null;
    return {
      me: user,
      team: user.team,
      users,
      activeUsers: teamMembers(users, teamId),
      byId: Object.fromEntries(users.map((u) => [u.id, u])),
      can,
      reloadUsers,
      setMe,
    };
  }, [users, user, teamId, can, reloadUsers, setMe]);

  if (error)
    return (
      <Center h="100vh" p="md">
        <Alert color="red" title="Не удалось подключиться к серверу">{error.message}</Alert>
      </Center>
    );
  if (!value) return <FullScreenLoader />;
  return <TeamCtx.Provider value={value}>{children}</TeamCtx.Provider>;
}
