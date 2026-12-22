#!/usr/bin/env bash
# Encrypt the CRM's database and attachments and send them to the Cloudflare R2 bucket chosen in
# setup-backups.sh. Run every night by a systemd timer, and by hand before a risky change.
#
# The PC knows only the public half of the key, so neither it nor Cloudflare can open a backup.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
. ./backup-lib.sh
start

# The database first: an attachment added meanwhile is then an extra file, not a missing one.
docker compose exec -T crm-db pg_dump -U postgres -Fc crm_db >"$work/crm.dump"
docker compose exec -T crm-backend tar -cf - -C /app/media . >"$work/media.tar"
name="crm-$(date --utc +%Y-%m-%dT%H%M%SZ).tar.age"
tar -cf - -C "$work" crm.dump media.tar | age --recipient "$BACKUP_RECIPIENT" --output "$work/$name"

# R2 refuses the file if what arrives does not match this hash.
hash="$(sha256sum "$work/$name" | cut -d' ' -f1)"
bucket --upload-file "$work/$name" --header "x-amz-content-sha256: $hash" "$BACKUP_URL/$name"

# The weekly summary reads these two dates, and warns if the bucket stops deleting old backups.
names="$(backup_names)"
grep -oE -m 1 '[0-9]{4}-[0-9]{2}-[0-9]{2}' <<<"$names" >"$data/backups/oldest"
date --utc +%FT%TZ >"$data/backups/last"
chmod 644 "$data/backups/oldest" "$data/backups/last"
echo "Backup $name is in the bucket ($(du -h "$work/$name" | cut -f1))."
