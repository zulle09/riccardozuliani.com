# shellcheck shell=bash
# What backup.sh and restore.sh share. Not run on its own.
umask 077

# CRM_DATA is only for smoke-test.sh, which has no encrypted storage.
data="${CRM_DATA:-/srv/crm}"
if [ ! -r "$data/backup.conf" ]; then
  echo "No backup settings in $data. First time: sudo ./setup-backups.sh. After a restart: sudo ./unlock.sh" >&2
  exit 1
fi
. "$data/backup.conf"

# curl on the bucket. The key goes in through a file descriptor, out of the list of processes.
bucket() {
  curl --silent --show-error --fail --retry 3 --connect-timeout 20 --aws-sigv4 aws:amz:auto:s3 \
    --config <(printf 'user = "%s:%s"\n' "$BACKUP_ACCESS_KEY" "$BACKUP_SECRET_KEY") "$@"
}

# One backup or restore at a time. What a power cut left of an earlier one goes away first.
exec 9<"$data/backup.conf"
if ! flock --nonblock 9; then
  echo "A backup or a restore is already running." >&2
  exit 1
fi
work="$data/backup-work"
rm -rf "$work"
mkdir "$work"
trap 'rm -rf "$work"' EXIT
