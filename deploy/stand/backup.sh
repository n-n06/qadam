#!/usr/bin/env bash
# Backup of the stand into ~/qadam/backups. Cron runs it every day, deploy.sh before every update (database only).
#   backup.sh       database + recordings
#   backup.sh db    database only
# An archive replaces the old one only after it was unpacked and checked. Restore: deploy/README.md.
set -euo pipefail
cd "${QADAM_DIR:-/home/ubuntu/qadam}"
KEEP_DAYS=14      # database copies; recordings have one copy, so audio deleted by the retention rule leaves it next day
WHAT=${1:-all}
[[ "$WHAT" =~ ^(all|db)$ ]] || { echo "usage: backup.sh [all|db]" >&2; exit 2; }

umask 077         # meeting data: readable by the owner only
mkdir -p backups
trap 'rm -f backups/*.part' EXIT

# A separate container with the same volumes: works while the app is running, and when it is down.
app() { docker compose -p qadam run --rm --no-deps -T qadam-backend python -m app.backup "$@"; }

save() {  # $1 = db | recordings, $2 = archive
  app "create-$1" < /dev/null > "$2.part"
  app verify < "$2.part"
  mv "$2.part" "$2"
}

save db "backups/qadam-db-$(date +%F-%H%M%S).tgz"
if [ "$WHAT" = all ]; then save recordings backups/qadam-recordings.tgz; fi
find backups -name 'qadam-db-*.tgz' -mtime "+$KEEP_DAYS" -delete   # reached only if the new copy is good
echo "Backup done: $(du -sh backups | cut -f1) in $PWD/backups"
