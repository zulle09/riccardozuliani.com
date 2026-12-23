"""Makes BottleCRM's invoices work as a plain list of payments, with their due dates in a calendar.

Runs all the time in BottleCRM's own image (the `crm-payments` service). Every minute it

- opens the new drafts, so that they count as due and overdue without being sent to anyone;
- applies the fields simplify.py adds to them: the number, the two dates and "Elimina questa
  fattura";
- keeps one entry per open payment in the calendar of the info@ mailbox, through Hostinger's Mail
  API (https://api.mail.hostinger.com), and removes it once the payment is made or cancelled.

The entries name no client and no amount, only the address of the invoice in the CRM.
"""

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import django

django.setup()

from common.models import Org
from common.org_time import org_timezone
from common.tasks import set_rls_context
from django.db import transaction
from django.utils import timezone
from documents.numbers import invoice_number
from invoices.models import Invoice, RecurringInvoice

API = os.environ.get("HOSTINGER_API", "https://api.mail.hostinger.com")
TOKEN = Path("/run/secrets/calendar-token").read_text(errors="replace").strip()
STATE = Path("/state/calendar.json")
CALENDAR = "Pagamenti MyCRM"
ALERT_HOUR = 9
LATE_AFTER = timedelta(days=7)
CLOSED = ["Paid", "Cancelled"]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would take the token to another address."""

    def redirect_request(self, *args):
        return None


opener = urllib.request.build_opener(NoRedirect)


def call(method, path, body=None):
    request = urllib.request.Request(
        f"{API}/api/v1{path}",
        None if body is None else json.dumps(body).encode(),
        {
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "crm-payments",
        },
        method=method,
    )
    with opener.open(request, timeout=20) as response:
        answer = response.read()
    return json.loads(answer)["data"] if answer else None


def open_invoices(org):
    return Invoice.objects.filter(org=org).exclude(status__in=CLOSED)


def name_in_italian(invoice, new):
    """BottleCRM calls an amount "Website, fixed fee" when you give it no name. Clients read it.

    A duplicate is called "Copy of ...".
    """
    if invoice.invoice_title.startswith("Copy of "):
        new["invoice_title"] = invoice.invoice_title.removeprefix("Copy of ")
    project = invoice.project.name if invoice.project else None
    if project and invoice.invoice_title == f"{project}, fixed fee"[:100]:
        name = f"{project[:86]}, prezzo fisso"
        new["invoice_title"] = name
        invoice.line_items.filter(name__startswith=f"{project}, fixed").update(
            name=name, description=name
        )


def update_invoices(org):
    """Open the drafts, apply the extra fields. Nothing here emails anyone."""
    Invoice.objects.filter(org=org, custom_fields__delete=True).delete()
    # These could email the client as soon as they create an invoice.
    RecurringInvoice.objects.filter(org=org).exclude(client_email="", auto_send=False).update(
        client_email="", auto_send=False
    )
    today = timezone.localdate()
    for pk in open_invoices(org).order_by("created_at").values_list("pk", flat=True):
        with transaction.atomic():
            # Read again under a lock: it may have been paid or cancelled meanwhile.
            invoice = open_invoices(org).select_for_update().filter(pk=pk).first()
            if invoice is None:
                continue
            new = {}
            name_in_italian(invoice, new)
            if invoice.status == "Draft" and invoice.total_amount > 0:
                new |= {"status": "Sent", "sent_at": invoice.sent_at or timezone.now()}
            # BottleCRM would remind clients by email, with a link that Access keeps closed to them.
            if invoice.client_email or invoice.reminder_enabled or invoice.public_link_enabled:
                new |= {
                    "client_email": "",
                    "reminder_enabled": False,
                    "public_link_enabled": False,
                }
            fields = invoice.custom_fields or {}
            typed = (fields.get("number") or "").strip()[:50]
            # A recurring invoice, made in crm-worker, starts without the client's letters.
            if not typed and re.fullmatch(r"F-\d{4}-\d+", invoice.invoice_number):
                typed = invoice_number(invoice)
            same = Invoice.objects.filter(org=org, invoice_number=typed)
            if typed and not same.exists():
                new["invoice_number"] = typed
            shown = {
                "number": new.get("invoice_number", invoice.invoice_number),
                "issued_on": fields.get("issued_on") or str(invoice.issue_date),
                "due_on": fields.get("due_on") or str(invoice.due_date or ""),
            }
            shown = {key: value for key, value in shown.items() if value}
            if fields | shown != fields:
                new["custom_fields"] = fields | shown
            typed = fields.get("issued_on")
            if typed and date.fromisoformat(typed) != invoice.issue_date:
                new["issue_date"] = date.fromisoformat(typed)
            typed = fields.get("due_on")
            if typed and date.fromisoformat(typed) != invoice.due_date:
                new |= {"due_date": date.fromisoformat(typed), "payment_terms": "CUSTOM"}
                if invoice.status == "Overdue" and new["due_date"] >= today:
                    new["status"] = "Partially_Paid" if invoice.amount_paid else "Sent"
            if new:
                for name, value in new.items():
                    setattr(invoice, name, value)
                invoice.save(update_fields=[*new, "updated_at"])


def wanted_entries(org):
    """{invoice and kind: [title, day, time zone]} for what the calendar should show."""
    today = timezone.localdate()
    entries = {}
    for invoice in open_invoices(org).filter(amount_due__gt=0, due_date__isnull=False):
        entries[f"{invoice.pk}/due"] = ["Pagamento in scadenza", str(invoice.due_date), org.timezone]
        if invoice.due_date < today:
            day = str(invoice.due_date + LATE_AFTER)
            entries[f"{invoice.pk}/late"] = ["Pagamento in ritardo", day, org.timezone]
    return entries


def find_calendar(known):
    """The calendar in use, even if it was renamed, or else one with the right name."""
    address = os.environ["EMAIL_HOST_USER"]
    mailbox = next(
        (box["resourceId"] for box in call("GET", "/me")["mailboxes"] if box["address"] == address),
        None,
    )
    if mailbox is None:
        raise PermissionError("The token has no access to the CRM's mailbox.")
    calendars = f"/mailboxes/{mailbox}/calendars"
    names = {
        f"{calendars}/{calendar['uuid']}": calendar["displayName"]
        for calendar in call("GET", f"{calendars}?perPage=200")
        if not calendar["readOnly"]
    }
    if known in names:
        return known
    for calendar, name in names.items():
        if name == CALENDAR:
            return calendar
    return f"{calendars}/{call('POST', calendars, {'displayName': CALENDAR})['uuid']}"


def add_entry(calendar, key, entry):
    title, day, zone = entry
    link = f"{os.environ['FRONTEND_URL']}/invoices/{key.split('/')[0]}"
    start = datetime.fromisoformat(day).replace(hour=ALERT_HOUR, tzinfo=ZoneInfo(zone))
    span = {"start": start.isoformat(), "end": (start + timedelta(minutes=15)).isoformat()}
    # The entry is already there after a lost answer, or when a backup was restored.
    for event in call("GET", f"{calendar}/events?{urllib.parse.urlencode(span)}"):
        if event["title"] == title:
            found = call("GET", f"{calendar}/events/{event['uuid']}")
            if link in (found["description"] or ""):
                return found["uuid"]
    body = span | {
        "title": title,
        "allDay": False,
        "timeZone": zone,
        "description": link,
        "reminder": {"value": 0, "unit": "minutes"},
    }
    return call("POST", f"{calendar}/events", body)["uuid"]


def connect(state):
    """Check the token, and start again if the calendar was deleted by hand."""
    calendar = find_calendar(state.get("calendar"))
    if calendar != state.get("calendar"):
        state.clear()
        state["calendar"] = calendar
    print("calendar: connected, the token works", flush=True)


def update_calendar(state, wanted):
    """Bring the calendar in line. `state` remembers the entries made: {key: [entry, event]}."""
    made = state.setdefault("entries", {})
    if {key: entry for key, (entry, _) in made.items()} == wanted:
        return
    try:
        for key, (entry, event) in list(made.items()):
            if wanted.get(key) != entry:
                try:
                    call("DELETE", f"{state['calendar']}/events/{event}")
                except urllib.error.HTTPError as error:
                    if error.code != 404:  # Already deleted by hand.
                        raise
                del made[key]
        for key, entry in wanted.items():
            if key not in made:
                made[key] = [entry, add_entry(state["calendar"], key, entry)]
        print(f"calendar: up to date, {len(made)} entries", flush=True)
    finally:
        STATE.write_text(json.dumps(state))


def main():
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    valid = re.fullmatch(r"[!-~]+", TOKEN)  # One line of plain characters, without spaces.
    if not TOKEN:
        print("calendar: no token, so due dates stay in the CRM only", flush=True)
    elif not valid:
        print("calendar: not used, the token's file must hold one token and nothing else", flush=True)
    connected = False
    while True:
        wanted = {}
        for org in Org.objects.all():
            set_rls_context(org.id)
            with org_timezone(org):
                update_invoices(org)
                wanted |= wanted_entries(org)
        pause = 60
        if valid:
            try:
                if not connected:
                    connect(state)
                    connected = True
                update_calendar(state, wanted)
            except Exception as error:
                # Whatever Hostinger answers, the list of payments keeps working. The error's own
                # text stays out of the log, because it can quote the token.
                reason = f"{type(error).__name__} {getattr(error, 'code', '')}".strip()
                print(f"calendar: {reason}, trying again in 10 minutes", flush=True)
                connected = False
                pause = 600
        time.sleep(pause)


main()
