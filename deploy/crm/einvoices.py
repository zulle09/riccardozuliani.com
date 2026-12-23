"""Sends the electronic invoices confirmed in the CRM to the tax agency, and reads the answers.

Runs all the time in BottleCRM's own image (the `crm-einvoices` service). It uses a certified
mailbox (PEC), which the tax agency's Sistema di Interscambio (SdI) accepts without registration:

- every minute it sends the files in the queue, one per message;
- every ten minutes it looks for new receipts of the mailbox's provider and answers of the SdI,
  and writes the outcome on the invoice. It changes and deletes nothing in the mailbox;
- it emails OWNER_EMAIL when an invoice needs attention, without naming client or amount.

The certified email can lose an answer. So an invoice without one after three days is reported,
and nothing here takes silence for a yes.
"""

import email.utils
import imaplib
import os
import re
import smtplib
import ssl
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email import policy
from email.message import EmailMessage
from html import escape
from pathlib import Path
from xml.parsers import expat

import django

django.setup()

from common.links import frontend_url
from common.models import Org
from common.org_time import org_timezone
from common.tasks import set_rls_context
from django.core.cache import cache  # Only to write: reading a value runs the code in it (pickle).
from django.db import DatabaseError, transaction
from django.utils import timezone
from documents import sending
from documents.sending import (
    DELIVERED, FAILED, QUEUED, RECORDED, REJECTED, SENDING, SENT, UNCLEAR, UNDELIVERED, WAITING,
)
from invoices.models import Invoice
from leads.tasks import send_email

ADDRESS = os.environ.get("PEC_ADDRESS", "").strip()
USER = os.environ.get("PEC_USER", "").strip() or ADDRESS
SMTP, IMAP = (os.environ.get(name, "").strip() for name in ("PEC_SMTP", "PEC_IMAP"))
PASSWORD = Path("/run/secrets/pec-password").read_text(errors="replace").strip("\r\n")

# The SdI's address for the first invoice. With each answer it gives the one for the next.
FIRST_SDI, SDI = "sdi01@pec.fatturapa.it", r"sdi[0-9]+@pec\.fatturapa\.it"
SAME_NAME, SAME_INVOICE = "00002", {"00404", "00409"}

MINUTE = 60
READ_EVERY = 10 * MINUTE
SEND_AGAIN = timedelta(minutes=30)
NO_ANSWER = timedelta(days=3)
LOOK_BACK = timedelta(days=30)
OUT_OF_REACH = timedelta(days=1)  # Also the longest wait for the provider's confirmation.
# Bytes read of a message. Receipts and answers are far smaller.
MAX_HEAD, MAX_SIZE = 10_000, 1_000_000
HEAD = "BODY.PEEK[HEADER.FIELDS (X-RICEVUTA X-TRASPORTO X-RIFERIMENTO-MESSAGE-ID FROM)]"
NEWS = {
    FAILED: (
        "Una fattura elettronica non è partita",
        "Il gestore della PEC l'ha rifiutata, quindi l'Agenzia delle Entrate non l'ha ricevuta. Il motivo è nella sua pagina.",
    ),
    REJECTED: (
        "Una fattura elettronica è stata scartata",
        "Per l'Agenzia delle Entrate è come non emessa. Correggila e inviala di nuovo entro 5 giorni, con lo stesso numero e la stessa data. Il motivo è nella sua pagina.",
    ),
    UNDELIVERED: (
        "Una fattura elettronica non è stata recapitata",
        "È valida, ma il cliente non l'ha ricevuta: la trova nella sua area riservata, sul sito dell'Agenzia delle Entrate. Devi avvisarlo.",
    ),
    UNCLEAR: (
        "Una fattura elettronica è da controllare",
        "Non è arrivata una risposta chiara dell'Agenzia delle Entrate. Nella sua pagina c'è scritto come controllare e cosa fare.",
    ),
    RECORDED: (
        "Una fattura elettronica risulta già inviata",
        "L'Agenzia delle Entrate ha già una fattura con lo stesso numero e la stessa data. Controlla sul suo sito che sia questa.",
    ),
}
LOCKED_OUT = (
    "MyCRM non riesce a entrare nella PEC",
    "Le fatture elettroniche non partono e le risposte non arrivano finché non rinnovi la password. I passi sono nella guida del CRM, alla voce «Changing the PEC password».",
)
NOT_WORKING = (
    "MyCRM non riesce a usare la PEC da un giorno",
    "Le fatture elettroniche non partono, o le risposte non arrivano. MyCRM continua a provare. Se una fattura è urgente, apri la sua pagina: se è in partenza premi «Fermala», poi scarica l'XML, caricalo sul sito dell'Agenzia delle Entrate e premi «È già all'Agenzia».",
)


