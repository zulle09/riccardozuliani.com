"""Sends the CRM's weekly summary: new requests, active projects, payments due or late, electronic
invoices to send, last backup.

Runs all the time in BottleCRM's own image (the `crm-summary` service) and writes on Monday
morning, or as soon as the CRM is on again after that. The email goes only to
OWNER_EMAIL. `crm-worker` sends it, so this container does not get the mailbox password.

The email stays in the mailbox after the CRM deletes a request, so it names projects and payments
as you called them, but no sender, contact, message or amount.
"""

import os
import time
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

import django

django.setup()

from common.links import frontend_url
from common.models import Org
from common.org_time import org_timezone
from common.tasks import set_rls_context
from django.core.cache import cache
from django.db.models.functions import Coalesce
from django.utils import timezone, translation
from django.utils.dateformat import format as format_date
from documents.numbers import DRAFT
from documents.sending import QUEUED, SENDING, SENT, UNCLEAR, is_issued, state
from invoices.models import Invoice
from leads.models import Lead
from leads.tasks import send_email
from projects.models import Project

translation.activate("it")  # For the names of days and months.

SEND_HOUR = 7
WEEK = timedelta(days=7)
# All set by contact-intake, and retention.py looks for the last two as well.
TOPICS = {"Nuovo progetto", "Offerta di lavoro", "Altro"}
UNVERIFIED_PREFIX = "[Non verificata] "
VERIFIED_LINE = r"\nVerificata: sì\nRicevuta: [^\n]*$"
# einvoices.py gives up waiting after three days: later than this, it isn't running.
NO_ANSWER = timedelta(days=4)
BACKUPS = Path("/backups")  # backup.sh writes two dates here.
BACKUP_LATE = timedelta(hours=36)
# The bucket deletes backups after 60 days, and the privacy notice promises 90.
BACKUP_TOO_OLD = timedelta(days=70)


def day(value):
    """gio 24 dic"""
    return format_date(value, "D j M").lower()


def requests_section(org, since):
    """New requests, and new messages from people who had already written."""
    leads = (
        Lead.objects.filter(org=org)
        .annotate(received=Coalesce("last_enquiry_at", "created_at"))
        .filter(received__gte=since)
        .order_by("received")
    )
    # A lead that started unverified keeps its title when a verified request joins it.
    has_verified = set(
        leads.filter(interactions__body__regex=VERIFIED_LINE).values_list("pk", flat=True)
    )
    lines = []
    unverified = 0
    for lead in leads:
        title = lead.title or ""
        if title.startswith(UNVERIFIED_PREFIX) and lead.pk not in has_verified:
            unverified += 1
            continue
        title = title.removeprefix(UNVERIFIED_PREFIX)
        # You may have given it another title, such as the sender's name.
        from_site = lead.external_source.startswith("intake:")
        topic = title if title in TOPICS else "Dal sito" if from_site else "Aggiunta a mano"
        received = day(timezone.localtime(lead.received))
        lines.append((f"{topic}, {received}", f"/leads/{lead.pk}"))
    count = len(lines)
    if unverified:
        kind = "non verificata" if unverified == 1 else "non verificate"
        lines.append((f"{unverified} {kind}, spesso spam", "/leads"))
    return count, lines


def projects_section(org):
    projects = Project.objects.filter(org=org, status="active").order_by("due_date", "name")
    return [
        (
            project.name + (f", scadenza {day(project.due_date)}" if project.due_date else ""),
            f"/projects/{project.pk}",
        )
        for project in projects
    ]


def title_of(invoice):
    name = invoice.invoice_title
    if invoice.project and invoice.project.name not in name:
        name = f"{invoice.project.name}: {name}"
    return name


def payments_sections(org):
    """(late, due within a week)"""
    today = timezone.localdate()
    late, due = [], []
    invoices = (
        Invoice.objects.filter(org=org, amount_due__gt=0, due_date__lte=today + WEEK)
        .exclude(status__in=["Paid", "Cancelled"])
        .select_related("project")
        .order_by("due_date")
    )
    for invoice in invoices:
        is_late = invoice.due_date < today
        line = f"{title_of(invoice)}, {'scaduto' if is_late else 'scade'} {day(invoice.due_date)}"
        (late if is_late else due).append((line, f"/invoices/{invoice.pk}"))
    return late, due


