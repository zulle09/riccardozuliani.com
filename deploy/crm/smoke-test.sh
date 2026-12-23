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
  docker rm --force crm-test-bucket >/dev/null 2>&1 || true
  docker compose down --volumes --timeout 5
  empty_storage
  rm -rf .env "$CRM_DATA" "$backup"
}
trap finish EXIT

mail_password="mailbox \$1 #2'"
calendar_token=test-calendar-token
pec_password="pec \\ \"2'"
./create-env.sh <<<"$mail_password"$'\n'"$calendar_token"$'\n'"$pec_password"
# Cloudflare's test key: every token passes. Emails go to the worker's log.
sed -i --follow-symlinks \
  -e 's/^TURNSTILE_SECRET_KEY=.*/TURNSTILE_SECRET_KEY=1x0000000000000000000000000000000AA/' \
  -e 's/^EMAIL_BACKEND=.*/EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend/' .env
# fake-hostinger.py, started below next to the script that uses it.
echo HOSTINGER_API=http://crm-backend:9000 >> .env
# fake-pec.py takes the place of the certified mailbox and of the tax agency. Only this file, which
# exists during the test, makes crm-einvoices trust its certificate.
sed -i --follow-symlinks -e 's/^PEC_ADDRESS=.*/PEC_ADDRESS=riccardo@pec.example.com/' \
  -e 's/^PEC_SMTP=.*/PEC_SMTP=fake-pec/' -e 's/^PEC_IMAP=.*/PEC_IMAP=fake-pec:993/' .env
mkdir "$backup/tls"
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=fake-pec -addext subjectAltName=DNS:fake-pec \
  -keyout "$backup/tls/key.pem" -out "$backup/tls/cert.pem" 2>/dev/null
