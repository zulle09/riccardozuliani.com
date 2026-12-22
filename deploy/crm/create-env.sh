#!/usr/bin/env bash
# Writes .env with freshly generated secrets, and the mailbox password and the calendar token in
# their own files, all on the encrypted storage. The lines left empty are explained in README.md.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

# CRM_DATA is only for smoke-test.sh, which has no encrypted storage.
data="${CRM_DATA:-/srv/crm}"
if [ -z "${CRM_DATA:-}" ] && ! mountpoint --quiet "$data"; then
    echo "The encrypted storage is not open. First time: sudo ./create-storage.sh. Later: sudo ./unlock.sh" >&2
    exit 1
fi
if [ -e "$data/.env" ]; then
    echo "$data/.env already exists. New secrets would lock you out of the existing database, so it was left alone." >&2
    exit 1
fi

echo "Paste the app password of the mailbox the CRM sends from (it stays hidden):"
IFS= read -rs mail_password
if [ -z "$mail_password" ]; then
    echo "No password entered." >&2
    exit 1
fi

echo "Paste the API token for the calendar, or press Enter to add it later (it stays hidden):"
IFS= read -rs calendar_token || true

secret() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }

umask 077
mkdir -p "$data"/{postgres,redis,media,outbox,schedule,payments,backups}
# Open to the containers that do not run as root. The folder above keeps everyone else out.
chmod 777 "$data"/{schedule,payments}
chmod 755 "$data/backups"
printf '%s' "$mail_password" > "$data/email-password"
printf '%s' "$calendar_token" > "$data/calendar-token"
chmod 644 "$data/email-password" "$data/calendar-token"

cat > "$data/.env" <<EOF
APP_DOMAIN=crm.riccardozuliani.com
# Not published. BottleCRM shows it in some links; only its mobile app would need it.
API_DOMAIN=crm-api.riccardozuliani.com
BOTTLECRM_VERSION=1.45.1
# The only address that can sign in. Its mailbox receives the sign-in links.
OWNER_EMAIL=info@riccardozuliani.com

# Generated. A new installation makes new ones, also when it restores a backup.
SECRET_KEY=$(secret)
RELAY_SECRET=$(secret)
DBPASSWORD=$(secret)
POSTGRES_PASSWORD=$(secret)

# Email: BottleCRM signs you in with an emailed link, so nobody gets in until this works.
# The password is not here but in email-password, next to this file: Docker keeps a copy of these
# settings outside the encrypted storage.
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.hostinger.com
EMAIL_PORT=465
EMAIL_USE_SSL=True
EMAIL_HOST_USER=info@riccardozuliani.com
DEFAULT_FROM_EMAIL=info@riccardozuliani.com

# From the CRM: Settings, Lead capture, New webhook.
LEAD_WEBHOOK_ID=
LEAD_WEBHOOK_KEY=

# From Cloudflare: Turnstile, the site's widget, secret key.
TURNSTILE_SECRET_KEY=
EOF
ln -sfn "$data/.env" .env
echo "Wrote $data/.env"
