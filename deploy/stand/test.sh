#!/usr/bin/env bash
# Runs deploy.sh and backup.sh against a fake docker, so that CI finds a broken script before the server does.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
QADAM_DIR=$(mktemp -d); export QADAM_DIR
trap 'rm -rf "$QADAM_DIR"' EXIT
trap 'echo "::error::test.sh stopped at line $LINENO"' ERR   # "::error::" is shown on the pull request
cp "$here/deploy.sh" "$here/backup.sh" "$QADAM_DIR"
mkdir "$QADAM_DIR/bin"; export PATH="$QADAM_DIR/bin:$PATH"

cat > "$QADAM_DIR/bin/docker" <<'STUB'
#!/usr/bin/env bash
echo "tag=${IMAGE_TAG:-} docker $*" >> "$QADAM_DIR/calls"
case "$*" in
  *"pg_dump "*|*"app.backup create-"*) [ -z "${BACKUP_FAILS:-}" ] || exit 1; echo archive ;;
  *"pg_restore "*|*"app.backup verify") grep -q archive && [ -z "${BACKUP_DAMAGED:-}" ] ;;
  "image inspect "*) grep -qx "$3" "$QADAM_DIR/images" ;;
  "images "*) cat "$QADAM_DIR/images" ;;
  "rmi "*) shift; for i in "$@"; do grep -vx "$i" "$QADAM_DIR/images" > "$QADAM_DIR/left"; mv "$QADAM_DIR/left" "$QADAM_DIR/images"; done
    cp "$QADAM_DIR/disk_after_rmi" "$QADAM_DIR/disk" 2>/dev/null || true ;;   # removing images frees the disk
  "info "*) echo /var/lib/docker ;;
  load) cat > /dev/null ;;
