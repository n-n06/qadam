# Deploy to https://qadam-kbtu.asia

1. **DNS** (A records to the server's public IP): `qadam-kbtu.asia` and `lk.qadam-kbtu.asia`.
2. **Firewall:** open 80/tcp, 443/tcp, 7881/tcp, 7882/udp.
   **Server size:** 4 vCPU / 8 GB RAM / 40 GB disk (Whisper `small`, Qwen3-1.7B, LiveKit Egress and the app together).
3. On the server (Docker + compose installed):
   ```bash
   git clone <repo> && cd qadam
   mkdir -p data/recordings data/models && chmod 777 data/recordings
   curl -L -o data/models/Qwen3-1.7B-Q4_K_M.gguf \
     https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf   # ~1.1 GB, for DRAFTER=llm
   cp deploy/.env.prod.example .env      # fill in the secrets
   docker compose -f docker-compose.prod.yml up -d --build
   ```
4. Open https://qadam-kbtu.asia and log in as `ADMIN_EMAIL`. Add the team on **Команда**.
5. Smoke test: create a meeting → paste a transcript → draft appears in **Проверка** → approve → task on **Доска**
   with the «Со встречи» badge. Screenshot the login page with the padlock for the report (DoD3).


## CD to the production server (`.github/workflows/deploy.yml`)
After CI is green on `main` the workflow builds `qadam-backend` and `qadam-web` (Caddy + frontend) on the runner, ships
them over SSH, switches `IMAGE_TAG` in `/root/qadam/.env`, restarts the `qadam` compose project
(`docker-compose.prod.yml`) and rolls back if `/api/health` does not come up. Run manually: Actions → Deploy → Run workflow.

Repository secrets: `DEPLOY_HOST` (the server's IP), `DEPLOY_USER` (`root`), `DEPLOY_SSH_KEY` (a dedicated key, never a
personal one), `DEPLOY_KNOWN_HOSTS` (output of `ssh-keyscan -t ed25519 <host>`).
The CD key is restricted in the server's `authorized_keys` (`restrict,command="/root/qadam/deploy.sh"`): it can only run
`load` and `deploy <tag>` (`deploy/stand/deploy.sh`), cannot read `/root/qadam/.env` and cannot open a shell.
CD uploads images only: when `docker-compose.prod.yml`, `deploy.sh` or `backup.sh` change, copy them to `/root/qadam/`
by hand, and add new variables to `/root/qadam/.env` by hand.

`deploy/stand/` also holds the files of the retired shared dev VM (its compose file, nginx config, `attach-caddy.sh`);
production does not use them.

## Backup, restore, rollback (ST15)

### Switch it on (once, by hand: CD does not copy these files)
Copy `deploy/stand/deploy.sh` and `deploy/stand/backup.sh` to `/root/qadam/`, then:
```bash
chmod 700 /root/qadam/*.sh
nano /root/qadam/.env                     # add SUPPORT_CONTACT=... (shown on the public login page)
crontab -e                            # add: 15 21 * * * /root/qadam/backup.sh >> /root/qadam/backup.log 2>&1
```
**The app deletes recordings older than 30 days** (`AUDIO_RETENTION_DAYS`): copy anything you want to keep first.

### What it does
* Every day: a `pg_dump` of the database (14 days kept, `qadam-db-<date>.dump`) and an archive of the recordings (one
  copy) in `/root/qadam/backups`. A dump replaces nothing until it was restored into a scratch database and counted;
  the recordings archive is unpacked to the end first.
* Before every deploy: a copy of the database. If it fails, the deploy stops and the running version stays.
* After a healthy deploy: images older than the previous version are deleted (issue I2, the full disk of 27 Oct).
* Before every upload and deploy: a disk check (RA2). Above 80% used, old qadam images are removed first (the running
  version and the one being deployed stay); if the disk is still above 80%, the step stops before anything changes and
  the Deploy run fails on GitHub. Free space by hand (`docker system df`, old copies in `backups/`) and run it again.

The copies are on the same server, so they do not survive losing it. Take them off the server regularly, from your laptop:
`rsync -a root@<host>:qadam/backups/ ~/qadam-backups/`. They contain meeting data: keep them private.

### Restore
```bash
cd /root/qadam && ls -lh backups
C="docker compose -p qadam -f docker-compose.prod.yml"
./backup.sh verify backups/qadam-db-<date>.dump   # shows how many users, meetings and tasks are inside
./backup.sh db                                    # a copy of the current state, in case you want it back
$C stop backend
$C exec -T postgres pg_restore -U qadam -d qadam --clean --if-exists --no-owner --single-transaction --exit-on-error \
  < backups/qadam-db-<date>.dump                  # all or nothing: on any error the database stays as it was
$C run --rm --no-deps -T backend python -m app.backup restore < backups/qadam-recordings.tgz   # only if recordings are lost too
$C up -d
```
**Restore drill:** do this once on the server, then sign in and compare the number of tasks. Write the date and the result
into the project status. Every backup already restores its dump into a scratch database (`backup.sh`, tested with a
fake docker in `deploy/stand/test.sh`), but only the drill proves the way back into the live database.

### Rollback to the previous version
A deploy that fails its health check rolls back by itself. By hand, with a tag from `docker images qadam-backend`:
```bash
SSH_ORIGINAL_COMMAND="deploy main-<commit>" /root/qadam/deploy.sh
```
The database does not need a restore: new versions only add tables and columns.

### Site and certificate check
`.github/workflows/site-check.yml` looks at the site every morning from outside and fails (GitHub sends an e-mail) if it
does not answer or a certificate expires within 14 days. It runs once the file is on `main`.