def unsent_section(org):
    """Invoices that the tax agency doesn't have, or may not have."""
    invoices = (
        Invoice.objects.filter(org=org, issue_date__lte=timezone.localdate())
        .exclude(invoice_number__startswith=DRAFT)
        .exclude(status="Cancelled")
        .select_related("project")
        .order_by("issue_date")
    )
    problems = {UNCLEAR: "da controllare", QUEUED: "non ancora partita", SENDING: "non ancora partita"}
    lines = []
    for invoice in invoices:
        now = state(invoice)
        problem = problems.get(now.get("status"), "")
        if now.get("status") == SENT and timezone.now() - datetime.fromisoformat(now["at"]) > NO_ANSWER:
            problem = "senza risposta"
        if problem or not is_issued(invoice):
            line = f"{title_of(invoice)}, del {day(invoice.issue_date)}"
            lines.append((f"{line}, {problem}" if problem else line, f"/fatture/{invoice.pk}"))
    return lines


def backup_line():
    """(whether backups work, sentence)"""
    try:
        last = datetime.fromisoformat((BACKUPS / "last").read_text().strip())
        oldest = date.fromisoformat((BACKUPS / "oldest").read_text().strip())
    except (OSError, ValueError):
        return False, "Non è ancora stato fatto nessun backup."
    when = timezone.localtime(last)
    if timezone.now() - last > BACKUP_LATE:
        return False, f"L'ultimo backup è di {day(when)}. Il backup notturno non funziona."
    if timezone.localdate() - oldest > BACKUP_TOO_OLD:
        return False, (
            f"Nel bucket c'è ancora un backup di {format_date(oldest, 'l j F Y').lower()}. La regola "
            "che li elimina dopo 60 giorni manca o non funziona: controllala su Cloudflare."
        )
    return True, f"Ultimo backup: {day(when)} alle {when:%H:%M}."


def compose(org, since):
    """(subject, plain text, HTML)"""
    new, requests = requests_section(org, since)
    late, due = payments_sections(org)
    unsent = unsent_section(org)
    backed_up, backup = backup_line()
    sections = [
        ("Nuove richieste", requests, "Nessuna."),
        ("Pagamenti in ritardo", late, "Nessuno."),
        ("Pagamenti in scadenza nei prossimi 7 giorni", due, "Nessuno."),
        ("Fatture elettroniche da inviare", unsent, "Nessuna."),
        ("Progetti attivi", projects_section(org), "Nessuno."),
    ]
    counts = [f"{new} {'nuova richiesta' if new == 1 else 'nuove richieste'}"]
    if late:
        counts.append(f"{len(late)} {'pagamento' if len(late) == 1 else 'pagamenti'} in ritardo")
    if unsent:
        kind = "fattura" if len(unsent) == 1 else "fatture"
        counts.append(f"{len(unsent)} {kind} da inviare")
    if not backed_up:
        counts.append("controlla il backup")
    subject = f"MyCRM questa settimana: {', '.join(counts)}"

    text, html = [], []
    for title, lines, none in sections:
        text += [title, *(f"- {line}\n  {frontend_url(path)}" for line, path in lines)]
        text += [] if lines else [none]
        text.append("")
        items = "".join(
            f'<li><a href="{escape(frontend_url(path))}">{escape(line)}</a></li>'
            for line, path in lines
        )
        html.append(f"<h3>{title}</h3>" + (f"<ul>{items}</ul>" if lines else f"<p>{none}</p>"))
    text += ["Backup", backup]
    html.append(f"<h3>Backup</h3><p>{backup}</p>")
    return subject, "\n".join(text), "".join(html)


def send_if_time(org):
    now = timezone.localtime()
    monday = (now - timedelta(days=now.weekday())).replace(
        hour=SEND_HOUR, minute=0, second=0, microsecond=0
    )
    key = f"weekly-summary:{org.pk}"
    last = cache.get(key)
    if last is None:
        # A new installation starts with the next Monday, not halfway through a week.
        cache.set(key, monday if monday <= now else monday - WEEK, timeout=None)
        return
    if not last < monday <= now:
        return
    subject, text, html = compose(org, last)
    # Waits for the answer, so that a summary that did not leave is tried again.
    send_email.delay(subject, html, text, recipients=[os.environ["OWNER_EMAIL"]]).get(timeout=120)
    cache.set(key, now, timeout=None)
    print("summary: sent", flush=True)


def main():
    while True:
        pause = 60
        for org in Org.objects.all():
            set_rls_context(org.pk)
            with org_timezone(org):
                try:
                    send_if_time(org)
                except Exception as error:
                    # The error's own text can quote an address.
                    print(f"summary: {type(error).__name__}, trying again in an hour", flush=True)
                    pause = 3600
        time.sleep(pause)


if __name__ == "__main__":
    main()