esac
STUB
cat > "$QADAM_DIR/bin/df" <<'STUB'
#!/usr/bin/env bash
# df -P <paths>: one line per path, as full as the file "disk" says
echo "Filesystem 1024-blocks Used Available Capacity Mounted on"
shift; for _ in "$@"; do echo "/dev/vda1 41152736 0 0 $(cat "$QADAM_DIR/disk")% /"; done
STUB
cat > "$QADAM_DIR/bin/curl" <<'STUB'
#!/usr/bin/env bash
! grep -q "IMAGE_TAG=${SICK_TAG:-none}" "$QADAM_DIR/.env"   # the health check
STUB
printf '#!/usr/bin/env bash\n' > "$QADAM_DIR/bin/sleep"
chmod +x "$QADAM_DIR"/bin/*

OLD=main-1111111 CURRENT=main-2222222 NEW=main-3333333
start() {  # a server that runs CURRENT and has just received NEW
  echo; echo "== $1"
  rm -rf "$QADAM_DIR/backups" "$QADAM_DIR/calls" "$QADAM_DIR/disk_after_rmi"; touch "$QADAM_DIR/calls"
  echo 50 > "$QADAM_DIR/disk"
  printf 'DOMAIN=example.org\nIMAGE_TAG=%s\n' "$CURRENT" > "$QADAM_DIR/.env"
  for tag in $OLD $CURRENT $NEW; do echo "qadam-backend:$tag"; echo "qadam-web:$tag"; done > "$QADAM_DIR/images"
  echo "digitron-api:$OLD" >> "$QADAM_DIR/images"
}
deploy() { SSH_ORIGINAL_COMMAND="deploy $1" bash "$QADAM_DIR/deploy.sh"; }
upload() { echo images | gzip | SSH_ORIGINAL_COMMAND=load bash "$QADAM_DIR/deploy.sh"; }
disk() { echo "$1" > "$QADAM_DIR/disk"; echo "${2:-$1}" > "$QADAM_DIR/disk_after_rmi"; }  # now, after removing images
backup() { bash "$QADAM_DIR/backup.sh"; }
refused() { if "$@"; then echo "::error::should have failed: $*"; exit 1; fi; }
check() { "$@" || { echo "::error::check failed: $*"; exit 1; }; }
running() { grep -qx "IMAGE_TAG=$1" "$QADAM_DIR/.env"; }
has_image() { grep -qx "$1" "$QADAM_DIR/images"; }
copies() { find "$QADAM_DIR/backups" -name "$1" 2>/dev/null | wc -l; }

start "a good version: copy first, then switch, keep one version back"
deploy $NEW
check running $NEW
check [ "$(copies 'qadam-db-*.dump')" = 1 ]
check grep -q "docker compose .*exec -T postgres pg_dump" "$QADAM_DIR/calls"
check grep -q "pg_restore .*qadam_verify" "$QADAM_DIR/calls"   # the copy was checked by a real restore
check has_image "qadam-backend:$CURRENT"
refused has_image "qadam-backend:$OLD"
refused has_image "qadam-web:$OLD"
check has_image "digitron-api:$OLD"

start "an unhealthy version: back to the previous one, nothing deleted"
SICK_TAG=$NEW refused deploy $NEW
check running $CURRENT
check has_image "qadam-backend:$OLD"

start "no backup, no update"
BACKUP_FAILS=1 refused deploy $NEW
check running $CURRENT
refused grep -qE "up -d$" "$QADAM_DIR/calls"   # the app was not touched (backup.sh only starts postgres)

start "a full disk: old images go first, then the update runs as usual"
disk 85 60
deploy $NEW
check running $NEW
refused has_image "qadam-backend:$OLD"
check has_image "qadam-backend:$CURRENT"
check has_image "digitron-api:$OLD"   # other projects' images are never removed
check [ "$(grep -n ' rmi ' "$QADAM_DIR/calls" | head -1 | cut -d: -f1)" -lt "$(grep -n 'pg_dump' "$QADAM_DIR/calls" | cut -d: -f1)" ]

start "a disk that stays full: no copy, no switch, the running version and the new one stay"
disk 92 88
refused deploy $NEW
check running $CURRENT
refused grep -q "pg_dump" "$QADAM_DIR/calls"
refused has_image "qadam-backend:$OLD"
check has_image "qadam-backend:$CURRENT"
check has_image "qadam-web:$NEW"

start "upload on a full disk: old images go first, the running version stays"
disk 85 70
upload
check grep -q "docker load" "$QADAM_DIR/calls"
refused has_image "qadam-web:$OLD"
check has_image "qadam-web:$CURRENT"

start "upload on a disk that stays full: nothing is loaded"
disk 95
refused upload
refused grep -q "docker load" "$QADAM_DIR/calls"
check running $CURRENT

start "upload with room: nothing is removed"
upload
check grep -q "docker load" "$QADAM_DIR/calls"
refused grep -q " rmi " "$QADAM_DIR/calls"
check has_image "qadam-backend:$OLD"

start "rollback by hand"
deploy $NEW > /dev/null
deploy $CURRENT
check running $CURRENT
check has_image "qadam-backend:$NEW"

start "unknown commands and tags are refused"
refused deploy "main-3333333;reboot"
refused env SSH_ORIGINAL_COMMAND="cat .env" bash "$QADAM_DIR/deploy.sh"

start "daily backup: database and recordings, copies older than 14 days go"
mkdir "$QADAM_DIR/backups"
touch -d "20 days ago" "$QADAM_DIR/backups/qadam-db-old.dump"; touch -d "3 days ago" "$QADAM_DIR/backups/qadam-db-recent.dump"
backup
check [ "$(copies 'qadam-db-*.dump')" = 2 ]
check [ "$(copies 'qadam-recordings.tgz')" = 1 ]
refused test -e "$QADAM_DIR/backups/qadam-db-old.dump"

start "verify checks a given copy and writes nothing"
echo archive > "$QADAM_DIR/copy.dump"
check bash "$QADAM_DIR/backup.sh" verify "$QADAM_DIR/copy.dump"
check [ "$(copies '*.part')" = 0 ] && check [ "$(copies 'qadam-db-*')" = 0 ]
BACKUP_DAMAGED=1 refused bash "$QADAM_DIR/backup.sh" verify "$QADAM_DIR/copy.dump"

start "a damaged copy never replaces or removes a good one"
mkdir "$QADAM_DIR/backups"; touch -d "20 days ago" "$QADAM_DIR/backups/qadam-db-old.dump"
BACKUP_DAMAGED=1 refused backup
check [ "$(copies '*')" = 2 ]   # the folder itself and the old copy: no new archive, no .part
echo; echo "All checks passed"
