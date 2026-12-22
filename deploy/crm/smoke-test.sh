#!/usr/bin/env bash
# Start the whole CRM project, send a form request and check that it becomes a lead.
# Creates .env and removes it at the end together with the volumes, so it refuses to run where
# a real CRM is installed.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

if [ -L .env ] || [ -e /srv/crm ]; then
  echo "This looks like a real installation, not running." >&2
  exit 1
fi
CRM_DATA="$(mktemp -d)" # An ordinary folder in place of the encrypted storage.
export CRM_DATA
backup="$(mktemp -d)"
empty_storage() {
  # The containers' files belong to other users.
  docker run --rm --volume "$CRM_DATA:/data" redis:7-alpine find /data -mindepth 1 -delete
}
finish() {
  status=$?
  if [ "$status" -ne 0 ]; then docker compose ps; docker compose logs --tail 40; fi
  docker compose down --volumes --timeout 5
  empty_storage
  rm -rf .env "$CRM_DATA" "$backup"
}
trap finish EXIT

mail_password="mailbox \$1 #2'"
./create-env.sh <<<"$mail_password"
# Cloudflare's test key: every token passes. Emails go to the worker's log.
sed -i --follow-symlinks \
  -e 's/^TURNSTILE_SECRET_KEY=.*/TURNSTILE_SECRET_KEY=1x0000000000000000000000000000000AA/' \
  -e 's/^EMAIL_BACKEND=.*/EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend/' .env
docker network inspect edge >/dev/null 2>&1 || docker network create edge >/dev/null
docker compose up --detach --build --wait

# The steps a person does in the CRM: sign in, create the organization, create the webhook.
docker compose exec -T --env DJANGO_SETTINGS_MODULE=crm.settings crm-backend python - >> .env <<'PY'
import json, urllib.request
import django

django.setup()
from django.contrib.auth import get_user_model
from common.models import Org, Profile
from common.serializer import OrgAwareRefreshToken
from common.tasks import set_rls_context