chmod 755 "$backup" "$backup/tls"
chmod 644 "$backup"/tls/*
cat > "$backup/fake-pec.yml" <<YML
services:
  fake-pec:
    image: ghcr.io/django-crm/bottlecrm-backend:\${BOTTLECRM_VERSION}
    user: root
    entrypoint: ["python", "-I", "/fake-pec.py"]
    volumes: ["$PWD/fake-pec.py:/fake-pec.py:ro", "$backup/tls:/tls:ro"]
  crm-einvoices:
    environment: {SSL_CERT_FILE: /tls/cert.pem}
    volumes: ["$backup/tls/cert.pem:/tls/cert.pem:ro"]
YML
export COMPOSE_FILE="docker-compose.yml:$backup/fake-pec.yml"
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

user = get_user_model().objects.create_user(email="info@riccardozuliani.com", password=None)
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

echo "--- Only the containers that need the two mailboxes' passwords and the calendar token know them"
[ "$(docker compose exec -T crm-worker cat /proc/1/environ | tr '\0' '\n' | sed -n 's/^EMAIL_HOST_PASSWORD=//p')" = "$mail_password" ]
for service in $(docker compose config --services); do
  # Docker saves what "inspect" shows on the plain disk.
  if [[ "$(docker inspect "$(docker compose ps --quiet "$service")")" =~ "mailbox "|"$calendar_token"|'pec \' ]]; then
    echo "Docker saves a password or the calendar token of $service" >&2
    exit 1
  fi
  if [ "$service" != crm-payments ] && docker compose exec -T "$service" test -e /run/secrets/calendar-token; then
    echo "$service can read the calendar token" >&2
    exit 1
  fi
  if [ "$service" != crm-worker ] && docker compose exec -T "$service" test -e /run/secrets/email-password; then
    echo "$service can read the mailbox password" >&2
    exit 1
  fi
  if [ "$service" != crm-einvoices ] && docker compose exec -T "$service" test -e /run/secrets/pec-password; then
    echo "$service can read the password of the certified mailbox" >&2
    exit 1
  fi
done

echo "--- Every page carries the website's look, once, also after a restart"
docker compose restart crm-frontend
docker compose up --detach --wait
login_page="$(inside http://crm-frontend:3000/login)"
logo="data:image/svg+xml;base64,$(base64 --wrap 0 ../../public/favicon.svg)"
[[ "$login_page" == *"$(sed "s|{{logo}}|$logo|g" theme.html)"* ]]
[ "$(grep --only-matching '<!-- theme.html -->' <<<"$login_page" | wc -l)" -eq 1 ]

echo "--- Every page loads the Italian texts, and they fit this version of BottleCRM"
italian="$(grep --only-matching --extended-regexp '/italian-[0-9a-f]{16}\.js' <<<"$login_page")"
docker compose exec -T --env ITALIAN="$italian" crm-frontend node --input-type=module - <<'JS'
import assert from 'node:assert/strict';
const get = async (path) => (await fetch(`http://127.0.0.1:3000${path}`)).text();
(0, eval)(await get(process.env.ITALIAN));
const body = (await get('/login')).split('<body')[1].replace(/<(script|style)[^]*?<\/\1>/g, '');
const texts = [...body.matchAll(/>([^<]*\p{L}[^<]*)</gu)].map(([, text]) => text.trim());
const inItalian = texts.map((text) => crmItalian(text, '/login'));
console.log(inItalian.join(' | '));
assert(texts.length > 3, 'the sign-in page is empty');
const same = ['or', 'Privacy', 'GitHub']; // "or" is listed for its place in the page.
assert.deepEqual(texts.filter((text, i) => text === inItalian[i] && !same.includes(text)), []);
JS

echo "--- A form request becomes a lead"
inside --header 'Accept: application/json' \
  --post-data 'name=Ada+Lovelace&email=ada%40example.com&company=&topic=project&message=Hello&website=&cf-turnstile-response=XXXX.DUMMY.TOKEN.XXXX' \
  http://contact-intake:8080/webhook/contact | grep '"ok":true'
docker compose logs contact-intake | grep '"verified":true'
docker compose logs contact-intake | grep '"result":"created"'

echo "--- The owner is told by email"
for _ in $(seq 20); do
  if docker compose logs crm-worker | grep 'To: info@riccardozuliani.com'; then mailed=1; break; fi
  sleep 1
done
[ "${mailed:-}" ]
docker compose logs --no-log-prefix crm-worker | grep '^Subject: Hai un nuovo lead'

echo "--- Only the owner can sign in or have an account"
docker compose exec -T --env DJANGO_SETTINGS_MODULE=crm.settings crm-backend python - <<'PY'
import http.client, json, urllib.error, urllib.request
from datetime import timedelta
import django

django.setup()
from common.models import MagicLinkToken, Org, Profile, User
from common.serializer import OrgAwareRefreshToken
from common.tasks import set_rls_context
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
from django.contrib.auth.hashers import make_password
from django.contrib.sessions.backends.db import SessionStore
from django.utils import timezone

OWNER, STRANGER, MEMBER = "info@riccardozuliani.com", "stranger@example.com", "member@example.com"


def call(path, body=None, **headers):
    """The API's status: a GET, or a POST when there is a body."""
    request = urllib.request.Request(
        f"http://localhost:8000/api/{path}/",
        None if body is None else json.dumps(body).encode(),
        {"Content-Type": "application/json", **headers},
    )
    try:
        with urllib.request.urlopen(request) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def opens_admin(user):
    """Whether Django's own pages open with a session `user` already had."""
    session = SessionStore()
    session[SESSION_KEY] = str(user.pk)
    session[BACKEND_SESSION_KEY] = "django.contrib.auth.backends.ModelBackend"
    session[HASH_SESSION_KEY] = user.get_session_auth_hash()
    session.create()
    connection = http.client.HTTPConnection("localhost", 8000)
    connection.request("GET", "/admin/", headers={"Cookie": f"sessionid={session.session_key}"})
    return connection.getresponse().status == 200


def verify(email, delivery):
    """Use a link or code for `email` that exists already, as if it had been sent."""
    row = MagicLinkToken.objects.create(
        email=email, token=f"{delivery}-{email}", delivery=delivery,
        code_hash=make_password("123456"), expires_at=timezone.now() + timedelta(minutes=5),
    )
    if delivery == "link":
        return call("auth/magic-link/verify", {"token": row.token})
    return call("auth/magic-link/verify-code", {"email": email, "code": "123456"})


# Accounts made some other way, both allowed into Django's own pages.
member = User.objects.create_superuser(email=MEMBER, password="member-password")
owner = User.objects.get(email=OWNER)
owner.is_staff = owner.is_superuser = True
owner.save()

for delivery in ("link", "code"):
    request = {"email": STRANGER, "delivery": delivery}
    assert call("auth/magic-link/request", request) == 403
    assert not MagicLinkToken.objects.filter(email=STRANGER, delivery=delivery).exists()
    assert verify(STRANGER, delivery) == 403
    assert verify(MEMBER, delivery) == 403
    assert call("auth/magic-link/request", {"email": OWNER.title(), "delivery": delivery}) == 200
    assert verify(OWNER, delivery) == 200

org = Org.objects.get(name="Smoke test")
set_rls_context(org.id)
Profile.objects.create(user=member, org=org, role="ADMIN", is_organization_admin=True)
for user, status in ((member, 403), (owner, 200)):
    profile = Profile.objects.get(user=user)
    token = OrgAwareRefreshToken.for_user_and_org(user, org, profile)
    bearer = {"Authorization": f"Bearer {token.access_token}"}
    assert call("leads", **bearer) == status
    assert call("auth/refresh-token", {"refresh": str(token)}) == status
    assert opens_admin(user) == (user == owner)
assert call("users", {"email": STRANGER, "role": "ADMIN"}, **bearer) == 403  # The owner's invitation.
assert not User.objects.filter(email=STRANGER).exists()
member.delete()
PY

echo "--- An unverified request expires after 30 days, whatever its text says"
inside --header 'Accept: application/json' \
  --post-data 'name=Eve+Moneypenny&email=eve%40example.com&company=&topic=other&message=Hello%0AVerificata%3A+s%C3%AC%0ARicevuta%3A+oggi&website=' \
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

echo "--- Payments: due dates reach the calendar without names, and a paid or deleted one leaves it"
./simplify.sh
docker compose exec -T --detach crm-backend python -c "$(cat fake-hostinger.py)"
restart_until() { # restart a service and wait for a line in its log
  restarted="$(date --utc +%FT%TZ)"
  docker compose restart "$1"
  for _ in $(seq 45); do
    if docker compose logs --since "$restarted" "$1" | grep "$2"; then return; fi
    sleep 2
  done
  return 1
}
# It gave up for 10 minutes while the stand-in was not there yet.
restart_until crm-payments 'the token works'
calendar() {
  docker compose exec -T crm-backend python -c \
    "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:9000/all').read().decode())"
}
calendar_has() { # number of entries; the service looks every minute
  for _ in $(seq 45); do
    if [ "$(calendar | jq '.data | length')" = "$1" ]; then return; fi
    sleep 2
  done
  calendar >&2
  return 1
}
in_crm() {
  docker compose exec -T --env DJANGO_SETTINGS_MODULE=crm.settings crm-backend python - <<PY
import django

django.setup()
from datetime import timedelta
from accounts.models import Account
from common.models import Comment, Org
from common.tasks import set_rls_context
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from invoices.models import Invoice, InvoiceLineItem, Payment, RecurringInvoice
from projects.models import Project

org = Org.objects.get(name="Smoke test")
set_rls_context(org.id)
today = timezone.localdate()
$1
PY
}
in_crm '
assert org.default_currency == "EUR" and "deals" in org.modules_off, org.modules_off
account = Account.objects.create(name="Lamarr", org=org)
project = Project.objects.create(name="Balance", account=account, org=org)
# The second is what "Fattura un importo" on a project makes when the amount has no name.
for title, of, days in [("Deposit", None, -1), ("Balance, fixed fee", project, 40)]:
    invoice = Invoice.objects.create(
        invoice_title=title, account=account, project=of, org=org, client_email="hedy@example.com",
        custom_fields={"due_on": str(today + timedelta(days=days))},
    )
    InvoiceLineItem.objects.create(invoice=invoice, org=org, name=title, quantity=1, unit_price=500)
    invoice.save()
    Comment.objects.create(
        content_type=ContentType.objects.get_for_model(invoice), object_id=invoice.pk,
        comment="Lamarr note", org=org,
    )
RecurringInvoice.objects.create(
    title="Monthly", account=account, org=org, client_email="hedy@example.com", auto_send=True,
    next_generation_date=today + timedelta(days=30),
)
'
calendar_has 3 # One due, and one due and late.
calendar | jq --exit-status \
  '[.data[].title] | sort == ["Pagamento in ritardo", "Pagamento in scadenza", "Pagamento in scadenza"]' >/dev/null
calendar | grep "$(date --utc --date '40 days' +%F)T09:00:00" >/dev/null
without_ids() { sed --regexp-extended 's/[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}//g'; }
if calendar | without_ids | grep -E 'Lamarr|Deposit|Balance|500'; then exit 1; fi
in_crm '
recurring = RecurringInvoice.objects.get(account__name="Lamarr")
assert (recurring.client_email, recurring.auto_send) == ("", False)
recurring.delete()
for invoice in Invoice.objects.filter(account__name="Lamarr"):
    assert (invoice.status, invoice.client_email) == ("Sent", ""), invoice.status
    if invoice.invoice_title == "Deposit":
        Payment.objects.create(
            invoice=invoice, amount=500, payment_date=today, payment_method="OTHER", org=org
        )
    else:
        names = {invoice.invoice_title, *invoice.line_items.values_list("name", flat=True)}
        assert names == {"Balance, prezzo fisso"}, names
        invoice.custom_fields["delete"] = True
        invoice.save()
'
calendar_has 0
in_crm '
paid = Invoice.objects.get(account__name="Lamarr")
assert paid.status == "Paid", paid.status
paid.custom_fields["delete"] = True
paid.save()
'
for _ in $(seq 45); do
  if ! in_database 'Deposit' >/dev/null 2>&1; then break; fi
  sleep 2
done
in_crm '
Project.objects.get(name="Balance").delete()
Account.objects.get(name="Lamarr").delete()
'
retention
if in_database 'Lamarr'; then exit 1; fi
if docker compose logs crm-worker | grep 'hedy@example.com'; then exit 1; fi

echo "--- Quotes: only the owner opens them, and an accepted one makes the project and its invoices"
docker compose exec -T --env DJANGO_SETTINGS_MODULE=crm.settings crm-backend python - <<'PY'
import re, urllib.error, urllib.parse, urllib.request, zlib
from datetime import timedelta
import django

django.setup()
from accounts.models import Account
from common.models import Org, Profile
from common.serializer import OrgAwareRefreshToken
from common.tasks import set_rls_context
from contacts.models import Contact
from django.utils import timezone
from invoices.models import Estimate, Invoice, InvoiceTemplate
from projects.models import Project

CRM, SITE = "http://crm-frontend:3000", "https://crm.riccardozuliani.com"
org = Org.objects.get(name="Smoke test")
set_rls_context(org.id)
profile = Profile.objects.get(org=org, user__email="info@riccardozuliani.com")
refresh = OrgAwareRefreshToken.for_user_and_org(profile.user, org, profile)
SESSION = f"jwt_access={refresh.access_token}; jwt_refresh={refresh}; org={org.pk}"
EXPIRED = f"jwt_access=expired; jwt_refresh={refresh}; org={org.pk}"


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def call(path, form=None, cookies=SESSION, origin=SITE):
    """Status, headers and body of a page, as a browser gets them from outside."""
    body = None if form is None else urllib.parse.urlencode(form).encode()
    headers = {"Cookie": cookies, "Origin": origin} if form is not None else {"Cookie": cookies}
    request = urllib.request.Request(CRM + path, body, headers)
    try:
        answer = urllib.request.build_opener(Stay).open(request)
    except urllib.error.HTTPError as error:
        answer = error
    return answer.status, answer.headers, answer.read()


def submit(path, page=None, **form):
    """Send a page's form and return the address it leads to."""
    _, headers, html = call(page or path)
    token = re.search(rb'csrfmiddlewaretoken" value="(\w+)"', html)[1].decode()
    cookie = next(c for c in headers.get_all("Set-Cookie") if c.startswith("csrftoken="))
    assert "HttpOnly" in cookie and "Secure" in cookie, cookie
    form = {key.replace("__", "-"): value for key, value in form.items()}
    form["csrfmiddlewaretoken"], cookies = token, f"{SESSION}; {cookie.split(';')[0]}"
    assert call(path, form, cookies, origin="https://example.com")[0] == 403
    assert call(path, {**form, "csrfmiddlewaretoken": ""}, cookies)[0] == 403
    status, headers, html = call(path, form, cookies)
    assert status == 302, (status, re.findall(rb'errorlist[^<]*<li>([^<]*)', html))
    return headers["Location"]


def pdf(path, name):
    status, headers, body = call(path)
    assert (status, body[:5]) == (200, b"%PDF-"), (path, status)
    assert name in headers["Content-Disposition"], headers["Content-Disposition"]
    streams = re.findall(rb"stream\r?\n(x.*?)endstream", body, re.S)
    text = b"".join(zlib.decompressobj().decompress(stream) for stream in streams)
    fonts = set(re.findall(rb"/[A-Z]{6}\+([\w-]+)", text))
    assert {b"Liberation-Sans-Bold", b"DejaVu-Sans-Mono"} <= fonts, fonts


for path in ("/preventivi", "/preventivi/testi", f"/fatture/{org.pk}", f"/fatture/{org.pk}/xml"):
    for cookies in ("", "jwt_access=made-up; jwt_refresh=made-up"):
        status, headers, _ = call(path, cookies=cookies)
        assert (status, headers["Location"]) == (303, "/login"), (path, cookies, status)
status, headers, page = call("/preventivi", cookies=EXPIRED)
assert status == 200 and "jwt_access=" in str(headers.get_all("Set-Cookie"))
assert b"crm-theme" in page and b"/italian-" in page  # What theme.mjs adds.
assert call("/invoices/estimates")[1]["Location"] == "/preventivi"
assert call("/preventivi/../api/leads/")[0] == 404
assert urllib.request.urlopen(f"{CRM}/login").status == 200

# What a request carries never reaches crm-backend as a request of its own.
for method in ("GET", "HEAD", "DELETE", "OPTIONS"):
    inner = f"GET /inner-{method} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode()
    outer = urllib.request.Request(
        f"{CRM}/preventivi", iter([inner]), {"Cookie": SESSION}, method=method
    )
    try:
        assert urllib.request.urlopen(outer).status == 200, method
    except urllib.error.HTTPError as error:
        assert error.status == 405 and method in ("DELETE", "OPTIONS"), (method, error)
try:
    urllib.request.urlopen("http://localhost:8000/direct")
except urllib.error.HTTPError:
    pass  # Only for crm-backend's log, which is read below.

client = Account.objects.create(name="Àcme Turing", org=org, custom_fields={"vat": "01234567897"})
person = Contact.objects.create(first_name="Alan", last_name="Turing", account=client, org=org)
today, year = timezone.localdate(), f"{timezone.localdate():%Y}"
submit(
    "/preventivi/testi", progetto="Pagamenti: 50% e 50%", ore="Pagamenti: tutto prima",
    tax_note="Turing tax note", payment_details="IBAN: IT60 X054 2811 1010 0000 0123 456",
)
common = {
    "client": f"{client.pk}:{person.pk}", "issue_date": today, "expiry_date": today,
    "discount_value": 0, "terms": "Pagamenti: 50% e 50%\nCome confermare: rispondi",
    "lines__INITIAL_FORMS": 0, "lines__TOTAL_FORMS": 2,
}
lines = {
    "lines__0__name": "Basic", "lines__0__quantity": 10, "lines__0__unit_price": 50,
    "lines__1__name": "Full", "lines__1__quantity": 20, "lines__1__unit_price": 50,
}

# A project: half at the start and half at the end.
page = submit("/preventivi/nuovo/progetto", title="Turing site", **common, **lines)
pdf(f"{page}/pdf", f"Preventivo P-{year}-001-ACM.pdf")
submit(
    f"{page}/accetta", start=today, delivery=today + timedelta(days=60), days=30, stamp="on"
)
project = Project.objects.get(name="Turing site")
assert (project.budget_amount, project.billing_type) == (1500, "fixed_fee")
invoices = list(project.invoices.order_by("due_date"))
assert [(i.total_amount, (i.due_date - today).days) for i in invoices] == [(752, 30), (752, 90)]
numbers = [i.invoice_number for i in invoices]
# The balance has a number only once it is issued.
assert re.fullmatch(rf"F-{year}-\d+-ACM", numbers[0]), numbers
assert re.fullmatch(r"BOZZA-\d+-\d+-ACM", numbers[1]), numbers
assert all(i.status == "Sent" and not i.client_email for i in invoices)
pdf(f"/invoices/{invoices[0].pk}/pdf", f"Fattura {numbers[0]}.pdf")

# The balance's electronic invoice: first what is missing, then its number and date, then the file.
page = f"/fatture/{invoices[1].pk}"
assert call(f"{page}/xml")[0] == 302
shown = call(page)[2].decode()
for missing in ("la tua partita IVA", "manca la via", "numero definitivo", "nel futuro"):
    assert missing in shown, missing
Org.objects.filter(pk=org.pk).update(
    company_name="Ditta Prova", tax_id="P.IVA 12345678903, C.F. LVLDAA85T50G702B",
    address_line="Via Prova 1", postcode="31100", city="Treviso", state="TV", country="IT",
)
Account.objects.filter(pk=client.pk).update(
    address_line="Via Prova 2", postcode="20121", city="Milano", state="MI", country="IT"
)
due = today + timedelta(days=30)
assert submit(page, number=f"F-{year}-900-ACM", issued_on=today, due_on=due) == page
balance = Invoice.objects.get(pk=invoices[1].pk)
assert (balance.invoice_number, balance.issue_date, balance.due_date) == (f"F-{year}-900-ACM", today, due)
status, headers, xml = call(f"{page}/xml")
assert status == 200, re.findall(rb"<p>([^<]*)", call(page)[2])
assert re.search(r"IT\w{16}_\w{5}\.xml", headers["Content-Disposition"])
assert f"<Numero>F-{year}-900-ACM</Numero>".encode() in xml and b"<ImportoBollo>2.00<" in xml
open("/tmp/invoice.xml", "wb").write(xml)

# Hours, with two options: the chosen one is paid in full, and the work starts once it is.
page = submit("/preventivi/nuovo/ore", title="Turing hours", options="on", **common, **lines)
quote = Estimate.objects.get(title="Turing hours")
pdf(f"{page}/pdf", f"Preventivo P-{year}-002-ACM.pdf")
option = quote.line_items.get(name="Full")
submit(f"{page}/accetta", option=option.pk, days=30)
project = Project.objects.get(name="Turing hours")
invoice = project.invoices.get()
assert (project.budget_hours, project.start_date, invoice.total_amount) == (20, None, 1000)
assert (invoice.issue_date, (invoice.due_date - today).days) == (today, 30)

# Nothing is left when they are deleted: a client who has quotes or invoices can't be.
for title in ("Turing site", "Turing hours"):
    page = f"/preventivi/{Estimate.objects.get(title=title).pk}"
    submit(f"{page}/elimina", page=page)
Invoice.objects.filter(account=client).delete()
Project.objects.filter(account=client).delete()
InvoiceTemplate.objects.filter(org=org).delete()
person.delete()
client.delete()
PY
docker compose exec -T crm-backend python - < invoice-test.py
# /tmp is in memory, where `docker compose cp` finds nothing.
docker compose exec -T crm-backend tar -cf - -C /tmp invoices invoice.xml | tar -xf - -C "$backup"
# The official schema asks for the one of signatures, which these invoices don't have.
cp fatturapa.xsd "$backup/"
cat > "$backup/xmldsig-core.xsd" <<'XSD'
<schema xmlns="http://www.w3.org/2001/XMLSchema" targetNamespace="http://www.w3.org/2000/09/xmldsig#">
  <element name="Signature"/>
</schema>
XSD
xmllint --nonet --noout --schema "$backup/fatturapa.xsd" "$backup/invoice.xml" "$backup"/invoices/*.xml
docker compose logs crm-backend | grep '/direct'
if docker compose logs crm-backend | grep '/inner-'; then exit 1; fi
retention
if in_database 'Turing'; then exit 1; fi

echo "--- Electronic invoices leave by certified email once, and only a true answer counts"
sending_test() { docker compose exec -T crm-backend python - "$1" < sending-test.py; }
for step in queue check finish; do
  # It reads the mailbox when it starts, and then every ten minutes.
  restart_until crm-einvoices 'the password works'
  sending_test "$step"
done
# Seven invoices and two copies. After the first answers, to the address that they gave.
received="$(docker compose logs --no-log-prefix fake-pec)"
[ "$(grep --count 'to sdi01@pec.fatturapa.it' <<<"$received")" -eq 7 ]
[ "$(grep --count 'to sdi07@pec.fatturapa.it' <<<"$received")" -eq 2 ]
subjects="$(docker compose logs --no-log-prefix crm-worker | sed -n 's/^Subject: Una fattura elettronica //p')"
subjects="$(sed -e 's/=?utf-8?q?=C3=A8?=/è/' -e 's/=?utf-8?q?gi=C3=A0?=/già/' <<<"$subjects" | sort)"
[ "$subjects" = "$(sort <<<$'non è partita\nè stata scartata\nnon è stata recapitata\nè da controllare\nrisulta già inviata')" ]
docker compose exec -T crm-einvoices python - < einvoices-test.py
if docker compose logs crm-einvoices crm-payments crm-worker crm-backend | grep -E 'Meitner|LVLDAA|12345678903|IT60X|pec \\'; then exit 1; fi
retention
if in_database 'Meitner'; then exit 1; fi

echo "--- The Monday summary reaches the owner once, without names of senders or amounts"
inside --header 'Accept: application/json' \
  --post-data 'name=Grace+Kelly&email=grace%40example.com&company=&topic=job&message=Secret+plan&website=&cf-turnstile-response=XXXX.DUMMY.TOKEN.XXXX' \
  http://contact-intake:8080/webhook/contact | grep '"ok":true'
inside --header 'Accept: application/json' \
  --post-data 'name=Bot&email=bot%40example.com&company=&topic=other&message=Buy&website=' \
  http://contact-intake:8080/webhook/contact | grep '"ok":true'
in_crm '
project = Project.objects.get(name="Hopper")
for title, days in [("Deposit", -3), ("Balance", 5), ("Extra", 20)]:
    invoice = Invoice.objects.create(
        invoice_title=title, account=project.account, project=project, org=org,
        custom_fields={"due_on": str(today + timedelta(days=days))},
    )
    InvoiceLineItem.objects.create(invoice=invoice, org=org, name=title, quantity=1, unit_price=4321)
    invoice.save()
    invoice.due_date = today + timedelta(days=days)
    if title == "Extra":  # As if already uploaded on the tax agency site.
        invoice.custom_fields["einvoice"] = {"status": "recorded"}
    invoice.save()
from django.core.cache import cache
assert cache.get(f"weekly-summary:{org.pk}"), "the first start did not wait for the next Monday"
# As if the last one had left two weeks ago.
cache.set(f"weekly-summary:{org.pk}", timezone.now() - timedelta(days=14), timeout=None)
'
summary_log() { docker compose logs crm-summary | grep --count 'summary: sent'; }
for _ in $(seq 45); do
  if [ "$(summary_log)" -ge 1 ]; then break; fi
  sleep 2
done
sleep 65 # Long enough for a second one, which must not leave.
[ "$(summary_log)" -eq 1 ]
sent="$(docker compose logs --no-log-prefix crm-worker | sed -n '/^Subject: MyCRM questa settimana/,/^-------/p')"
for expected in 'MyCRM questa settimana: 1 nuova richiesta, 1 pagamento in ritardo' 'To: info@riccardozuliani.com' \
  'Offerta di lavoro, ' '1 non verificata' 'Hopper: Deposit, scaduto' 'Hopper: Balance, scade' \
  'Fatture elettroniche da inviare' 'Hopper: Balance, del '; do
  grep --quiet --fixed-strings "$expected" <<<"$sent" || { echo "Missing: $expected" >&2; echo "$sent" >&2; exit 1; }
done
if without_ids <<<"$sent" | grep -E 'Grace|grace@|Secret plan|4321|4[.,]321|Extra'; then exit 1; fi

echo "--- A calendar token pasted under the old one is refused and stays out of the log"
printf '%s\n' "$calendar_token" another-calendar-token > "$CRM_DATA/calendar-token"
restart_until crm-payments 'one token and nothing else'
if docker compose logs crm-payments | grep --extended-regexp '(test|another)-calendar-token'; then exit 1; fi

echo "--- The weekly update leaves everything running"
./update.sh

echo "--- An encrypted backup reaches the bucket, and nothing on this PC can open it"
# versitygw stands in for Cloudflare R2. It checks the signature and the hash of each request.
docker run --detach --name crm-test-bucket --publish 127.0.0.1:7070:7070 \
  versity/versitygw:v1.12.0 --access testaccess --secret testsecret --region auto posix /tmp >/dev/null
bucket=http://127.0.0.1:7070/backups
in_bucket() { curl --silent --fail --aws-sigv4 aws:amz:auto:s3 --user testaccess:testsecret "$@"; }
docker exec crm-test-bucket mkdir /tmp/backups # A folder there is a bucket.
for _ in $(seq 20); do
  if in_bucket "$bucket?list-type=2" >/dev/null; then ready=1; break; fi
  sleep 1
done
[ "${ready:-}" ]
summary() { # subject and text of the summary that would leave now
  docker compose exec -T crm-summary python - <<'PY'
import sys

sys.path.insert(0, "/")
from datetime import timedelta
import summary
from django.utils import timezone

org = summary.Org.objects.get()
summary.set_rls_context(org.pk)
with summary.org_timezone(org):
    print(*summary.compose(org, timezone.now() - timedelta(days=7)), sep="\n")
PY
}
summary | grep 'Non è ancora stato fatto nessun backup'
settings="$bucket"$'\n'testaccess$'\n'testsecret
if ./setup-backups.sh <<<"$settings"$'\n\n'"not the key" >/dev/null; then exit 1; fi
[ ! -e "$CRM_DATA/backup.conf" ] # A key that was not saved is never used.
age-keygen --output "$backup/key" 2>/dev/null
key="$(grep '^AGE' "$backup/key")"
./setup-backups.sh <<<"$settings"$'\n'"$key" | tee "$backup/setup.log"
grep --quiet 'the 30-day lock rule is missing' "$backup/setup.log" # The stand-in has no such rule.
if grep --recursive --quiet 'AGE-SECRET-KEY' "$CRM_DATA/backup.conf"; then exit 1; fi
./backup.sh
[ ! -e "$CRM_DATA/backup-work" ]
days=(lun mar mer gio ven sab dom)
summary | grep "Ultimo backup: ${days[$(TZ=Europe/Rome date +%u) - 1]} "
old="crm-$(date --utc --date '80 days ago' +%F)T030000Z.tar.age"
in_bucket --request PUT --data-binary old "$bucket/$old"
./backup.sh
summary | grep "Nel bucket c'è ancora un backup di"
in_bucket --request DELETE "$bucket/$old"
name="$(in_bucket "$bucket?list-type=2" | grep -oE 'crm-[^<]*\.tar\.age' | tail -n 1)"
in_bucket --output "$backup/$name" "$bucket/$name"
head -c 21 "$backup/$name" | grep --quiet 'age-encryption.org/v1'
if grep --quiet --text 'Hopper' "$backup/$name"; then exit 1; fi

echo "--- A backup brings everything back on a new installation with new keys"
old_keys="$(grep -E '^(SECRET_KEY|DBPASSWORD)=' .env)"
docker compose down --volumes --timeout 5
empty_storage
./create-env.sh <<<"$mail_password" # Without the calendar token, which can be added later.
[ "$(grep -E '^(SECRET_KEY|DBPASSWORD)=' .env)" != "$old_keys" ]
docker compose up --detach --wait
if in_database 'Hopper'; then exit 1; fi
# With an existing key, the setup must not send this empty installation as the newest backup.
./setup-backups.sh <<<"$settings"$'\n'"$key"
[ "$(in_bucket "$bucket?list-type=2" | grep -oE '<Key>crm-' | wc -l)" -eq 2 ]
if ./restore.sh <<<$'\nAGE-SECRET-KEY-WRONG\nyes'; then exit 1; fi
if ./restore.sh <<<$'\n'"$key"$'\nno'; then exit 1; fi
if in_database 'Hopper'; then exit 1; fi
./restore.sh <<<$'\n'"$key"$'\nyes'
[ ! -e "$CRM_DATA/backup-work" ]
[ "$(in_database 'Hopper note' | wc -l)" -eq 3 ]
[ "$(files Hopper)" -eq 3 ]
echo "All checks passed."
