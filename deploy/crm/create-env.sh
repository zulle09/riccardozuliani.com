#!/bin/sh
# Writes .env with freshly generated secrets. The lines left empty are explained in README.md.
set -e

cd "$(dirname "$0")"
if [ -e .env ]; then
    echo ".env already exists. New secrets would lock you out of the existing database, so it was left alone." >&2
    exit 1
fi

secret() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }

umask 077
cat > .env <<EOF
APP_DOMAIN=crm.riccardozuliani.com
# Not published. BottleCRM shows it in some links; only its mobile app would need it.
API_DOMAIN=crm-api.riccardozuliani.com
BOTTLECRM_VERSION=1.45.1

# Generated. Keep a copy somewhere safe, with the database backups.
SECRET_KEY=$(secret)
RELAY_SECRET=$(secret)
DBPASSWORD=$(secret)
POSTGRES_PASSWORD=$(secret)

# Email: BottleCRM signs you in with an emailed link, so nobody gets in until this works.
# Use an app password (Hostinger: Emails, Mailboxes, Options, Third-party app passwords), not the
# mailbox's own password. It still opens the whole mailbox, but it can be deleted on its own.
# Put it in single quotes: a bare \$ or # would cut it.
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.hostinger.com
EMAIL_PORT=465
EMAIL_USE_SSL=True
EMAIL_HOST_USER=info@riccardozuliani.com
EMAIL_HOST_PASSWORD=
DEFAULT_FROM_EMAIL=info@riccardozuliani.com

# From the CRM: Settings, Lead capture, New webhook.
LEAD_WEBHOOK_ID=
LEAD_WEBHOOK_KEY=

# From Cloudflare: Turnstile, the site's widget, secret key.
TURNSTILE_SECRET_KEY=
EOF
echo "Wrote $(pwd)/.env"
