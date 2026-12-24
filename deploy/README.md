# Deploy to https://qadam-kbtu.asia

1. **DNS** (A records to the server's public IP): `qadam-kbtu.asia` and `lk.qadam-kbtu.asia`.
2. **Firewall:** open 80/tcp, 443/tcp, 7881/tcp, 7882/udp.
3. On the server (Docker + compose installed):
   ```bash
   git clone <repo> && cd qadam
   mkdir -p data/recordings && chmod 777 data/recordings
   cp deploy/.env.prod.example .env      # fill in the secrets
   docker compose -f docker-compose.prod.yml up -d --build
   ```
4. Open https://qadam-kbtu.asia and log in as `ADMIN_EMAIL`. Add the team on **Команда**.
5. Smoke test: create a meeting → paste a transcript → draft appears in **Проверка** → approve → task on **Доска**
   with the «Со встречи» badge. Screenshot the login page with the padlock for the report (DoD3).


## CD to the shared dev VM (`.github/workflows/deploy.yml`)
After CI is green on `main` the workflow builds the images on the runner, ships them over SSH, restarts the
`qadam` compose project and rolls back if `/api/health` does not come up. Files for this stand: `deploy/stand/`.
Repository secrets: `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY` (a dedicated key, never a personal one),
`DEPLOY_KNOWN_HOSTS` (output of `ssh-keyscan -t ed25519 <host>`). Run manually: Actions → Deploy → Run workflow.
The CD key is restricted in the server's `authorized_keys` (`restrict,command="/home/ubuntu/qadam/deploy.sh"`): it can
only run `load` and `deploy <tag>` (`deploy/stand/deploy.sh`), cannot read `~/qadam/.env` and cannot open a shell.
The compose file lives on the server and is NOT uploaded by CD: when it changes, copy `deploy/stand/docker-compose.yml`
to `~/qadam/` by hand, and add new variables to `~/qadam/.env` by hand.

### Calls on the stand
`deploy/stand/docker-compose.yml` runs LiveKit + Egress + Redis next to the app (published on the host: 7881/tcp and
7882/udp only; signalling goes through the host's Caddy at `wss://lk.<domain>`). `LIVEKIT_API_KEY/SECRET` live in the
server's `~/qadam/.env` (generate your own pair, never the `devkey` from `.env.example`). Egress must not run as root
(pulseaudio refuses). On a 1 vCPU VM the Egress CPU budget is lowered for audio-only recording (`cpu_cost` in the compose).
`deploy/stand/attach-caddy.sh` adds both site blocks to the host's Caddyfile; rerun it after every deploy of the host project.
The cloud firewall of the VM must allow 7881/tcp and 7882/udp.

## Backup, restore, rollback (ST15)

### Switch it on (once, by hand: CD does not copy these files)
Copy `deploy/stand/deploy.sh`, `deploy/stand/backup.sh` and `deploy/stand/docker-compose.yml` to `~/qadam/`, then:
```bash
chmod +x ~/qadam/*.sh
nano ~/qadam/.env                     # add SUPPORT_CONTACT=... (shown on the public login page)
crontab -e                            # add: 15 21 * * * /home/ubuntu/qadam/backup.sh >> /home/ubuntu/qadam/backup.log 2>&1
```
`backup.sh` needs the version of the app that has `app/backup.py`; before that version is deployed it fails and changes
nothing. **The first start of that version deletes recordings older than 30 days** (`AUDIO_RETENTION_DAYS`): copy
anything you want to keep first.

### What it does
* Every day: a consistent copy of the database (14 days kept) and of the recordings (one copy) in `~/qadam/backups`.
  Each archive is unpacked and checked before it replaces an older one.
* Before every deploy: a copy of the database. If it fails, the deploy stops and the running version stays.
* After a healthy deploy: images older than the previous version are deleted (issue I2, the full disk of 27 Oct).

The copies are on the same VM, so they do not survive losing it. Take them off the server regularly, from your laptop:
`rsync -a ubuntu@<host>:qadam/backups/ ~/qadam-backups/`. They contain meeting data: keep them private.

### Restore
```bash
cd ~/qadam && ls -lh backups
app() { docker compose -p qadam run --rm --no-deps -T qadam-backend python -m app.backup "$@"; }
app verify < backups/qadam-db-<date>.tgz          # shows how many users, meetings and tasks are inside
docker compose -p qadam stop qadam-backend
app restore < backups/qadam-db-<date>.tgz         # the replaced database stays as /data/qadam.db.before-restore
app restore < backups/qadam-recordings.tgz        # only if recordings are lost too
docker compose -p qadam up -d
```
**Restore drill:** do this once on the server, then sign in and compare the number of tasks. Write the date and the result
into the project status. CI repeats the same create, lose, restore cycle on every push (`backend/tests/test_backup.py`),
but only the drill proves it for the real data.

### Rollback to the previous version
A deploy that fails its health check rolls back by itself. By hand, with a tag from `docker images qadam-backend`:
```bash
SSH_ORIGINAL_COMMAND="deploy main-<commit>" ~/qadam/deploy.sh
```
The database does not need a restore: new versions only add tables and columns.

### Site and certificate check
`.github/workflows/site-check.yml` looks at the site every morning from outside and fails (GitHub sends an e-mail) if it
does not answer or a certificate expires within 14 days. It runs once the file is on `main`.
