"""The electronic invoice's rules, on days and with data the rest of smoke-test.sh doesn't have.

Runs in crm-backend and saves nothing. The files it makes go to /tmp/invoices, for the official
schema to check.
"""

import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

import django

django.setup()
from accounts.models import Account
from common.models import Org, Profile
from common.serializer import OrgAwareRefreshToken
from common.tasks import set_rls_context
from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import Client
from django.test.utils import setup_test_environment
from documents import sending, texts
from documents.numbers import typed_fields
from invoices.models import Invoice, InvoiceLineItem
from projects.models import Project

FILES = Path("/tmp/invoices")
FILES.mkdir(exist_ok=True)
today = date(2027, 1, 10)


def make(day, lines=((1, 500),), **fields):
    invoice = Invoice.objects.create(
        org=org, account=client, invoice_title="Work", currency="EUR", issue_date=day,
        due_date=day + timedelta(days=30), payment_terms="CUSTOM", **fields,
    )
    for quantity, price in lines:
        InvoiceLineItem.objects.create(
            invoice=invoice, org=org, name="Work", quantity=quantity, unit_price=price
        )
    invoice.save()
    invoice.status = "Sent"
    invoice.save()
    invoice.refresh_from_db()
    return invoice


def call(method, invoice, path="", form=None):
    answer = getattr(browser, method)(f"/fatture/{invoice.pk}{path}", form)
    set_rls_context(org.id)  # The request has cleared it.
    invoice.refresh_from_db()
    return answer


def proposed(invoice):
    form = call("get", invoice).context["form"]
    return form.initial["number"], form.initial["issued_on"], form.initial["due_on"]


def issue(invoice, number, issued_on, due_on):
    form = {"number": number, "issued_on": issued_on, "due_on": due_on}
    return call("post", invoice, form=form).status_code == 302


def file(invoice):
    answer = call("get", invoice, "/xml")
    if answer.status_code != 200:
        return None
    (FILES / f"{len(list(FILES.iterdir()))}.xml").write_bytes(answer.content)
    return answer.content.decode()


def type_in_fields(invoice, **fields):
    """What "Modifica campi" does, then payments.py."""
    invoice.custom_fields = invoice.custom_fields | fields
    invoice.save()
    for name, value in typed_fields(invoice).items():
        setattr(invoice, name, value)
    invoice.save()


def test_numbers():
    global today
    balance = make(date(2027, 2, 10))
    assert balance.invoice_number == "BOZZA-2027-001-ACM", balance.invoice_number
    old = {"number": "BOZZA-2027-001-ACM", "issued_on": "2027-02-10", "due_on": "2027-03-12"}

    today = date(2027, 3, 1)
    assert make(today).invoice_number == "F-2027-001-ACM"

    # Issued later than planned: with today's date, and a number that follows.
    today = date(2027, 3, 15)
    now = ("F-2027-002-ACM", today, date(2027, 4, 14))
    assert proposed(balance) == now, proposed(balance)
    assert issue(balance, *now) and "<Numero>F-2027-002-ACM</Numero>" in file(balance)
    # A page opened before that can't turn it back into a draft.
    type_in_fields(balance, **old)
    assert proposed(balance) == now and balance.invoice_number == now[0], balance.custom_fields

    # An issued invoice keeps its number, and the page says when numbers don't follow dates.
    backdated = make(date(2027, 3, 8))
    assert proposed(balance) == now
    assert b"F-2027-003-ACM \xc3\xa8 del 8 marzo 2027" in call("get", balance).content
    assert issue(backdated, "", today, today) and backdated.invoice_number == "F-2027-003-ACM"
    assert b"non seguono" not in call("get", balance).content

    # Put off, it gives its number back.
    later = make(today)
    type_in_fields(later, issued_on="2027-06-01", due_on="2027-07-01")
    assert (later.invoice_number, later.issue_date) == ("BOZZA-2027-001-ACM", date(2027, 6, 1))
    assert make(today).invoice_number == "F-2027-004-ACM"

    # What is typed in the fields counts at once, before payments.py sees it.
    typed = make(today)
    typed.custom_fields = {"number": "F-2027-010-ACM", "due_on": "2027-04-30"}
    typed.save()
    xml = file(typed)
    assert "<Numero>F-2027-010-ACM<" in xml and "Pagamento>2027-04-30<" in xml, xml

    today = date(2028, 1, 12)
    assert not issue(typed, "F-2027-010-ACM", today, today)
    assert not issue(typed, "", "0027-03-15", today)
    assert not issue(typed, "", today + timedelta(days=1), "2028-03-01")
    assert not issue(typed, "F-2027-002-ACM", "2027-03-15", today)  # Another invoice has it.
    assert issue(typed, "", today, today) and typed.invoice_number == "F-2028-001-ACM"


def test_amounts():
    percentage = {"discount_type": "PERCENTAGE", "discount_value": 15}
    for lines, discount in [([(1, "330.50")], percentage), ([("1.75", "37.50")], {})]:
        invoice = make(today, lines, **discount)
        xml = file(invoice)
        amounts = map(Decimal, re.findall("<PrezzoTotale>(.*?)<", xml))
        assert sum(amounts) == invoice.total_amount and ("Sconto" in xml) == bool(discount), xml


