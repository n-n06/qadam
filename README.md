# Qadam — MVP
<img width="1823" height="913" alt="изображение" src="https://github.com/user-attachments/assets/9cccea1f-888b-40ad-b751-da2f85ded86b" />
<img width="1811" height="933" alt="изображение" src="https://github.com/user-attachments/assets/34a1d712-54c0-408b-9ba2-79ae4dc315b3" />


Meeting-to-task platform: **audio call → recording → Whisper transcript → AI draft tasks → human review → backlog / board.**

| Layer | Tech |
| --- | --- |
| Frontend | React 18 + Vite + React Router, **Mantine 7** UI kit (official Figma community kit uses the same tokens) + Tabler icons, light/dark theme |
| Auth / RBAC | JWT access token (in memory) + rotating refresh token (httpOnly cookie), bcrypt, roles admin / lead / member |
| Backend | Python 3.11+, FastAPI, SQLModel on PostgreSQL 17 (Docker and production); SQLite for running the backend without Docker |
| Audio calls | **LiveKit** (SDK chosen in T6): `livekit-client` in the browser, `livekit-api` + Egress on the server |
| Transcription | **faster-whisper** (CTranslate2 build of OpenAI Whisper), runs on your own hardware |
| NLP (draft tasks) | Rule-based drafter by default; experimental self-hosted LLM drafter (Qwen + llama.cpp) behind `DRAFTER=llm`, see below |

## Documentation

| Document | What is inside |
| --- | --- |
| [docs/FEATURES.md](docs/FEATURES.md) | Feature walkthrough with screenshots (in Russian) |
| [deploy/README.md](deploy/README.md) | Production deployment |
| [backend/eval/README.md](backend/eval/README.md) | How draft-task quality is measured |

## What is implemented (MVP = F1, F3, F4, F5-interface, F6; Sprint 6 adds F2 and the F10 audit log)

