import assert from "node:assert/strict";
import { test } from "node:test";
import {
  CODE_LENGTH,
  codeDigits,
  formatCode,
  isEmptyTeam,
  leavesItemPage,
  outsideUniversity,
  peopleOfTeam,
  teamMembers,
} from "../src/teams.js";

const USERS = [
  { id: 1, name: "Алия", role: "admin", team_id: 1, is_active: true },
  { id: 2, name: "Ерлан", role: "lead", team_id: 1, is_active: true },
  { id: 3, name: "Айгерим", role: "member", team_id: 1, is_active: false },
  { id: 4, name: "Дана", role: "lead", team_id: 2, is_active: true },
  { id: 5, name: "Админ", role: "admin", team_id: null, is_active: true },
];
const ids = (items) => items.map((x) => x.id);

test("only active members of the team can be picked as an assignee", () => {
  assert.deepEqual(ids(teamMembers(USERS, 1)), [1, 2]);
  assert.deepEqual(ids(teamMembers(USERS, 2)), [4]); // an admin of another team only lends a name
});

test("a team with people, meetings or tasks is not empty", () => {
  assert.equal(isEmptyTeam({ members: 0, meetings: 0, tasks: 0 }), true);
  assert.equal(isEmptyTeam({ members: 1, meetings: 0, tasks: 0 }), false);
  assert.equal(isEmptyTeam({ members: 0, meetings: 0, tasks: 4 }), false);
});

test("the admin page filters people by team, admins without a team included", () => {
  assert.deepEqual(ids(peopleOfTeam(USERS, "all")), [1, 2, 3, 4, 5]);
  assert.deepEqual(ids(peopleOfTeam(USERS, "2")), [4]);
  assert.deepEqual(ids(peopleOfTeam(USERS, "none")), [5]);
});

test("switching teams leaves a page about one meeting, not a list", () => {
  assert.equal(leavesItemPage("/meetings/12"), true);
  assert.equal(leavesItemPage("/call/7"), true);
  assert.equal(leavesItemPage("/meetings"), false);
  assert.equal(leavesItemPage("/board"), false);
});

test("registration warns about an address outside the university, never about a half-typed one", () => {
  assert.equal(outsideUniversity("student@gmail.com"), true);
  assert.equal(outsideUniversity("a.nurlan@mail.kz"), true);
  assert.equal(outsideUniversity("a_nurlan@kbtu.kz"), false);
  assert.equal(outsideUniversity("  A_Nurlan@KBTU.KZ "), false); // case and spaces do not matter
  assert.equal(outsideUniversity("x@notkbtu.kz"), true); // only the exact domain counts
  for (const halfTyped of ["", "a_nurlan", "a_nurlan@", "a_nurlan@kbtu", "a_nurlan@kbtu."]) {
    assert.equal(outsideUniversity(halfTyped), false, halfTyped);
  }
});

test("a team code is typed, pasted and shown as 12 digits in groups of four", () => {
  assert.equal(codeDigits("1234 5678-9012"), "123456789012");
  assert.equal(codeDigits("12345678901299"), "123456789012"); // a longer paste is cut, not rejected
  assert.equal(codeDigits("код: 0042"), "0042"); // leading zeros stay
  assert.equal(formatCode("004212345678"), "0042 1234 5678");
  assert.equal(formatCode("12345"), "1234 5");
  assert.equal(CODE_LENGTH, 12);
});