class WrongPassword(Exception):
    pass


def server(name, port):
    host, _, other = name.partition(":")
    return host, int(other or port)


def tell(subject, text, path):
    """Email the owner. crm-worker sends it, so the password of info@ stays there."""
    link = frontend_url(path)
    html = f'<p>{escape(text)}</p><p><a href="{escape(link)}">Apri MyCRM</a></p>'
    # While crm-worker is off, the emails that it didn't take in time are thrown away: this one is
    # tried again.
    task = send_email.apply_async(
        (subject, html, f"{text}\n\n{link}"),
        {"recipients": [os.environ["OWNER_EMAIL"]]},
        expires=120,
    )
    task.get(timeout=120)


# The mailbox


def outbox():
    connection = smtplib.SMTP_SSL(*server(SMTP, 465), timeout=60, context=ssl.create_default_context())
    try:
        connection.login(USER, PASSWORD)
    except smtplib.SMTPAuthenticationError as error:
        connection.close()
        if error.smtp_code < 500:  # The provider has a problem, not the password.
            raise
        raise WrongPassword from None
    return connection


def inbox():
    if not re.fullmatch("[ -~]+", PASSWORD):  # Not one line of plain characters.
        raise WrongPassword
    connection = imaplib.IMAP4_SSL(
        *server(IMAP, 993), timeout=60, ssl_context=ssl.create_default_context()
    )
    try:
        connection.login(USER, PASSWORD)
    except imaplib.IMAP4.abort:
        raise
    except imaplib.IMAP4.error as error:
        connection.shutdown()
        if re.search(r"\[(UNAVAILABLE|LIMIT|INUSE|SERVERBUG)\]", str(error)):
            raise
        raise WrongPassword from None
    return connection


def ask(connection, command, *args):
    status, data = connection.uid(command, *args)
    if status != "OK":
        raise imaplib.IMAP4.error(f"{command} refused")
    return data


def fetch(connection, uid, part):
    """That part of a message, or nothing if the message is gone."""
    answers = ask(connection, "FETCH", str(uid), f"({part})")
    return next((answer[1] for answer in answers if isinstance(answer, tuple)), b"")


def new_messages(seen):
    """What the receipts and answers that came after `seen` say. It moves `seen` on."""
    found = []
    connection = inbox()
    try:
        connection.select("INBOX", readonly=True)
        numbering = connection.response("UIDVALIDITY")[1]
        if numbering != seen.get("numbering"):
            seen.update(numbering=numbering, last=0)
        since = f"{timezone.now() - LOOK_BACK:%d-%b-%Y}"
        uids = ask(connection, "SEARCH", "UID", f"{seen['last'] + 1}:*", "SINCE", since)[0].split()
        # The server gives the last message even when it is older than asked.
        for uid in sorted(int(uid) for uid in uids if int(uid) > seen["last"]):
            head = fetch(connection, uid, f"{HEAD}<0.{MAX_HEAD}>")
            receipts, sdi = attempt(read_head, head) or ([], "")
            found += receipts
            if sdi:
                whole = fetch(connection, uid, f"BODY.PEEK[]<0.{MAX_SIZE}>")
                found += attempt(read_answers, whole, sdi) or []
            seen["last"] = uid
    finally:
        connection.logout()
    return found


