#!/usr/bin/env bash
# Pull the latest images and restart only what changed. Run by a systemd timer.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

docker compose pull --quiet
docker compose up --detach --remove-orphans
docker image prune --force >/dev/null
