# shellcheck shell=bash
# What setup-backups.sh, backup.sh and restore.sh share. Not run on its own.
umask 077

# CRM_DATA is only for smoke-test.sh, which has no encrypted storage.
data="${CRM_DATA:-/srv/crm}"

# curl on the bucket. The key goes in through a file descriptor, out of the list of processes.
bucket() {
  curl --silent --show-error --fail --retry 3 --connect-timeout 20 --aws-sigv4 aws:amz:auto:s3 \
    --config <(printf 'user = "%s:%s"\n' "$BACKUP_ACCESS_KEY" "$BACKUP_SECRET_KEY") "$@"
}

# The names of the backups in the bucket, oldest first. They start with the date.
backup_names() {
  local list
  list="$(bucket "$BACKUP_URL?list-type=2")" || return
  grep -oE '<Key>crm-[0-9TZ-]+\.tar\.age</Key>' <<<"$list" | sed -E 's/<[^>]*>//g' | sort || true
}

# Load the settings and make an empty folder, $work, on the encrypted storage.
start() {
  if [ ! -r "$data/backup.conf" ]; then
    echo "No backup settings in $data. First time: sudo ./setup-backups.sh. After a restart: sudo ./unlock.sh" >&2
    exit 1
  fi
  # shellcheck source=/dev/null
  . "$data/backup.conf"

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
}
