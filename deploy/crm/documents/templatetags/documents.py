from django import template
from django.utils.formats import number_format

from documents import texts

register = template.Library()
CONFIRM = "Come confermare"


@register.filter
def money(amount, currency="EUR"):
    """1.234,50 €"""
    text = number_format(amount or 0, decimal_pos=2, use_l10n=True, force_grouping=True)
    return f"{text} {'€' if currency == 'EUR' else currency}"


@register.filter
def price(amount, currency="EUR"):
    """1.234 € and 1.234,50 €, as in the quotes."""
    return money(amount, currency).replace(",00 ", " ")


@register.filter
def tax_data(fields):
    """P.IVA 01234567890 · PEC acme@example.com, from the fields simplify.py adds to a client."""
    names = {"vat": "P.IVA", "cf": "C.F.", "sdi": "Codice destinatario", "pec": "PEC"}
    return " · ".join(f"{name} {fields[key]}" for key, name in names.items() if fields.get(key))


@register.filter
def points(text):
    """The lines of `text`, each with the label it starts with: "Compresi: 60 giorni di garanzia".

    A label with nothing after it is left out, and so is "Come confermare", which has its own box.
    """
    return [row for row in labelled(text) if row[0] != CONFIRM]


@register.filter
def confirmation(text):
    return " ".join(line for label, line in labelled(text) if label == CONFIRM)


def labelled(text):
    rows = []
    for line in filter(None, map(str.strip, (text or "").splitlines())):
        label, colon, rest = line.partition(":")
        if not colon or len(label) > 40 or rest[:1].strip():
            rows.append(("", line))
        elif rest:
            rows.append((label, rest.strip()))
    return rows


@register.filter
def counted(lines):
    """Whether a line has a quantity worth printing."""
    return any(line.quantity != 1 for line in lines)


@register.filter
def same_price(lines):
    """The price that all the lines have in common, such as an hourly rate."""
    prices = {line.unit_price for line in lines}
    return prices.pop() if len(prices) == 1 else None


@register.simple_tag
def standard_texts(org):
    return texts.load(org)
