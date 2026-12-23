"""The code of a document: P-2027-004-ACM is the fourth quote of 2027, for Acme; F- is an invoice.

The counter restarts each year and all the clients share it, so that invoices stay in one sequence.
"""

import re
import unicodedata

from django.utils import timezone
from invoices.models import Estimate, Invoice


def quote_number(org, client):
    return following("P", Estimate, "estimate_number", org, client)


def invoice_number(org, client):
    return following("F", Invoice, "invoice_number", org, client)


def following(letter, model, field, org, client):
    year = f"{letter}-{timezone.localdate():%Y}-"
    used = model.objects.filter(org=org, **{f"{field}__startswith": year})
    counters = [
        int(found[0])
        for number in used.values_list(field, flat=True)
        if (found := re.match(r"\d+", number.removeprefix(year)))
    ]
    plain = unicodedata.normalize("NFKD", client.name if client else "")
    letters = re.sub(r"[^A-Z0-9]", "", plain.upper())[:3] or "CLI"
    return f"{year}{max(counters, default=0) + 1:03d}-{letters}"