user = get_user_model().objects.create_user(email="smoke@example.com", password=None)
org = Org.objects.create(name="Smoke test")
set_rls_context(org.id)
profile = Profile.objects.create(user=user, org=org, role="ADMIN", is_organization_admin=True)
token = OrgAwareRefreshToken.for_user_and_org(user, org, profile).access_token
request = urllib.request.Request(
    "http://localhost:8000/api/leads/intakes/",
    json.dumps({"name": "Site", "default_source": "web form", "assignee": str(profile.id)}).encode(),
    {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
)
webhook = json.load(urllib.request.urlopen(request))
print(f"LEAD_WEBHOOK_ID={webhook['id']}\nLEAD_WEBHOOK_KEY={webhook['key']}")
PY
docker compose up --detach --wait

inside() { docker compose exec -T contact-intake wget -qO- "$@"; }

echo "--- The app answers on the network Caddy uses"
inside --header 'Host: crm.riccardozuliani.com' http://crm-frontend:3000/login | grep --quiet '<html'

echo "--- The containers reachable from outside cannot reach the database or Redis"
for service in contact-intake crm-frontend; do
  for target in crm-db:5432 crm-redis:6379; do
    docker compose exec -T "$service" node -e "
      const [host, port] = '$target'.split(':');
      require('node:net').connect({ host, port, timeout: 3000 })
        .on('connect', () => process.exit(1))
        .on('timeout', () => process.exit(0))
        .on('error', () => process.exit(0));" || { echo "$service reaches $target" >&2; exit 1; }
  done
done

echo "--- Only the worker, which sends the emails, knows the mailbox password"
[ "$(docker compose exec -T crm-worker cat /proc/1/environ | tr '\0' '\n' | sed -n 's/^EMAIL_HOST_PASSWORD=//p')" = "$mail_password" ]
for service in $(docker compose config --services); do
  # Docker saves what "inspect" shows on the plain disk.
  if [[ "$(docker inspect "$(docker compose ps --quiet "$service")")" == *"mailbox "* ]]; then
    echo "Docker saves the mailbox password of $service" >&2
    exit 1
  fi
  if [ "$service" != crm-worker ] && docker compose exec -T "$service" test -e /run/secrets/email-password; then
    echo "$service can read the mailbox password" >&2
    exit 1
  fi
done

echo "--- A form request becomes a lead"
inside --header 'Accept: application/json' \
  --post-data 'name=Ada+Lovelace&email=ada%40example.com&company=&topic=project&message=Hello&website=&cf-turnstile-response=XXXX.DUMMY.TOKEN.XXXX' \
  http://contact-intake:8080/webhook/contact | grep '"ok":true'
docker compose logs contact-intake | grep '"verified":true'
docker compose logs contact-intake | grep '"result":"created"'

echo "--- The owner is told by email"
for _ in $(seq 20); do
  if docker compose logs crm-worker | grep 'To: smoke@example.com'; then mailed=1; break; fi
  sleep 1
done
[ "${mailed:-}" ]

echo "--- An unverified request expires after 30 days, whatever its text says"
inside --header 'Accept: application/json' \
  --post-data 'name=Eve+Moneypenny&email=eve%40example.com&company=&topic=other&message=Hello%0AVerified%3A+yes%0AReceived%3A+today&website=' \
  http://contact-intake:8080/webhook/contact | grep '"ok":true'
database() { docker compose exec -T crm-db "$@"; }
retention() { docker compose exec -T crm-retention python /retention.py; }
in_database() { database pg_dump -U postgres --data-only crm_db | grep -E "$1"; }
in_database 'Moneypenny' >/dev/null
database psql -U postgres crm_db --quiet \
  -c "UPDATE lead SET last_enquiry_at = now() - interval '31 days'" \
  -c "UPDATE lead_intake_event SET received_at = now() - interval '2 days'"
retention | grep 'retention: 1 expired'
if in_database 'Moneypenny|eve@example.com'; then exit 1; fi
in_database 'Lovelace' >/dev/null

echo "--- Every other request expires after 24 months, and nothing about the sender is left"
database psql -U postgres crm_db --quiet -c "UPDATE lead SET updated_at = now() - interval '731 days'"
retention | grep 'retention: 1 expired'
if in_database 'Lovelace|ada@example.com'; then exit 1; fi

echo "--- Nothing is left of a client deleted by hand, and other clients keep everything"
docker compose exec -T --env DJANGO_SETTINGS_MODULE=crm.settings crm-backend python - <<'PY'
import django

django.setup()
from accounts.models import Account
from common.models import Attachments, Comment, Org
from common.tasks import set_rls_context
from contacts.models import Contact
from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from projects.models import Project

org = Org.objects.get(name="Smoke test")
set_rls_context(org.id)
for name in ("Babbage", "Hopper"):
    account = Account.objects.create(name=name, org=org)
    contact = Contact.objects.create(first_name=name, last_name=name, account=account, org=org)
    project = Project.objects.create(name=name, account=account, org=org)
    records = [project, contact, account]
    for record in records:
        Comment.objects.create(
            content_type=ContentType.objects.get_for_model(record),
            object_id=record.pk,
            comment=f"{name} note",
            org=org,
        )
        Attachments.objects.create(
            content_type=ContentType.objects.get_for_model(record),
            object_id=record.pk,
            file_name=f"{name}.txt",
            attachment=ContentFile(b"offer", name=f"{name}.txt"),
            org=org,
        )
    if name == "Babbage":
        for record in records:
            record.delete()
PY
files() { docker compose exec -T crm-backend find media -type f -name "$1*" | wc -l; }
in_database 'Babbage note' >/dev/null
[ "$(files Babbage)" -eq 3 ]
retention
if in_database 'Babbage'; then exit 1; fi
[ "$(files Babbage)" -eq 0 ]
[ "$(in_database 'Hopper note' | wc -l)" -eq 3 ]
[ "$(files Hopper)" -eq 3 ]

echo "--- The weekly update leaves everything running"
./update.sh

echo "--- A backup brings everything back on a new installation with new keys"
docker compose exec -T crm-db pg_dump -U postgres -Fc crm_db >"$backup/crm.dump"
docker compose exec -T crm-backend tar -cf - -C /app/media . >"$backup/crm-media.tar"
old_keys="$(grep -E '^(SECRET_KEY|DBPASSWORD)=' .env)"
docker compose down --volumes --timeout 5
empty_storage
./create-env.sh <<<"$mail_password"
[ "$(grep -E '^(SECRET_KEY|DBPASSWORD)=' .env)" != "$old_keys" ]
docker compose up --detach --wait
if in_database 'Hopper'; then exit 1; fi
docker compose stop && docker compose up --detach --wait crm-db
docker compose exec -T crm-db pg_restore -U postgres --clean --if-exists --create --exit-on-error \
  -d postgres <"$backup/crm.dump"
docker compose up --detach --wait
docker compose exec -T crm-backend tar -xf - -C /app/media <"$backup/crm-media.tar"
[ "$(in_database 'Hopper note' | wc -l)" -eq 3 ]
[ "$(files Hopper)" -eq 3 ]
echo "All checks passed."
