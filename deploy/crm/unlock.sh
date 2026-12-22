#!/usr/bin/env bash
# Open the encrypted storage and start the CRM and the form. Needed after every restart of the PC.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

if [ "$EUID" -ne 0 ]; then
  echo "Run this script with sudo: sudo $0" >&2
  exit 1
fi
if mountpoint --quiet /srv/crm; then
  echo "The storage is already open."
  docker compose up --detach --wait
  exit
fi

[ -e /dev/mapper/crm ] || cryptsetup open /var/lib/riccardozuliani-crm.img crm
mount -o nodev,nosuid /dev/mapper/crm /srv/crm
if [ -e .env ]; then
  # Some containers need no storage and started without the others, so all of them start again.
  docker compose up --detach --wait --force-recreate
fi