def attempt(read, *args):
    """Anyone can write to a mailbox: a message made badly must not stop the others."""
    try:
        return read(*args)
    except Exception as error:
        print(f"einvoices: a message was skipped, {type(error).__name__}", flush=True)


def read_head(raw):
    """([(file name, what happened, details)], the SdI's address if it comes from there).

    It looks only at what the mailbox's provider writes itself: a provider wraps in a message of
    its own what other certified mailboxes send, and marks ordinary mail as an error. The rest is
    read only when it comes from the SdI, because taking apart what a stranger has written can
    take Python hours.
    """
    head = email.message_from_bytes(raw)
    kind, receipt, about, author = (
        " ".join(str(head[name] or "").split())[:1000]
        for name in ("X-Trasporto", "X-Ricevuta", "X-Riferimento-Message-ID", "From")
    )
    name, address = email.utils.parseaddr(author)
    if not address.lower().startswith("posta-certificata@"):
        return [], ""
    if receipt and not kind:
        # Our Message-ID starts with the name of the file.
        file = re.match(r"<(IT\w+\.xml)@", about)
        return [(file[1], receipt.lower(), {})] if file else [], ""
    sender = re.fullmatch(rf"Per conto di: ({SDI})", name.strip())
    return [], sender[1] if sender and kind.lower() == "posta-certificata" else ""


def read_answers(raw, sender):
    """[(file name, what happened, details)] from a message of the SdI."""
    message = email.message_from_bytes(raw, policy=policy.default)
    envelopes = (part for part in message.walk() if part.get_content_type() == "message/rfc822")
    # The first is the envelope of the provider, not one that somebody put inside.
    original = next(envelopes).get_payload(0)
    found = []
    for part in original.walk():
        kind = re.fullmatch(r"IT\w+_(NS|RC|MC)_\w+\.xml", part.get_filename() or "", re.I)
        if kind:
            found.append(answer(kind[1].upper(), part.get_payload(decode=True)))
    for _, _, details in found:
        details["next"] = next_address(original) or sender
    return found


def next_address(original):
    """The address that the text of an answer gives for the next invoices."""
    text = original.get_body(("plain",))
    found = text and re.search(rf"prossime fatture.{{0,300}}?({SDI})", text.get_content(), re.S)
    return found and found[1]


def refuse(*args):
    raise ValueError("a DOCTYPE, which no answer has")


def answer(kind, content):
    check = expat.ParserCreate()
    check.StartDoctypeDeclHandler = refuse
    check.Parse(content, True)
    root = ET.fromstring(content)
    errors = [
        {field.tag: (field.text or "").strip() for field in error} for error in root.iter("Errore")
    ]
    lines = [f"{error.get('Codice', '')}: {error.get('Descrizione', '')}" for error in errors]
    details = {
        "codes": {error.get("Codice") for error in errors},
        "message": "\n".join(lines)[:2000],
        "id": root.findtext("IdentificativoSdI", "").strip()[:20],
    }
    return root.findtext("NomeFile", "").strip(), kind, details


# The invoices


def change(org, file, before, status, **details):
    """Move the invoice with this file on, if it is still in one of the states `before`."""
    with transaction.atomic():
        invoice = locked(org, file=file).first()
        now = sending.state(invoice) if invoice else {}
        if now.get("status") not in before:
            return False
        if now["status"] == QUEUED and (
            invoice.status == "Cancelled" or invoice.custom_fields.get("delete")
        ):
            sending.take_back(invoice)
            return False
        if status == FAILED and now.get("again"):
            status = UNCLEAR  # The first copy may have arrived.
        earlier = now.get("previous") or now
        if status in (FAILED, REJECTED) and earlier["file"] != file:
            # The file that stayed without an answer may have arrived.
            reason = f"L'ultimo invio non è riuscito: {details['message']}\nIl precedente è rimasto senza risposta."
            sending.take_back(invoice, **details | {"news": True, "message": reason})
            return False
        if status == RECORDED:  # That file had arrived, so an answer to it can still come.
            now = now | {"file": earlier["file"], "xml": earlier["xml"]}
        keys = {"file", "xml"}
        keys |= {"previous"} if status in WAITING | {QUEUED} else set()
        keys |= {"sent", "again", "id"} if status != QUEUED else set()
        kept = {key: now[key] for key in keys & now.keys()}
        sending.set_state(invoice, status, **kept | {"news": status in NEWS} | details)
    print(f"einvoices: one {status}", flush=True)
    return True