| Feature (A2) | Where |
| --- | --- |
| **F4** In-app audio call + transcription | `CallPage.jsx`, `routers/calls.py`, `services/livekit_service.py`, `services/transcription.py`. Failure shows a visible error and offers manual audio / text upload (F4 AC2). |
| **F5** Draft tasks from transcript | `services/drafting.py` (interface), `services/pipeline.py`. Never invents assignee / due date → "не указан" (F5 AC2). |
| **F6** Human review gate | `ReviewPage.jsx`, `routers/drafts.py`. Edit / approve / reject. Unreviewed drafts exist *only* in the review queue, never in backlog or board (F6 AC2). |
| **F1** Prioritized backlog + Kanban board | `BacklogPage.jsx`, `BoardPage.jsx` (drag & drop), `routers/tasks.py`, manual task creation as the pilot fallback. Priority high / medium / low: the backlog is ordered by it (then newest first) and can be filtered; only a lead or admin sets it (`tasks.prioritize`), on the task or on the review card before approval. The AI never sets it. `tests/test_priority.py`. |
| **F2** Sprints (US13) | `SprintsPage.jsx`, `components/sprints.jsx`, `routers/sprints.py`; board and backlog filtered by sprint. See [Sprints](#sprints-f2). |
| **F3** Task detail + activity history | `components/TaskModal.jsx`, `TaskEvent` model. |
| **F7** Login + roles (RBAC) | `security.py`, `permissions.py`, `routers/auth.py`, `routers/users.py`, `LoginPage.jsx`, `TeamPage.jsx`. See below. |
| **Teams** | `scope.py`, `routers/teams.py`, `TeamPage.jsx`, the team switch in `Layout.jsx`. Each team sees only its own meetings, drafts, tasks, sprints, review log and people. See [Teams](#teams). |
| **F10** Review log (US14, audit log only) | `AuditPage.jsx`, `services/audit.py`, `routers/audit.py`. See [Review log](#review-log-f10). |

Screens map 1:1 to the mock: **Звонок** (5), **Встречи** (1), **Проверка** (2), **Задачи** (3), **Доска** (4), plus **Вход**, **Спринты**, **Журнал решений** (lead and admin) and **Команды** (admin only).

## Auth & roles (F7)

Demo users (with `SEED_DEMO=true`), password `qadam-demo` (`DEMO_PASSWORD`):

| User | E-mail | Role |
| --- | --- | --- |
| Алия | aliya@qadam.kz | admin |
| Ерлан | erlan@qadam.kz | lead |
| Айгерим | aigerim@qadam.kz | member |

For a real deployment set `SEED_DEMO=false`, `JWT_SECRET`, `ADMIN_EMAIL` / `ADMIN_PASSWORD` (the first admin is created on startup), and `COOKIE_SECURE=true` behind HTTPS. People register themselves (**Регистрация** on the login page) and join a team with its code or create one (see [Teams](#teams)); an admin can also add people and teams on **Команды**. `REGISTRATION_OPEN=false` turns self-registration off.

| Permission | member | lead | admin |
| --- | :-: | :-: | :-: |
| See meetings, drafts, tasks, sprints, people — of their own team | ✓ | ✓ | ✓ |
| Create meetings, join calls, create tasks | ✓ | ✓ | ✓ |
| Upload audio/transcript, reprocess, end call | own meetings | any | any |
| Edit / move tasks, add them to a sprint | assigned to or created by them | any | any |
| Create / edit / delete sprints | — | ✓ | ✓ |
| Approve / edit / reject AI drafts (F6) | — | ✓ | ✓ |
| Read the review log (F10) | — | ✓ | ✓ |
| Set a task's priority (the order of the backlog) | — | ✓ | ✓ |
| See their team's join code, issue a new one, remove people from the team | — | ✓ | ✓ |
| Manage users, roles, passwords; create, rename, delete teams; look at any team | — | — | ✓ |

The table lives in one place: `backend/app/permissions.py`. Endpoints use `Depends(require("<permission>"))`; ownership checks sit next to the endpoint. The frontend hides controls using the permission list from `/api/auth/me`, but the API is what enforces it.

How sessions work:
- `POST /api/auth/login` → access JWT (15 min) in the body, refresh token in an `httpOnly`, `SameSite=Strict` cookie scoped to `/api/auth`. The browser keeps the access token in memory only.
- On 401 the frontend calls `POST /api/auth/refresh` once (the refresh token is rotated). Re-use of an old refresh token revokes all sessions of that user.
- The role and `is_active` are read from the DB on every request: a demotion or deactivation applies immediately.
- The actor (who approved a draft, who moved a task, who joins a call) comes from the token; the API no longer accepts a `user_id` from the client.
- 5 failed logins per IP+e-mail in 15 min → 429. Passwords: bcrypt (SHA-256 pre-hash, so >72-byte passwords are fully used).
- An existing SQLite DB from before auth is migrated on startup (new columns are added; demo users get their e-mail/password).

## Teams

One Qadam server can hold several teams (for example two departments, or two client companies) that never see each
other's data.

- **Who is where.** A person belongs to at most one team (`users.team_id`). An admin manages all teams and looks at
  one at a time: the switch in the header sets `viewing_team_id`. An admin may also belong to a team.
- **Getting in without an admin.** Other university teams start on their own:
  1. `POST /api/auth/register` (name, e-mail, password, consent): the account is a member of no team and is signed in
     at once. Any e-mail is accepted; the form warns when it does not end in `@kbtu.kz`. Consent is required and its
     time is stored (`users.consented_at`). Limited to 30 accounts per IP and hour.
  2. Until they are in a team they see only **JoinTeamPage**, and the API refuses all team data (403):
     - `POST /api/teams/join` with the team's **code**, 12 random digits (`secrets`, unique, spaces and dashes
       ignored): they join as a member. 10 wrong codes in 15 minutes → 429.
     - `POST /api/teams/new` with a name: a new team, and they are its **lead**.
  3. The lead sees the code on **Команда** (a click on the number copies it), issues a new one
     (`POST /api/teams/{id}/code`, the old one stops working, nobody is removed) and removes people
     (`DELETE /api/teams/{id}/members/{user_id}`: their unfinished work becomes «не указан», the account stays and
     can join again). Members do not see the code. Nobody registers as lead or admin; a lead role brought along is
     dropped on joining.
- **What belongs to a team.** Meetings, tasks and sprints carry `team_id`. Drafts, transcript segments and the review
  log follow their meeting, task history follows its task.
- **How it is enforced.** `backend/app/scope.py` resolves the team of each request (`Depends(current_team_id)`).
  Every list is filtered by it, and anything of another team answers 404, so a team cannot even tell it exists.
  - Assignees and sprints must come from the same team (422 otherwise).
  - The AI matches names only against the meeting's own team.
  - Sprints may overlap across teams, never within one.
  - A call token is only issued for a meeting of the user's team.
- **People list.** `GET /api/users` returns the team's people plus the admins, whose names appear in any team's
  history. `GET /api/users/admin` (admin) lists everybody with their team.
- **Moving a person** to another team hands back their unfinished tasks and pending drafts in the old team
  («не указан», written to the task history).
- **Deleting** works only for an empty team, and never for the last one.
- **Existing databases** are migrated on startup: a team named by `DEFAULT_TEAM_NAME` (default «Qadam») is created
  with a code, and all earlier data, leads and members go into it, with their roles and passwords. People are moved
  only on that first start: later, somebody without a team has registered and not joined yet. A team without a code
  gets one on startup.
- **Client address.** Login and registration limits count per visitor: uvicorn takes the address from Caddy's
  `X-Forwarded-For` (`FORWARDED_ALLOW_IPS=*` in `backend/Dockerfile`; the backend is reachable only through Caddy).
- Tests: `tests/test_teams.py`, `tests/test_registration.py`.

## Sprints (F2)

- A sprint has a name, a goal and dates (both ends inclusive). Its state — запланирован / идёт / завершён — follows
  from the dates, nobody has to start or close it. Dates of two sprints cannot overlap (409).
- A task joins a sprint through `PATCH /api/tasks/{id}` with `sprint_id` (`null` takes it out), so the task ownership
  rules apply and the move is written to the task's history. Deleting a sprint keeps its tasks, without a sprint.
- **Proposal by due date:** an unplanned task whose due date falls into the current or an upcoming sprint comes back
  with `suggested_sprint_id`, shown as a «В «Спринт N»» button in the backlog, the task card and on **Спринты**.
  It is a proposal only: a person clicks to accept. «Не указан» and vague wording («на следующей неделе») have no
  calendar date and stay unplanned (`services/sprints.py`).
- **Доска** opens on the running sprint (goal, dates, progress in the header); the selection is in the URL
  (`/board?sprint=3`, `all`, `none`).

## Review log (F10)

Every edit, approval and rejection of an AI draft adds a row: who, when, old and new values, and the task an approval
created. The row is saved in the same transaction as the decision; saving a draft without changes adds nothing.
Entries keep a copy of the draft title, because «Пересоздать черновики» deletes pending drafts. `GET /api/audit` is
read-only and needs `audit.read` (lead, admin). The log starts with this version: earlier decisions are not backfilled.
Auto-approve, the other half of F10, stays postponed: human review is required.

## Launch readiness (ST15)

- **Backup and restore:** `python -m app.backup create-db | create-recordings | verify | restore`; on the server
  `deploy/stand/backup.sh` runs it daily and before every deploy. Steps and the restore drill: `deploy/README.md`.
- **Retention:** recordings are deleted `AUDIO_RETENTION_DAYS` (30) after the transcript was made, at startup and once a
  day (`services/retention.py`). Transcripts, drafts and tasks stay. `0` keeps everything.
- **Support contact:** `SUPPORT_CONTACT` is shown on the login page; it is public, like everything in `/api/health`.
- **Site check:** a daily GitHub workflow checks that the site answers and its certificates are valid for 14 more days.
- **Data protection:** checklist, privacy notice and consent form in `docs/DATA_PROTECTION.md`.

Deliberately *not* implemented (per A2/A4/A12): auto-approve (F10), workload-based assignee suggestion (I7b), transcript-snippet traceability beyond the quote on the review card (F9), video/screen share (F11), speaker diarization (see limitations).

## Run it

### 1. Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp ../.env.example .env
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs. On first start the DB is seeded with the demo data from the mock (users Алия / Ерлан / Айгерим, the "Планирование спринта" meeting, one pending AI draft, three backlog tasks). Turn off with `SEED_DEMO=false`.

The Whisper model downloads on the first transcription (`small` ≈ 500 MB). Use `WHISPER_MODEL=tiny` for quick tests, `large-v3` + `WHISPER_DEVICE=cuda` if you have a GPU.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173, /api is proxied to :8000
```

### 3. Audio calls (LiveKit + recording)

```bash
mkdir -p data/recordings && chmod 777 data/recordings     # the egress container writes here
docker compose up livekit egress redis
```

Run the backend locally (step 1) with `LIVEKIT_API_URL=http://localhost:7880`, **or** run everything including the backend in Docker: `docker compose up --build`.

LiveKit calls the backend webhook at `http://backend:8000/api/livekit/webhook` (set in `livekit.yaml`). If you run the backend *outside* Docker, change that URL to `http://host.docker.internal:8000/api/livekit/webhook`.

Open Qadam in two separate browser sessions (e.g. a normal and a private window; tabs of one window share the login cookie), log in as different demo users, start a call in one and join from the other (Звонок → «Идут сейчас»). **«Завершить для всех»** closes the room → Egress finalises the OGG → webhook → Whisper → drafts appear in **Проверка**.

Without LiveKit (empty `LIVEKIT_API_KEY`) the app still works end to end through **Звонок → Загрузить запись** (any audio file) or by pasting a transcript.

### Tests

```bash
cd backend && python -m pytest
cd frontend && npm test          # plain-JS logic, Node's built-in runner
```

## How a recording becomes tasks

```
browser (livekit-client) ──join token──▶ POST /api/meetings/{id}/call/token
        │ WebRTC
     LiveKit ──room_started webhook──▶ backend starts audio-only Egress → data/recordings/*.ogg
        │ call ends (POST …/call/end or room empties)
     LiveKit ──egress_ended webhook──▶ backend: status=processing, background job:
                                        faster-whisper → Segment rows → DraftGenerator → DraftTask rows
                                        status=ready  (or failed + reason; nothing is silently lost)
review UI ──approve──▶ Task (QAD-n) + activity event  → backlog and board
```

## Drafting: rules or a self-hosted LLM

Everything the rest of the app needs is the `DraftGenerator` protocol in `backend/app/services/drafting.py`;
`DRAFTER` picks the implementation:

| `DRAFTER` | What drafts the tasks |
| --- | --- |
| `placeholder` (default) | `RuleDrafter`: keyword/regex rules (ru + en): «давайте / надо / нужно», «пусть сделает <имя>», weekdays, «готово, когда …». The rules live in `services/rules.py`, the edge cases they must pass in `tests/test_edge_cases.py`. Deterministic, no network |
| `llm` | `LLMDrafter`: a small self-hosted model (Qwen via llama.cpp) behind an OpenAI-compatible API; falls back to the rules on any failure |
| `none` | no drafts |

Re-run any drafter on stored transcripts with **«Пересоздать черновики»** (`POST /api/meetings/{id}/reprocess`).

### LLM drafter (`DRAFTER=llm`) — experimental, off locally, on in production

```
Segment rows ─► sentences ─► windows around cue sentences ─► llama-server (JSON schema) ─► guards ─► DraftTask
```

* **The model proposes, code checks, a human approves.** The guards enforce F5 AC2 regardless of what the model says:
  an assignee must be a teammate *named* in the task's own lines (a speaker label is not an assignment), a deadline
  must have been said and is dated by the rules, criteria and titles must be grounded in the transcript, the quote
  is cut from the transcript by code. Server down, timeout or broken JSON → the rule drafter, nothing is lost.
* Code: `services/llm_drafting.py` (pipeline + guards), `services/llm_prompts.py` (prompts per language — small
  models follow the prompt's language, so English meetings get an English prompt; Kazakh goes with the Russian one).
* Settings: `LLM_BASE_URL`, `LLM_MODEL` (Ollama needs the tag, llama-server ignores it), `LLM_MODE`
  (`extract` default, `refine`, `full`), `LLM_TIMEOUT_SEC` — see `.env.example`.
* Run locally: put a GGUF model into `data/models/` and start the `llm` compose profile:
  ```bash
  curl -L -o data/models/Qwen3-1.7B-Q4_K_M.gguf \
    https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf
  DRAFTER=llm docker compose --profile llm up --build
  ```
* **Status:** `docker-compose.prod.yml` runs Qwen3-1.7B with `DRAFTER=llm` (set `DRAFTER=placeholder` in `.env` to
  turn it off); the dev stand keeps `DRAFTER=placeholder`. The dev stand has 1 vCPU and
  ~2 GB for the whole project; Qwen3-1.7B Q4_K_M needs ~1.45 GB RSS and ~5–10 s per fragment on one core.
  Keep `--cache-ram` small (256 MB in both compose files): llama-server's prompt cache defaults to 8 GB and, under a
  2 GB limit, got the server OOM-killed after ~15 min of drafting (the drafts fell back to the rules). Quality is
  measured with `backend/eval` (12 real meetings ru/en + synthetic cases, see `backend/eval/README.md`); on real
  meetings no model up to 2B parameters reaches the targets yet, mostly because of false positives.

## Known limitations

- **No speaker labels from calls.** The recording is one mixed audio track, so Whisper segments have no speaker. Per-participant track recording or diarization is the next step; until then the transcript shows text and timestamps only (manual transcripts with `Имя: текст` do keep names).
- **Whisper is not live.** The transcript appears after the call ends (matches F4 AC1: "attached within a few minutes"), so the in-call screen has no live transcript panel like the mock's static one.
- Login throttling and the JWT secret fallback are per process. With several API workers set `JWT_SECRET` and move throttling to Redis.
- No self-service sign-up or "forgot password" e-mail: an admin creates users and resets passwords.
- Whisper runs in a FastAPI background task inside the API process — fine for one pilot team; move to a queue (RQ / Celery) if several long recordings run at once.
- Due dates are entered as free text ("пятница", "12 ноября"). A calendar date is derived when the wording is exact; numeric forms like "12.11" are not recognised yet, so such tasks get no sprint proposal.
- "В следующую пятницу" / "next Friday" is read as the Friday of the next calendar week and shown as «пятница на следующей неделе», because some people mean the coming one.
- A teammate is recognised only if the account name is written in the language of the meeting: «Ерлан» in the transcript does not match an account called "Yerlan". Two active accounts with the same name are never assigned automatically.
- Sprint state and "today" use UTC, so in Almaty a sprint starts and finishes at 05:00 local time.
- Task keys (`QAD-N`) are numbered across all teams, so a team's own keys can have gaps.
- A person belongs to one team. Someone who works in two teams needs two accounts; only admins see every team.
- A team's code is its key: anybody who has it can join as a member. A lead who shared it too widely issues a new one.
- Registration does not check that the e-mail exists (no confirmation letter): the warning about non-KBTU addresses
  is the only check.
- Not verified in the sandbox this was written in (no network): `npm install`, the LiveKit/Egress round trip and the FastAPI test suite. The drafting logic was run directly and all frontend files pass a syntax check — expect to fix small things on first run, most likely in the LiveKit/Egress setup.

## Troubleshooting

- **Call connects but nobody hears anything locally:** WebRTC through Docker on some hosts needs the UDP/TCP ports above reachable; `7881/tcp` is the fallback.
- **«Запись пока не началась»:** the `room_started` webhook did not reach the backend — check the webhook URL in `livekit.yaml` (see step 3) and `docker compose logs livekit egress`.
- **Egress finishes but the file is missing:** permissions on `data/recordings` (`chmod 777` for local dev).
- **First transcription is slow:** the model is downloading and loading; subsequent ones reuse it. Timing per audio minute is logged (`qadam.transcription`) — the same metric as the T4 benchmark.

---

```
                                    __
                                 __|    done
                              __|    review
                           __|    in progress
                     o  __|    backlog
                    /|\|    meeting
                    / \
```

*Qadam* (қадам) is Kazakh for "step". Every big release starts with a small one, usually right after
someone on a call says «давайте сделаем».
