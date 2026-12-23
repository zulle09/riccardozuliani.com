"""The code of a document: P-2027-004-ACM is the fourth quote of 2027, for Acme; F- is an invoice.

The counter restarts each year and all the clients share it, so that invoices stay in one sequence.
An invoice with a later date, such as the balance of a project, is a BOZZA- until it is issued:
with a number of its own it would leave a gap, or come before invoices that are older.
"""

import re
import unicodedata
from copy import copy
from datetime import date

from django.utils import timezone

from documents import sending

DRAFT = "BOZZA-"


def quote_number(quote):
    return following("P", "estimate_number", quote)


def invoice_number(invoice):
    draft = invoice.issue_date and invoice.issue_date > timezone.localdate()
    return following("BOZZA" if draft else "F", "invoice_number", invoice)


def following(letter, field, document):
    """The next code in the year of the document's date, whatever code it has now."""
    year = f"{letter}-{document.issue_date or timezone.localdate():%Y}-"
    others = type(document).objects.filter(org=document.org).exclude(pk=document.pk)
    used = others.filter(**{f"{field}__startswith": year}).values_list(field, flat=True)
    counters = [counted[1] for number in used if (counted := count(number))]
    return f"{year}{max(counters, default=0) + 1:03d}-{letters(document.account)}"


def count(number):
    """(2027, 4) for F-2027-004-ACM and nothing for a number typed in another way."""
    found = re.match(r"[A-Z]+-(\d{4})-(\d+)", number)
    return found and (int(found[1]), int(found[2]))


def issued_now(invoice):
    """What the page of an invoice proposes, by the names of its fields.

    A BOZZA- gets its number and dates as if issued today. The others keep theirs: they may have
    been sent already.
    """
    number, issued, due = invoice.invoice_number, invoice.issue_date, invoice.due_date
    if number.startswith(DRAFT):
        today = timezone.localdate()
        due = today + ((due or issued) - issued)
        number, issued = invoice_number(dated(invoice, today)), today
    return {"number": number, "issued_on": issued, "due_on": due}


def dated(invoice, day):
    invoice = copy(invoice)
    invoice.issue_date = day
    return invoice


def out_of_order(invoice):
    """An invoice of the same year whose number and date don't come in the same order as these."""
    mine = invoice.invoice_number.startswith("F-") and count(invoice.invoice_number)
    if not mine:
        return None
    others = type(invoice).objects.filter(
        org=invoice.org, invoice_number__startswith=f"F-{mine[0]}-"
    )
    for other in others.exclude(pk=invoice.pk).exclude(issue_date=invoice.issue_date):
        theirs = count(other.invoice_number)
        if theirs and (theirs > mine) != (other.issue_date > invoice.issue_date):
            return other
    return None


def typed_fields(invoice):
    """What changes on an invoice for the number and dates typed in the fields of its page.

    Once it is sent, only the due date can.
    """
    new, fields = {}, invoice.custom_fields or {}
    issued = sending.is_issued(invoice)
    if issued:
        fields = {key: fields[key] for key in fields.keys() - {"number", "issued_on"}}
    typed = (fields.get("number") or "").strip()[:50]
    if typed.startswith(DRAFT) and not invoice.invoice_number.startswith(DRAFT):
        # Saved from a page opened before the invoice was issued: its dates are old too.
        typed, fields = "", {key: fields[key] for key in fields.keys() - {"issued_on", "due_on"}}
    day = fields.get("issued_on")
    day = date.fromisoformat(day) if day else invoice.issue_date
    if day != invoice.issue_date:
        new["issue_date"] = day
    number = typed or invoice.invoice_number
    # A recurring invoice, made in crm-worker, starts without the client's letters. One that is
    # put off gives its number back.
    if not issued and (
        (not typed and re.fullmatch(r"F-\d{4}-\d+", number))
        or (re.match(r"F-\d{4}-\d", number) and day and day > timezone.localdate())
    ):
        number = invoice_number(dated(invoice, day))
    same = type(invoice).objects.filter(org=invoice.org, invoice_number=number)
    if not same.exists():
        new["invoice_number"] = number
    typed = fields.get("due_on")
    if typed and date.fromisoformat(typed) != invoice.due_date:
        new |= {"due_date": date.fromisoformat(typed), "payment_terms": "CUSTOM"}
        if invoice.status == "Overdue" and new["due_date"] >= timezone.localdate():
            new["status"] = "Partially_Paid" if invoice.amount_paid else "Sent"
    shown = {
        "number": new.get("invoice_number", invoice.invoice_number),
        "issued_on": str(day or ""),
        "due_on": str(new.get("due_date", invoice.due_date) or ""),
    }
    shown = {key: value for key, value in shown.items() if value}
    if (invoice.custom_fields or {}) | shown != (invoice.custom_fields or {}):
        new["custom_fields"] = (invoice.custom_fields or {}) | shown
    return new


def letters(client):
    plain = unicodedata.normalize("NFKD", client.name if client else "")
    return re.sub(r"[^A-Z0-9]", "", plain.upper())[:3] or "CLI"
