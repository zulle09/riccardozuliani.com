"""The code of a document: P-2027-004-ACM is the fourth quote of 2027, for Acme; F- is an invoice.

The counter restarts each year and all the clients share it, so that invoices stay in one sequence.
"""

import re
import unicodedata

from django.utils import timezone


def quote_number(quote):
    return following("P", "estimate_number", quote)


def invoice_number(invoice):
    return following("F", "invoice_number", invoice)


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


def letters(client):
    plain = unicodedata.normalize("NFKD", client.name if client else "")
    return re.sub(r"[^A-Z0-9]", "", plain.upper())[:3] or "CLI"
