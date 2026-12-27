// Teams. No React here, so `npm test` can check it without a browser.
// The API already returns only the current team's people plus the admins (backend/app/routers/users.py).

/** People who can be picked as an assignee: active members of the team. Admins of other teams only lend their names. */
export const teamMembers = (users, teamId) => users.filter((u) => u.is_active && u.team_id === teamId);

/** A team can be deleted only when nothing is in it; the API refuses otherwise. */
export const isEmptyTeam = (team) => !team.members && !team.meetings && !team.tasks;

/** People shown on the admin page for a filter value: "all" or a team id as a string. */
export const peopleOfTeam = (users, selected) =>
  selected === "all" ? users : users.filter((u) => String(u.team_id ?? "none") === selected);

/** After switching teams, a page about one meeting of the old team no longer exists. */
export const leavesItemPage = (pathname) => /^\/(meetings|call)\/[^/]+/.test(pathname);

// ------------------------------------------------------------------ registration and team codes
/** Accounts are for the university; another address is allowed, the registration form only warns about it. */
export const UNIVERSITY_DOMAIN = "kbtu.kz";

/** True once the address looks complete and is not @kbtu.kz (case ignored). Empty or half-typed: no warning yet. */
export const outsideUniversity = (email) => {
  const address = email.trim().toLowerCase();
  return /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(address) && !address.endsWith(`@${UNIVERSITY_DOMAIN}`);
};

/** A team's join code: 12 digits (backend/app/services/teams.py). */
export const CODE_LENGTH = 12;

/** The digits of what was typed or pasted ("1234 5678-9012" -> "123456789012"), at most 12. */
export const codeDigits = (text) => text.replace(/\D/g, "").slice(0, CODE_LENGTH);

/** Groups of four, easier to read aloud and to compare: "1234 5678 9012". */
export const formatCode = (code) => codeDigits(code).replace(/(\d{4})(?=\d)/g, "$1 ");
