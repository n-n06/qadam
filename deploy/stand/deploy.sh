#!/usr/bin/env bash
# Forced command for the CD key (authorized_keys: restrict,command="...deploy.sh"). Only two operations exist:
#   load            - stdin: gzipped `docker save` tarball -> docker load
#   deploy <tag>    - copy the database, switch IMAGE_TAG in .env, recreate the qadam project, health-check,
#                     roll back on failure, delete images older than the previous version
# Runs next to docker-compose.prod.yml and its .env in /root/qadam on the production server.
set -uo pipefail
cd "${QADAM_DIR:-/root/qadam}" || exit 1
read -r cmd arg <<<"${SSH_ORIGINAL_COMMAND:-}"
case "$cmd" in
  load)
    gunzip | docker load ;;
  deploy)
    [[ "$arg" =~ ^main-[0-9a-f]{7,40}$ ]] || { echo "bad tag" >&2; exit 2; }
    for img in qadam-backend qadam-web; do
      docker image inspect "$img:$arg" >/dev/null 2>&1 || { echo "image $img:$arg not loaded" >&2; exit 2; }
    done
    PREV=$(grep '^IMAGE_TAG=' .env | cut -d= -f2)
    setTag() { sed -i "s/^IMAGE_TAG=.*/IMAGE_TAG=$1/" .env; docker compose -p qadam -f docker-compose.prod.yml up -d; }
    # the backend's loopback port: works before DNS and certificates exist, and checks the app, not only Caddy
    healthy() { for _ in $(seq 1 20); do curl -fs localhost:8000/api/health >/dev/null && return 0; sleep 3; done; return 1; }
    removeOldImages() {  # keeps this version and the previous one; images of other projects on the VM are not touched
      [ "$arg" = "$PREV" ] && return
      docker images --format "{{.Repository}}:{{.Tag}}" | grep -E "^qadam-(backend|web):main-" \
        | grep -vE ":($arg|$PREV)$" | xargs -r docker rmi
    }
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
