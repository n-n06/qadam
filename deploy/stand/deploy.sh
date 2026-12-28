#!/usr/bin/env bash
# Forced command for the CD key (authorized_keys: restrict,command="...deploy.sh"). Only two operations exist:
#   load            - stdin: gzipped `docker save` tarball -> docker load
#   deploy <tag>    - copy the database, switch IMAGE_TAG in .env, recreate the qadam project, health-check,
#                     roll back on failure, delete images older than the previous version
# Both check the disk first (RA2, issue I2): above DISK_LIMIT old qadam images are removed, and if the disk is still
# too full the step stops before anything changes, so the run fails on GitHub instead of half-way on the server.
# Runs next to docker-compose.prod.yml and its .env in /root/qadam on the production server.
set -uo pipefail
cd "${QADAM_DIR:-/root/qadam}" || exit 1
DISK_LIMIT=80   # percent used
read -r cmd arg <<<"${SSH_ORIGINAL_COMMAND:-}"

currentTag() { grep '^IMAGE_TAG=' .env | cut -d= -f2; }
# Percent used on the disk with Docker's images and on the one with the backups (usually the same disk): the fuller.
diskUsed() {
  local root; root=$(docker info --format '{{.DockerRootDir}}' 2>/dev/null); [ -n "$root" ] || root=/var/lib/docker
  df -P "$root" . | awk 'NR > 1 { sub("%", "", $5); if ($5 + 0 > max) max = $5 + 0 } END { print max + 0 }'
}
# qadam images with none of the given tags; images of other projects on the VM are never listed
qadamImagesExcept() {
  local keep; keep=$(IFS='|'; echo "$*")
  docker images --format "{{.Repository}}:{{.Tag}}" | grep -E "^qadam-(backend|web):main-" | grep -vE ":($keep)$"
}
roomFor() {  # $@ = tags to keep. Above DISK_LIMIT removes the other qadam images; fails if that is not enough
  local used; used=$(diskUsed)
  [ "$used" -le "$DISK_LIMIT" ] && return 0
  echo "Disk ${used}% full (limit ${DISK_LIMIT}%): removing old qadam images" >&2
  qadamImagesExcept "$@" | xargs -r docker rmi >&2
  used=$(diskUsed)
  [ "$used" -le "$DISK_LIMIT" ] && return 0
  echo "Disk still ${used}% full after removing old images, so nothing was changed. Free space on the server" \
    "(docker system df; old copies in backups/) and run the deploy again." >&2
  return 1
}

case "$cmd" in
  load)
    roomFor "$(currentTag)" || exit 1   # the running version stays: it is what a failed deploy rolls back to
    gunzip | docker load ;;
  deploy)
    [[ "$arg" =~ ^main-[0-9a-f]{7,40}$ ]] || { echo "bad tag" >&2; exit 2; }
    for img in qadam-backend qadam-web; do
      docker image inspect "$img:$arg" >/dev/null 2>&1 || { echo "image $img:$arg not loaded" >&2; exit 2; }
    done
    PREV=$(currentTag)
    setTag() { sed -i "s/^IMAGE_TAG=.*/IMAGE_TAG=$1/" .env; docker compose -p qadam -f docker-compose.prod.yml up -d; }
    # the backend's loopback port: works before DNS and certificates exist, and checks the app, not only Caddy
    healthy() { for _ in $(seq 1 20); do curl -fs localhost:8000/api/health >/dev/null && return 0; sleep 3; done; return 1; }
    removeOldImages() {  # keeps this version and the previous one
      [ "$arg" = "$PREV" ] && return
      qadamImagesExcept "$arg" "$PREV" | xargs -r docker rmi
    }
    roomFor "$arg" "$PREV" || exit 1   # the copy of the database needs room too
    # pg_dump of the database, checked by a restore into a scratch database, before anything changes
    bash backup.sh db >&2 || { echo "Backup failed, nothing was changed" >&2; exit 1; }
    setTag "$arg"
    if healthy; then
      echo "Deployed $arg (was $PREV)"
      removeOldImages
      exit 0
    fi
    echo "Health check failed, rolling back to $PREV" >&2
    setTag "$PREV"; healthy || echo "Rollback also unhealthy!" >&2
    exit 1 ;;
  *)
    echo "denied" >&2; exit 126 ;;
esac
