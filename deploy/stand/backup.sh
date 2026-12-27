#!/usr/bin/env bash
# Backup of the production server into /root/qadam/backups. Cron runs it every day, deploy.sh before every update (database only).
#   backup.sh       database + recordings
#   backup.sh db    database only
#   backup.sh verify backups/qadam-db-<date>.dump   restore a copy into a scratch database and count what is inside
# A copy replaces the old one only after it was checked: the database dump is restored into a scratch database and
# counted, the recordings archive is unpacked to the end. Restore: deploy/README.md.
set -euo pipefail
cd "${QADAM_DIR:-/root/qadam}"
KEEP_DAYS=14      # database copies; recordings have one copy, so audio deleted by the retention rule leaves it next day
WHAT=${1:-all}
[[ "$WHAT" =~ ^(all|db|verify)$ ]] || { echo "usage: backup.sh [all|db|verify FILE]" >&2; exit 2; }

umask 077         # meeting data: readable by the owner only
mkdir -p backups
trap 'rm -f backups/*.part' EXIT

compose() { docker compose -p qadam -f docker-compose.prod.yml "$@"; }
# pg_dump/pg_restore of the postgres container itself: always the server's own version.
pg() { compose exec -T postgres "$@"; }
# Recordings: a separate backend container with the same volumes, works while the app is running and when it is down.
app() { compose run --rm --no-deps -T backend python -m app.backup "$@"; }

check_db() {  # stdin: a dump. Restores it into a scratch database and prints what is inside.
  # shellcheck disable=SC2016  # $s is expanded by the container's shell
  pg sh -c 'dropdb -U qadam --if-exists qadam_verify && createdb -U qadam qadam_verify &&
    pg_restore -U qadam -d qadam_verify --no-owner --exit-on-error &&
    psql -U qadam -d qadam_verify -tA -F " " -c "SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM meetings),
      (SELECT count(*) FROM tasks)" | { read -r u m t && echo "verify: ok, users $u, meetings $m, tasks $t" >&2; }
    s=$?; dropdb -U qadam --if-exists qadam_verify; exit $s'
}

save_db() {  # $1 = file
  compose up -d --wait postgres >&2   # the dump needs the server, also when the rest is stopped
  pg pg_dump -U qadam -d qadam -Fc < /dev/null > "$1.part"
  check_db < "$1.part"
  mv "$1.part" "$1"
}

save_recordings() {  # $1 = file
  app create-recordings < /dev/null > "$1.part"
  app verify < "$1.part"
  mv "$1.part" "$1"
}

if [ "$WHAT" = verify ]; then check_db < "${2:?usage: backup.sh verify FILE}"; exit; fi
save_db "backups/qadam-db-$(date +%F-%H%M%S).dump"
if [ "$WHAT" = all ]; then save_recordings backups/qadam-recordings.tgz; fi
find backups -name 'qadam-db-*.dump' -mtime "+$KEEP_DAYS" -delete   # reached only if the new copy is good
echo "Backup done: $(du -sh backups | cut -f1) in $PWD/backups"
