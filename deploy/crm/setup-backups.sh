#!/usr/bin/env bash
# Connect the nightly backups to a Cloudflare R2 bucket and make the key that opens them. Run once,
# with sudo, after create-env.sh. Run it again to change the bucket or its token.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

. ./backup-lib.sh

if [ ! -e "$data/.env" ]; then
  echo "The CRM's storage is not open or not set up. See README.md." >&2
  exit 1
fi
command -v age >/dev/null || apt-get install --yes --quiet age >/dev/null

echo "Paste the bucket's S3 API address, from its Settings page in Cloudflare:"
read -r url
url="${url%/}"
# The privacy notice says that backups stay in the European Union: only buckets made with the EU
# jurisdiction have ".eu." in their address.
if [[ ! "$url" =~ ^https://[0-9a-f]+\.eu\.r2\.cloudflarestorage\.com/[a-z0-9-]+$ ]] && [ -z "${CRM_DATA:-}" ]; then
  echo "It should look like https://ACCOUNT.eu.r2.cloudflarestorage.com/BUCKET. Without .eu. the bucket" >&2
  echo "is not kept in the EU: delete it and make a new one, with Specify jurisdiction set to EU." >&2
  exit 1
fi
echo "Paste the token's Access Key ID:"
read -r access_key
echo "Paste the token's Secret Access Key (it stays hidden):"
read -rs secret_key
if [[ ! "$access_key" =~ ^[A-Za-z0-9]+$ || ! "$secret_key" =~ ^[A-Za-z0-9]+$ ]]; then
  echo "The two keys hold only letters and numbers. Copy them again." >&2
  exit 1
fi

# shellcheck disable=SC2034 # bucket() uses them.
BACKUP_ACCESS_KEY="$access_key" BACKUP_SECRET_KEY="$secret_key"
check="$url/check-$(date --utc +%Y-%m-%dT%H%M%SZ)"
if ! bucket --data-binary check --request PUT --header 'Content-Type: text/plain' "$check"; then
  echo "The bucket does not accept files. Check its address, the two keys and the token's permission." >&2
  exit 1
fi
bucket --request DELETE "$check" >/dev/null 2>&1 || true
if ! bucket --head "$check" >/dev/null 2>&1; then
  echo
  echo "WARNING: this PC can delete files from the bucket, so the 30-day lock rule is missing."
  echo "Add it in the bucket's settings, as README.md says."
  echo
fi

echo "Paste your backup key, or press Enter if you do not have one yet (it stays hidden):"
read -rs key
new=
if [ -z "$key" ]; then
  new=1
  key="$(age-keygen 2>/dev/null | grep '^AGE-SECRET-KEY-')"
  echo
  echo "This is your backup key. Save it in your password manager now: it is the only thing that"
  echo "opens the backups, this PC does not keep it, and nobody can make it again."
  echo
  echo "  $key"
  echo
  echo "Copy it back from the password manager and paste it here (it stays hidden):"
  read -rs saved
  if [ "$saved" != "$key" ]; then
    echo "That is not the same key. Nothing was set up: run this script again for a new one." >&2
    exit 1
  fi
  if [ -t 1 ]; then printf '\033[H\033[2J\033[3J'; fi # Takes the key off the screen.
fi
if ! recipient="$(age-keygen -y <<<"$key" 2>/dev/null)"; then
  echo "That is not a backup key: it starts with AGE-SECRET-KEY-1." >&2
  exit 1
fi

umask 077
cat >"$data/backup.conf" <<CONF
BACKUP_URL='$url'
BACKUP_ACCESS_KEY='$access_key'
BACKUP_SECRET_KEY='$secret_key'
# The public half of the key: it encrypts and cannot decrypt.
BACKUP_RECIPIENT='$recipient'
CONF

if [ -n "$new" ]; then
  ./backup.sh
else
  # A new installation is still empty, and its backup would be the newest one in the bucket.
  echo "The settings are saved. On a new PC, bring your data back now: sudo ./restore.sh"
fi
if [ -z "${CRM_DATA:-}" ]; then
  systemctl link --quiet "$PWD/riccardozuliani-crm-backup.service"
  systemctl enable --quiet --now "$PWD/riccardozuliani-crm-backup.timer"
  echo "Backups run every night at 3:00."
fi