def locked(org, **wanted):
    wanted = {f"custom_fields__{sending.FIELD}__{key}": value for key, value in wanted.items()}
    return Invoice.objects.select_for_update().filter(org=org, **wanted)


def note(org, file, event, details):
    """Write on the invoice what a receipt or an answer says about its file."""
    message = details.get("message", "")
    after = {"next": [timezone.now().isoformat(), details["next"]]} if "next" in details else {}
    if event == "accettazione":
        change(org, file, {SENDING}, SENT)
    elif event == "non-accettazione":
        change(org, file, {SENDING, SENT}, FAILED, message="Il gestore della PEC non l'ha accettata.")
    elif event == "errore-consegna":
        # The tax agency may have it all the same.
        change(org, file, {SENDING, SENT}, UNCLEAR, message="Il gestore della PEC dice che la consegna non è riuscita.")
    elif event in ("RC", "MC"):
        with transaction.atomic():
            # The file that stayed without an answer did arrive, so the newer one is not needed.
            for invoice in locked(org, previous__file=file, status__in=[QUEUED, RECORDED, *WAITING]):
                sending.take_back(invoice)
        after |= {"id": details["id"]}
        if event == "RC":
            change(org, file, WAITING | {UNDELIVERED, RECORDED, FAILED}, DELIVERED, **after)
        else:
            change(org, file, WAITING | {RECORDED, FAILED}, UNDELIVERED, **after)
    elif event == "NS" and SAME_NAME in details["codes"]:
        pass  # The second copy of a file that had got there: the first counts.
    elif event == "NS" and details["codes"] & SAME_INVOICE:
        change(org, file, WAITING, RECORDED, message=message, **after)
    elif event == "NS":
        change(org, file, WAITING | {RECORDED}, REJECTED, message=message, **after)


def in_state(org, *statuses):
    wanted = {f"custom_fields__{sending.FIELD}__status__in": statuses}
    return Invoice.objects.filter(org=org, **wanted).order_by("created_at")


def since(invoice, key="at"):
    return timezone.now() - datetime.fromisoformat(sending.state(invoice)[key])


def recipient(org):
    """The address in the latest answer. Whatever the database holds, always one of the SdI's."""
    field = f"custom_fields__{sending.FIELD}__next"
    given = Invoice.objects.filter(org=org, **{f"{field}__isnull": False}).values_list(field, flat=True)
    address = str(max(given)[1]) if given else FIRST_SDI
    return address if re.fullmatch(SDI, address) else FIRST_SDI


def send(org, invoice):
    now = sending.state(invoice)
    file = now["file"]
    message = EmailMessage()
    message["From"] = ADDRESS
    message["To"] = recipient(org)
    message["Subject"] = file
    message["Date"] = email.utils.localtime()
    message["Message-ID"] = f"<{file}@{ADDRESS.partition('@')[2]}>"
    message.set_content(f"In allegato la fattura elettronica {file}.")
    message.add_attachment(now["xml"].encode(), maintype="application", subtype="xml", filename=file)
    connection = outbox()
    try:
        # From here on it can't be taken back. If the connection breaks before the provider
        # confirms, its receipt tells whether it left, and the same file can go again.
        first = now["status"] == QUEUED
        about = {"sent": now.get("sent") or timezone.now().isoformat(), "again": not first}
        if not change(org, file, {now["status"]}, SENDING, **about):
            return
        try:
            connection.send_message(message)
        except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused) as error:
            refusals = getattr(error, "recipients", None) or {"": (error.smtp_code, error.smtp_error)}
            code, text = next(iter(refusals.values()))
            if code < 500:  # Not now: it certainly has not left this time.
                change(org, file, {SENDING}, QUEUED if first else SENDING)
                raise
            text = text.decode(errors="replace") if isinstance(text, bytes) else text
            reason = f"Il gestore della PEC l'ha rifiutata: {code} {text}"[:500]
            change(org, file, {SENDING}, FAILED, message=reason)
            return
        change(org, file, {SENDING}, SENT)
    finally:
        connection.close()


