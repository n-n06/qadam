import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import { AuthProvider, FullScreenLoader, TeamProvider, useAuth } from "./context.jsx";
import { Forbidden } from "./components/ui.jsx";
import AuditPage from "./pages/AuditPage.jsx";
import BacklogPage from "./pages/BacklogPage.jsx";
import BoardPage from "./pages/BoardPage.jsx";
import CallPage from "./pages/CallPage.jsx";
import JoinTeamPage from "./pages/JoinTeamPage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import MeetingPage from "./pages/MeetingPage.jsx";
import MeetingsPage from "./pages/MeetingsPage.jsx";
import MyTeamPage from "./pages/MyTeamPage.jsx";
import PrivacyPage from "./pages/PrivacyPage.jsx";
import RegisterPage from "./pages/RegisterPage.jsx";
import ReviewPage from "./pages/ReviewPage.jsx";
import SprintsPage from "./pages/SprintsPage.jsx";
import TeamPage from "./pages/TeamPage.jsx";

function RequireAuth({ children }) {
  const { user } = useAuth();
  const location = useLocation();
  if (user === undefined) return <FullScreenLoader />;
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />;
  if (!user.team) return <JoinTeamPage />; // just registered, or removed from their team
  return <TeamProvider>{children}</TeamProvider>;
}

/** «Команда»: an admin manages every team, anybody else sees their own (the lead also invites and removes people). */
function TeamRoute() {
  const { can } = useAuth();
  return can("users.manage") ? <TeamPage /> : <MyTeamPage />;
}

/** UI-side guard only; the API enforces the same permission. */
function RequirePermission({ permission, children }) {
  const { can } = useAuth();
  return can(permission) ? children : <Forbidden />;
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="login" element={<LoginPage />} />
      <Route path="register" element={<RegisterPage />} />
      <Route path="privacy" element={<PrivacyPage />} />
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<Navigate to="/meetings" replace />} />
        <Route path="call/:meetingId?" element={<CallPage />} />
        <Route path="meetings" element={<MeetingsPage />} />
        <Route path="meetings/:id" element={<MeetingPage />} />
        <Route path="review" element={<ReviewPage />} />
        <Route path="backlog" element={<BacklogPage />} />
        <Route path="sprints" element={<SprintsPage />} />
        <Route path="board" element={<BoardPage />} />
        <Route path="audit" element={<RequirePermission permission="audit.read"><AuditPage /></RequirePermission>} />
        <Route path="team" element={<TeamRoute />} />
        <Route path="*" element={<Navigate to="/meetings" replace />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AppRoutes />
    </AuthProvider>
  );
}
