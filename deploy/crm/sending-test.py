"""Electronic invoices through the stand-in mailbox of fake-pec.py, which stands for the tax agency too.

Runs in crm-backend, in three steps with a restart of crm-einvoices in between, because that is
when it reads the mailbox at once: see smoke-test.sh.
"""

import sys
import time
from datetime import timedelta

import django

django.setup()
from accounts.models import Account
from common.models import Org, Profile
from common.serializer import OrgAwareRefreshToken
from common.tasks import set_rls_context
from django.test import Client
from django.utils import timezone
from documents import sending, texts
from documents.numbers import typed_fields
from invoices.models import Invoice, InvoiceLineItem

# The codice destinatario tells the stand-in what to do. BROKEN0 comes last, because crm-einvoices
# then waits for ten minutes.
OUTCOMES = {
    "RC00000": "delivered", "MC00000": "undelivered", "NS00000": "rejected", "FORGERY": "sent",
    "SILENCE": "sent", "REFUSED": "failed", "BROKEN0": "sending",
}
today = timezone.localdate()
org = Org.objects.get(name="Smoke test")
set_rls_context(org.id)
profile = Profile.objects.get(org=org, user__email="info@riccardozuliani.com")
token = OrgAwareRefreshToken.for_user_and_org(profile.user, org, profile).access_token
browser = Client(headers={"Authorization": f"Bearer {token}", "Host": "localhost"})


def invoice(code):
    return Invoice.objects.get(org=org, account__name=f"Meitner {code}")


def status(code):
    return sending.state(invoice(code)).get("status")


def page(code, step="", **form):
    path = f"/fatture/{invoice(code).pk}"
    answer = browser.post(f"{path}/{step}", form) if step else browser.get(path)
    set_rls_context(org.id)  # The request has cleared it.
    assert answer.status_code == (302 if step else 200), (code, step, answer.status_code)
    return answer.content.decode()


def reach(**wanted):
    """Wait until crm-einvoices has brought the invoices there."""
    for _ in range(50):
        found = {code: status(code) for code in wanted}
        if found == wanted:
            return
        time.sleep(2)
    raise SystemExit(f"{found} in place of {wanted}")


def queue():
    Org.objects.filter(pk=org.pk).update(
        company_name="Ditta Prova", tax_id="P.IVA 12345678903, C.F. LVLDAA85T50G702B",
        address_line="Via Prova 1", postcode="31100", city="Treviso", state="TV", country="IT",
    )
    texts.save(org, texts.load(org) | {"payment_details": "IBAN: IT60X0542811101000000123456"})
    for code in OUTCOMES:
        client = Account.objects.create(
            name=f"Meitner {code}", org=org, custom_fields={"vat": "01234567897", "sdi": code},
            address_line="Via Prova 2", postcode="20121", city="Milano", state="MI", country="IT",
        )
        new = Invoice.objects.create(
            org=org, account=client, invoice_title="Work", currency="EUR", issue_date=today,
            due_date=today + timedelta(days=30), payment_terms="CUSTOM",
        )
        InvoiceLineItem.objects.create(invoice=new, org=org, name="Work", quantity=1, unit_price=500)
        new.save()
        Invoice.objects.filter(pk=new.pk).update(status="Sent")
        assert "Invia la fattura elettronica" in page(code)
        page(code, "invia")
        assert status(code) is None, "sent without the check"
        page(code, "invia", checked=1)
        assert status(code) == "queued" and "Fermala" in page(code)
        page(code, "ferma")
        assert status(code) is None
    for code in OUTCOMES:
        page(code, "invia", checked=1)
    reach(**{**OUTCOMES, "RC00000": "sent", "MC00000": "sent", "NS00000": "sent"})


def check():
    reach(**{**OUTCOMES, "BROKEN0": "delivered"})
    shown = {code: page(code) for code in OUTCOMES}
    assert "Consegnata" in shown["RC00000"] and "avvisalo" in shown["MC00000"]
    # Texts from outside come escaped.
    assert "00305: IdCodice non valido &lt;b&gt;del cliente&lt;/b&gt;" in shown["NS00000"]
    assert "554 5.7.1 Virus &lt;b&gt;found&lt;/b&gt;" in shown["REFUSED"]
    for code in OUTCOMES:
        assert ("Invia la fattura elettronica" in shown[code]) == (code in ("NS00000", "REFUSED")), code

    # Once it has left, an invoice keeps its number and date and can't be deleted.
    sent = invoice("RC00000")
    before = sent.invoice_number, sent.issue_date
    path = f"/fatture/{sent.pk}"
    form = {"number": "F-2020-001-NEW", "issued_on": today - timedelta(days=1), "due_on": today}
    assert browser.post(path, form).status_code == 403
    set_rls_context(org.id)
    file, xml = (sending.state(sent)[key] for key in ("file", "xml"))
    download = browser.get(f"{path}/xml")
    assert file in download.headers["Content-Disposition"] and download.content == xml.encode()
    set_rls_context(org.id)
    sent.custom_fields |= {
        "number": "F-2020-001-NEW", "issued_on": str(today + timedelta(days=9)),
        "due_on": str(today + timedelta(days=45)), "delete": True,
    }
    assert not typed_fields(sent).keys() & {"invoice_number", "issue_date"}
    sent.save()
    page("RC00000", "invia", checked=1)
    page("RC00000", "annulla")
    assert status("RC00000") == "delivered"
    for _ in range(50):  # payments.py looks every minute.
        sent.refresh_from_db()
        if "delete" not in sent.custom_fields:
            break
        time.sleep(2)
    assert "delete" not in sent.custom_fields, "payments.py did not see it"
    assert (sent.invoice_number, sent.issue_date) == before
    assert sent.due_date == today + timedelta(days=45)

    # Three days without an answer. Then Riccardo finds it on the site, or doesn't.
    late = invoice("SILENCE")
    late.custom_fields[sending.FIELD]["at"] = str(timezone.now() - timedelta(days=3, hours=1))
    late.save()
    # An answer that got lost, for an invoice that the tax agency has.
    sending.set_state(invoice("MC00000"), "unclear", message="", file="IT0_lost.xml", xml="")
    page("MC00000", "registrata")
    assert "tu come già arrivata" in page("MC00000") and status("MC00000") == "recorded"
    page("MC00000", "annulla")
    assert status("MC00000") == "unclear"
    page("MC00000", "invia", checked=1)
    # No confirmation from the provider for half an hour, though the email had left.
    again = invoice("BROKEN0")
    again.custom_fields[sending.FIELD] |= {
        "status": "sending", "at": str(timezone.now() - timedelta(minutes=31))
    }
    again.save()
    # Refused once, and sent by hand.
    page("REFUSED", "registrata")
    assert status("REFUSED") == "recorded" and "file" not in sending.state(invoice("REFUSED"))
    reach(SILENCE="unclear", MC00000="sent", BROKEN0="sent")


def finish():
    # The copies were refused: one has the same file name, the other the same number.
    reach(SILENCE="unclear", MC00000="recorded", BROKEN0="delivered", FORGERY="sent")
    assert "Da controllare" in page("SILENCE") and "già una fattura" in page("MC00000")
    for _ in range(50):  # The emails leave after the invoices.
        if not any(sending.state(invoice(code)).get("news") for code in OUTCOMES):
            break
        time.sleep(2)
    Invoice.objects.filter(org=org, account__name__startswith="Meitner").delete()
    Account.objects.filter(org=org, name__startswith="Meitner").delete()


{"queue": queue, "check": check, "finish": finish}[sys.argv[1]]()
