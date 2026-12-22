#!/usr/bin/env bash
# Security updates for what runs around BottleCRM: the database, Redis and the system under
# contact-intake. BottleCRM itself stays on the version in .env. Run weekly by a systemd timer.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

docker compose pull --quiet --ignore-buildable
docker compose build --quiet --pull
docker compose up --detach --wait
