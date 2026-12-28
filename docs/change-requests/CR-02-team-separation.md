# CR-02: Self-registration and separate team workspaces

Change request of the Qadam team, recorded on the form of the team's change procedure (ITPM Assignment 11, clause 7,
and Assignment 12, Task 3). CR-01 was the Jira export example of Assignment 11; it was hypothetical and never built.
CR-02 is a real change and is in the product.

| Field | Value |
| --- | --- |
| Change ID | CR-02 |
| Raised | Fri 11 Dec 2026, at the Sprint 6 Review, during the user feedback session (task FB) |
| Requester | The team member who ran the feedback session, on behalf of three students from other teams of the course |
| Status | Approved on Mon 14 Dec 2026 at Sprint 7 Planning; built and merged on 27–28 Dec 2026 |

## Request and reason

Three students from other course teams used Qadam on the old shared server and planned a small Sprint in it. They
reported two problems:

1. Only an administrator could create accounts. Each tester had to wait until the administrator added them by hand,
   and every new person needed the same step. The testers said this was slow and burdensome.
2. All accounts worked in one shared workspace. A tester saw the meetings, tasks and Sprints of the Qadam team, and
   the Qadam team saw the testers' data. Qadam could not serve more than one team at a time.

Requested change: people create their own accounts, and every team has its own workspace that other teams cannot see.

## Type and effect on scope

Scope and requirement change. Two new user stories:

- **US15 Self-registration.** A person creates an account without an administrator. The account is created only when
  the person gives consent to the processing of personal data, and the time of consent is stored. An e-mail outside
  @kbtu.kz gets a warning but is accepted.
- **US16 Separate teams.** Right after registration a person joins a team with its 12-digit code and becomes a
  member, or creates a team and becomes its lead. The lead sees the code, can issue a new one and removes people.
  Meetings, transcripts, tasks, Sprints, the review log and people of another team answer "not found". The AI
  looks for an assignee only inside the team.

Two tasks were added to the Final Sprint (Sprint 7):

| Task | Qadam key | Owner | Content |
| --- | --- | --- | --- |
| ST26 | QAD-61 | Scrum Master | API: teams, registration with consent, joining by code, every query limited to the team |
| ST27 | QAD-62 | Product Owner | Screens: registration, join or create a team, the team page of a lead, privacy policy page |

The privacy policy page (`/privacy`) was added as part of ST27: self-registration means people give consent on the
site, so the site has to say what is processed, why, where and for how long (Law of the Republic of Kazakhstan
No. 94-V "On Personal Data and Their Protection").

## Effect on cost and schedule

- Cost: no external cost. The work was done inside the Final Sprint by the team; hours were not recorded separately.
- Schedule: no change. The Sprint 7 end date (29 Dec 2026) and the final defence stayed the same. The Sprint Goal
  (the final project documents) stayed the same.

## Risks and how they are handled

| Risk | Response |
| --- | --- |
| The five people already on the live server lose their data or their access | On the first start of the new version all existing data and people move into the default team "Qadam"; nobody has to register again. Checked by `tests/test_teams.py` |
| Data of one team is shown to another | Every list and every item is filtered by team; an item of another team answers 404, so its existence is not revealed. Checked by `tests/test_teams.py` |
| Personal data is processed without consent | Registration fails without the consent box; `users.consented_at` is stored; the policy is linked next to the consent box. Checked by `tests/test_registration.py` |
| Anybody on the internet can register or guess a team code | Codes are 12 random digits; after 10 wrong codes in 15 minutes joining pauses; registrations from one IP address are limited per hour; `REGISTRATION_OPEN=false` closes registration |

## Approval and decision

- Approved by: the Product Owner and the Scrum Master. There is no external client, so these two team roles
  approve, as in step 3 of the procedure.
- Decision: approved on Mon 14 Dec 2026 at Sprint 7 Planning.
- Alternatives considered: reject the change (the administrator keeps creating every account, and test teams keep
  seeing each other's data); postpone it to Sprint 8 (other teams could not use Qadam before the final defence).

## Implementation and evidence

| What | Where |
| --- | --- |
| Teams, registration, team scoping | Pull request #8, merged 27 Dec 2026: https://github.com/n-n06/qadam/pull/8 |
| Privacy policy page linked from registration | Pull request #10, merged 28 Dec 2026: https://github.com/n-n06/qadam/pull/10 |
| Tests | `backend/tests/test_teams.py`, `backend/tests/test_registration.py`, run by CI on every push |
| Feature description | `docs/FEATURES.md`, section on teams and registration; `docs/DATA_PROTECTION.md` |
