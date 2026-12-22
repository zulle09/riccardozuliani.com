#!/usr/bin/env bash
# Replace everything in the CRM with a backup. Asks which one and for the backup key.
# Usage: restore.sh [FILE], where FILE is a backup you downloaded yourself.
set -euo pipefail
file="${1:+$(readlink -f "$1")}"
cd "$(dirname "$(readlink -f "$0")")"
. ./backup-lib.sh

if [ -z "$file" ]; then
  names="$(bucket "$BACKUP_URL?list-type=2" | grep -oE '<Key>crm-[0-9TZ-]+\.tar\.age</Key>' | sed -E 's/<[^>]*>//g' | sort || true)"
  if [ -z "$names" ]; then
    echo "There are no backups in the bucket." >&2
    exit 1
  fi
  echo "Backups in the bucket (times are UTC):"
  echo "$names"
  newest="$(tail -n 1 <<<"$names")"
  echo "Paste the name of the one to restore, or press Enter for $newest:"
  read -r name
  name="${name:-$newest}"
  if ! grep --quiet --line-regexp --fixed-strings -- "$name" <<<"$names"; then
    echo "There is no backup with that name." >&2
    exit 1
  fi
  file="$work/$name"
  bucket --output "$file" "$BACKUP_URL/$name"
fi

echo "Paste your backup key (it stays hidden):"
read -rs key
# Opened in full before anything in the CRM is touched.
age --decrypt --identity <(printf '%s\n' "$key") "$file" | tar -xf - -C "$work" crm.dump media.tar
tar -tf "$work/media.tar" >/dev/null

echo "This replaces everything in the CRM with that backup. Type yes to go on:"
read -r answer
if [ "$answer" != yes ]; then
  echo "Nothing was changed." >&2
  exit 1
fi

docker compose stop
docker compose up --detach --wait crm-db
docker compose exec -T crm-db pg_restore -U postgres --clean --if-exists --create --exit-on-error \
  -d postgres <"$work/crm.dump"
docker compose up --detach --wait
docker compose exec -T crm-backend find /app/media -mindepth 1 -delete
docker compose exec -T crm-backend tar -xf - -C /app/media <"$work/media.tar"
echo "The CRM is back as it was in the backup."