def test_client():
    invoice, kept = make(today), dict(client.custom_fields)

    def written(tag, **changes):
        Account.objects.filter(pk=client.pk).update(**changes)
        xml = file(invoice)
        return xml and re.findall(f"<{tag}>(.*?)<", xml)[-1]

    assert written("Denominazione", name="Đà “Più”\x02 – 5 €") == 'Dà "Più" - 5 EUR'
    assert written("Denominazione", name="Кафе Srl") is None
    assert written("Denominazione", name="Acme") == "Acme"
    for pec in ("MARIO.ROSSI@PEC.IT", "a+b_c@legalmail.it"):
        assert written("PECDestinatario", custom_fields=kept | {"pec": pec}) == pec
    for pec in ("a@pec.it;", "<a@pec.it>", "à@pec.it", "a@pec..it", "a@PEC.fatturapa.it"):
        assert written("PECDestinatario", custom_fields=kept | {"pec": pec}) is None, pec
    for sdi, wanted in [("abc1234", "ABC1234"), ("", "0000000"), ("XXXXXXX", None), ("ABC123", None)]:
        assert written("CodiceDestinatario", custom_fields=kept | {"sdi": sdi}) == wanted, sdi
    Account.objects.filter(pk=client.pk).update(custom_fields=kept)


def test_sending():
    """The buttons of the page. sending-test.py follows the invoices from there."""
    project = Project.objects.create(name="Shop", account=client, org=org)
    invoice = make(today, project=project)
    Invoice.objects.filter(pk=invoice.pk).update(invoice_title="Shop, fixed fee")
    invoice.line_items.update(name="Shop, fixed fee")

    def press(button, **form):
        assert call("post", invoice, f"/{button}", form).status_code == 302
        return sending.state(invoice).get("status")

    # BottleCRM's own words don't reach the client, also when payments.py has not seen them yet.
    with mock.patch("documents.sending.is_ready", lambda: False):
        assert press("invia", checked=1) is None, "sent without a mailbox"
    assert press("invia", checked=1) == "queued" and invoice.invoice_title == "Shop, prezzo fisso"
    assert "<Descrizione>Shop, prezzo fisso<" in sending.state(invoice)["xml"]
    first = sending.state(invoice)["file"]

    # No answer came. Changing one's mind about a second copy must not unlock the invoice.
    sending.set_state(invoice, "unclear", file=first, xml="<xml/>", message="Why.")
    assert press("invia", checked=1) == "queued" and sending.state(invoice)["file"] != first
    assert press("ferma") == "unclear" and sending.state(invoice)["file"] == first
    assert press("registrata") == "recorded" and press("annulla") == "unclear"
    assert sending.state(invoice)["message"] == "Why."
    previous = {"file": "a.xml", "xml": "<xml/>", "message": ""}
    sending.set_state(invoice, "unclear", file=first, xml="<xml/>", message="", previous=previous)
    assert press("registrata") == "recorded" and sending.state(invoice)["previous"] == previous

    # Issued on the tax agency's site, for a client that MyCRM can't make the file for.
    Account.objects.filter(pk=client.pk).update(country="DE")
    invoice = make(today)
    mark = "È già all'Agenzia".encode()
    assert file(invoice) is None and mark in call("get", invoice).content
    assert press("registrata") == "recorded" and mark not in call("get", invoice).content
    assert not issue(invoice, "", today, today)
    assert press("annulla") is None and issue(invoice, "", today, today)
    for change in ({"status": "Cancelled"}, {"issue_date": today + timedelta(days=9)}):
        invoice = make(today)
        Invoice.objects.filter(pk=invoice.pk).update(**change)
        assert press("registrata") is None and mark not in call("get", invoice).content, change
    Account.objects.filter(pk=client.pk).update(country="IT")


with mock.patch("django.utils.timezone.localdate", lambda *_: today), transaction.atomic():
    user = get_user_model().objects.get(email="info@riccardozuliani.com")
    place = {"address_line": "Via Prova 1", "postcode": "31100", "city": "Treviso", "state": "TV"}
    org = Org.objects.create(
        name="Invoice test", company_name="Ditta Prova", default_currency="EUR", country="IT",
        tax_id="P.IVA IT01234567897 · C.F. LVLDAA85T50G702B", invoice_number_prefix="F-",
        number_date_part="YEAR", number_padding=3, **place,
    )
    set_rls_context(org.id)
    profile = Profile.objects.create(user=user, org=org, role="ADMIN", is_organization_admin=True)
    texts.save(org, texts.load(org) | {"payment_details": "IBAN: IT60X0542811101000000123456"})
    client = Account.objects.create(
        name="Acme", org=org, country="IT", custom_fields={"vat": "12345678903"}, **place
    )
    setup_test_environment()  # Answers then tell what the page was made from.
    token = OrgAwareRefreshToken.for_user_and_org(user, org, profile).access_token
    browser = Client(headers={"Authorization": f"Bearer {token}"})
    test_numbers()
    test_amounts()
    test_client()
    with mock.patch("documents.sending.is_ready", lambda: True):
        test_sending()
    transaction.set_rollback(True)