def take_note(org, events):
    for file, event, details in events:
        note(org, file, event, details)
    for status, start, wait, text in (
        (SENT, "at", NO_ANSWER, "Sono passati tre giorni senza risposta."),
        (SENDING, "sent", OUT_OF_REACH, "Il gestore della PEC non ha confermato l'invio."),
    ):
        for invoice in in_state(org, status):
            if since(invoice, start) > wait:
                change(org, sending.state(invoice)["file"], {status}, UNCLEAR, message=text)


def send_all(org):
    refusal = None
    for invoice in in_state(org, QUEUED, SENDING):
        if sending.state(invoice)["status"] == QUEUED or since(invoice) > SEND_AGAIN:
            try:
                send(org, invoice)
            except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused) as error:
                refusal = error  # It can be about this invoice only.
    if refusal:
        raise refusal


def tell_news(org):
    for invoice in in_state(org, *NEWS).filter(**{f"custom_fields__{sending.FIELD}__news": True}):
        now = sending.state(invoice)
        if not report(NEWS[now["status"]], f"/fatture/{invoice.pk}"):
            break
        with transaction.atomic():
            fresh = Invoice.objects.select_for_update().get(pk=invoice.pk)
            if sending.state(fresh) == now:
                sending.save(fresh, fresh.custom_fields | {sending.FIELD: now | {"news": False}})


def main():
    if not (ADDRESS and SMTP and IMAP):
        print("einvoices: the certified mailbox is not set up, so nothing is sent", flush=True)
        stop()
    seen, read_at, refused, working = {}, None, 0, False
    worked_at = timezone.now()  # Or, once reported, None.
    while True:
        pause = MINUTE
        orgs = list(Org.objects.all())
        try:
            waiting = False
            for org in orgs:
                set_rls_context(org.pk)
                waiting = waiting or in_state(org, SENDING).exists()
            events = []
            if read_at is None or waiting or time.monotonic() - read_at >= READ_EVERY:
                events = new_messages(seen)
                read_at = time.monotonic()
            for org in orgs:
                set_rls_context(org.pk)
                with org_timezone(org):
                    take_note(org, events)
            if not working:
                outbox().quit()
                working = True
                print("einvoices: connected, the password works", flush=True)
            cache.set(sending.READY, True, timeout=2 * READ_EVERY)
            for org in orgs:
                set_rls_context(org.pk)
                with org_timezone(org):
                    send_all(org)
            refused, worked_at = 0, timezone.now()
        except DatabaseError:
            raise
        except Exception as error:
            # The error's own text stays out of the log, because it can quote an invoice.
            print(f"einvoices: {type(error).__name__}, trying again in 10 minutes", flush=True)
            pause = READ_EVERY
            # What was read may not be written yet, and reading it twice changes nothing.
            seen, read_at, working = {}, None, False
            refused += isinstance(error, WrongPassword)
            if refused == 2:  # Some providers lock the mailbox after a few more.
                cache.delete(sending.READY)
                while not report(LOCKED_OUT):
                    time.sleep(READ_EVERY)
                stop()
            if worked_at and timezone.now() - worked_at > OUT_OF_REACH and report(NOT_WORKING):
                worked_at = None
        for org in orgs:
            set_rls_context(org.pk)
            tell_news(org)
        time.sleep(pause)


def report(news, path="/invoices"):
    """Email the owner. It says whether the email left."""
    try:
        tell(*news, path)
    except Exception as error:
        print(f"einvoices: the warning did not leave, {type(error).__name__}", flush=True)
        return False
    return True


def stop():
    """Wait for a restart, which reads the settings again."""
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    try:
        main()
    except DatabaseError as error:
        # Docker starts it again, with a new connection.
        raise SystemExit(f"einvoices: {type(error).__name__}") from None
