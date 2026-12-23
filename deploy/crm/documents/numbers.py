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


def quote_number(quote):
    return following("P", "estimate_number", quote)


def invoice_number(invoice):
    draft = invoice.issue_date and invoice.issue_date > timezone.localdate()
    return following("BOZZA" if draft else "F", "invoice_number", invoice)


def following(letter, field, document):
    """The next code in the year of the document's date, whatever code it has now."""
    year = f"{letter}-{document.issue_date or timezone.localdate():%Y}-"
    others = type(document).objects.filter(org=document.org).exclude(pk=document.pk)
    used = others.filter(**{f"{field}__startswith": year})
    counters = [
        int(found[0])
        for number in used.values_list(field, flat=True)
        if (found := re.match(r"\d+", number.removeprefix(year)))
    ]
    return f"{year}{max(counters, default=0) + 1:03d}-{letters(document.account)}"


def issued_now(invoice):
    """The number and dates to issue an invoice with today, by the names of its page's fields."""
    issued = min(invoice.issue_date, timezone.localdate())
    due = issued + ((invoice.due_date or invoice.issue_date) - invoice.issue_date)
    number, year = invoice.invoice_number, f"F-{issued:%Y}-"
    others = type(invoice).objects.filter(org=invoice.org, invoice_number__startswith=year)
    # The numbers must follow the dates.
    before = [other.invoice_number for other in others.filter(issue_date__lt=issued)]
    if not number.startswith(year) or number < max(before, default=""):
        invoice = copy(invoice)
        invoice.issue_date = issued
        number = invoice_number(invoice)
    return {"number": number, "issued_on": issued, "due_on": due}


def typed_fields(invoice):
    """What changes on an invoice for the number and dates typed in the fields of its page."""
    new, fields = {}, invoice.custom_fields or {}
    typed = (fields.get("number") or "").strip()[:50]
    # A recurring invoice, made in crm-worker, starts without the client's letters.
    if not typed and re.fullmatch(r"F-\d{4}-\d+", invoice.invoice_number):
        typed = invoice_number(invoice)
    same = type(invoice).objects.filter(org=invoice.org, invoice_number=typed)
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
        if invoice.status == "Overdue" and new["due_date"] >= timezone.localdate():
            new["status"] = "Partially_Paid" if invoice.amount_paid else "Sent"
    return new


def letters(client):
    plain = unicodedata.normalize("NFKD", client.name if client else "")
    return re.sub(r"[^A-Z0-9]", "", plain.upper())[:3] or "CLI"
