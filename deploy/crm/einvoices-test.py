"""What einvoices.py does on the bad days that smoke-test.sh can't wait for.

Runs in crm-einvoices, with a mailbox and a clock of its own, and saves nothing.
"""

import imaplib
import smtplib
import sys
import time
from datetime import timedelta
from unittest import mock

sys.path.append("/")
import einvoices
from accounts.models import Account
from common.models import Org
from common.tasks import set_rls_context
from django.core.cache import caches
from django.db import transaction
from django.utils import timezone
from documents import sending
from invoices.models import Invoice

now = timezone.now()
later, refused = smtplib.SMTPDataError(451, b"Later"), smtplib.SMTPDataError(554, b"Virus")
broken = smtplib.SMTPServerDisconnected()


class Mailbox:
    """In place of the provider's. `error` is what it says to the emails it gets."""

    error, sent = None, []

    def send_message(self, message):
        self.sent.append((message["Subject"], message["To"]))
        if self.error:
            raise self.error

    def close(self):
        pass

    quit = close


def queued(file):
    invoice = Invoice.objects.create(
        org=org, account=client, invoice_title="Work", currency="EUR", status="Sent",
        invoice_number=f"F-{file}", issue_date=now.date(), due_date=now.date(),
    )
    sending.queue(invoice, file, "<xml/>")
    return invoice


def state(invoice):
    invoice.refresh_from_db()
    return sending.state(invoice)


def queue_again(invoice, file):
    invoice.refresh_from_db()
    sending.queue(invoice, file, "<xml/>")


def run(rounds, **changes):
    """einvoices.py itself, until it has waited that many times. It returns for how long."""
    waits = []

    def sleep(seconds):
        global now
        waits.append(seconds)
        if len(waits) == rounds:
            raise SystemExit
        now += timedelta(seconds=seconds)

    changes = {"stop": mock.Mock(side_effect=SystemExit), "new_messages": lambda seen: []} | changes
    emails.clear()
    mailbox.sent = []
    with mock.patch.multiple(einvoices, **changes), mock.patch("time.sleep", sleep):
        try:
            einvoices.main()
        except SystemExit:
            return waits


def go(*events, error=None, after=timedelta(minutes=1)):
    """One round, some time later. It returns the files sent and the emails."""
    global now
    now += after
    mailbox.error = error
    run(1, new_messages=lambda seen: events)
    mailbox.error = None
    return sorted(file for file, _ in mailbox.sent), [subject for subject, *_ in emails]


def answer(file, kind, *codes, **more):
    return file, kind, {"codes": set(codes), "message": "Why", "id": "1", "next": "sdi02@pec.fatturapa.it"} | more


def news(status):
    return [einvoices.NEWS[status][0]]


def test_taken_back():
    """Cancelled or deleted in the minute before it leaves."""
    cancelled, deleted = queued("a"), queued("b")
    cancelled.status = "Cancelled"
    cancelled.save()
    deleted.custom_fields |= {"delete": True}
    deleted.save()
    assert go() == ([], []) and not state(cancelled) and not state(deleted)


def test_refused():
    """The provider says no, for now or for good."""
    invoice = queued("c")
    for _ in range(3):
        assert go(error=later) == (["c"], []) and state(invoice)["status"] == "queued"
    assert go() == (["c"], []) and state(invoice)["status"] == "sent"
    invoice = queued("d")
    assert go(error=refused) == (["d"], news("failed")) and "554 Virus" in state(invoice)["message"]

    # Meanwhile the others are tried, and the answers and the emails about them arrive.
    other = queued("t")
    go()
    queued("u"), queued("v")
    assert go(answer("t", "NS", "00305"), error=later) == (["u", "v"], news("rejected"))
    assert "Why" in state(other)["message"]


def test_broken():
    """The connection breaks each time, so nobody knows whether the email left."""
    invoice, day, copies = queued("e"), timedelta(), 0
    while day < timedelta(hours=24):
        files, emails = go(error=broken, after=timedelta(minutes=10))
        day, copies = day + timedelta(minutes=10), copies + len(files)
        assert not emails and state(invoice)["status"] == "sending"
    assert 36 <= copies <= 48, copies
    assert go(after=timedelta(minutes=20)) == ([], news("unclear"))
    assert go(answer("e", "MC")) == ([], news("undelivered"))
    assert go(answer("e", "RC"), answer("e", "MC")) == ([], []) and state(invoice)["status"] == "delivered"

    invoice = queued("f")
    go(error=broken)
    assert go(error=refused, after=timedelta(minutes=31)) == (["f"], news("unclear")), "the first copy can be there"
    assert "554 Virus" in state(invoice)["message"]

    # The same for the second file, when the first has no answer either.
    queue_again(invoice, "w")
    go(error=broken)
    assert go(error=refused, after=timedelta(minutes=31)) == (["w"], news("unclear"))
    assert go(answer("w", "MC")) == ([], news("undelivered"))


def test_sent_twice():
    """No answer for three days, then a new file, then the answer to the first."""
    invoice = queued("g")
    go()
    assert go(after=timedelta(days=3, minutes=1)) == ([], news("unclear"))
    assert go(after=timedelta(days=1)) == ([], [])
    queue_again(invoice, "h")
    assert go(error=refused) == (["h"], news("unclear"))
    now = state(invoice)
    assert now["file"] == "g" and "554 Virus" in now["message"] and "previous" not in now

    queue_again(invoice, "i")
    assert go(answer("g", "RC")) == ([], []), "the new file must not leave"
    assert (state(invoice)["status"], state(invoice)["file"]) == ("delivered", "g")

    invoice = queued("j")
    go()
    go(after=timedelta(days=4))
    queue_again(invoice, "k")
    assert go() == (["k"], []) and state(invoice)["previous"]["file"] == "j"
    assert go(answer("j", "MC"), answer("k", "NS", "00404")) == ([], news("undelivered"))
    assert state(invoice)["file"] == "j"

    # The second is refused, for a reason of its own or because the first had arrived.
    invoice = queued("l")
    go()
    go(after=timedelta(days=4))
    queue_again(invoice, "m")
    go()
    assert go(answer("m", "NS", "00305")) == ([], news("unclear"))
    assert state(invoice)["file"] == "l" and "Why" in state(invoice)["message"]
    queue_again(invoice, "x")
    go()
    assert go(answer("x", "NS", "00404")) == ([], news("recorded"))
    assert go(answer("l", "MC")) == ([], news("undelivered"))


def test_by_hand():
    """Found on the tax agency's site before its answer came."""
    for kind, status in ("RC", "delivered"), ("MC", "undelivered"), ("NS", "rejected"):
        invoice = queued(f"y-{kind}")
        go()
        kept = {"file": f"y-{kind}", "xml": "<xml/>", "message": ""}
        sending.set_state(invoice, "recorded", by_hand=True, previous=kept, **kept)
        go(answer(f"y-{kind}", kind, *["00305"] * (kind == "NS")))
        assert state(invoice)["status"] == status
    invoice = queued("k1")
    kept = {"xml": "<xml/>", "message": ""}
    sending.set_state(invoice, "recorded", by_hand=True, file="k2", previous={"file": "k1"} | kept, **kept)
    assert go(answer("k1", "MC")) == ([], news("undelivered"))


def test_address():
    """The next one is the last that the tax agency gave, and always one of its own."""
    first, second = queued("n"), queued("o")
    go(answer("n", "RC", next="sdi08@pec.fatturapa.it"))
    go(answer("n", "RC", next="sdi08@pec.fatturapa.it"))
    go(answer("o", "NS", "00305", next="sdi09@pec.fatturapa.it"))
    assert einvoices.recipient(org) == "sdi09@pec.fatturapa.it"
    queue_again(second, "p")
    assert go()[0] == ["p"] and mailbox.sent[0][1] == "sdi09@pec.fatturapa.it"
    for wrong in ("sdi09@pec.fatturapa.it, a@pec.example.com", "sdi09@pec.fatturapa.it\n", "a@pec.example.com", ""):
        first.refresh_from_db()
        first.custom_fields[sending.FIELD]["next"] = [timezone.now().isoformat(), wrong]
        first.save()
        assert einvoices.recipient(org) == "sdi01@pec.fatturapa.it", wrong


def test_mail():
    """Only the headers of the mailbox's own provider count."""
    certified, sdi = "X-Trasporto: posta-certificata\r\n", "sdi02@pec.fatturapa.it"
    provider = f'From: "Per conto di: {sdi}" <posta-certificata@pec.example.com>\r\n'
    receipt = "From: posta-certificata@pec.example.com\r\nX-Ricevuta: accettazione\r\nX-Riferimento-Message-ID:\r\n <IT1_a.xml@pec.example.com>\r\n"

    def head(text):
        return einvoices.read_head(f"{text}\r\n".encode())

    assert head(certified + provider) == ([], sdi)
    assert head(receipt) == ([("IT1_a.xml", "accettazione", {})], "")
    for other in (
        provider, "X-Trasporto: errore\r\n" + provider, certified + receipt,
        certified + provider.replace("posta-certificata@", "someone@"),
        certified + provider.replace(sdi, "sdi02@pec.fatturapa.it.example.com"),
        certified + provider.replace(sdi, "=?utf-8?q?sdi02=40pec.fatturapa.it?="),
        receipt.replace("posta-certificata@", "someone@"),
    ):
        assert head(other) == ([], ""), other

    # Python would need a minute for these headers, which a stranger can write.
    heavy = "Content-Type: text/plain" + ";\r\n x" * 20000 + "\r\n"
    started = time.monotonic()
    assert head(certified + provider.replace(sdi, "a@pec.example.com") + heavy) == ([], "")
    assert head(certified + "From: " + '"(<;,:' * 1500 + "\r\n") == ([], "")
    assert time.monotonic() - started < 2


def test_sign_in():
    """A provider in trouble is not a wrong password."""
    replies = [
        ("smtplib.SMTP_SSL", smtplib.SMTPAuthenticationError(454, b"Later"), real_outbox, False),
        ("smtplib.SMTP_SSL", smtplib.SMTPAuthenticationError(535, b"No"), real_outbox, True),
        ("imaplib.IMAP4_SSL", imaplib.IMAP4.error(b"[UNAVAILABLE] Later"), einvoices.inbox, False),
        ("imaplib.IMAP4_SSL", imaplib.IMAP4.error(b"[AUTHENTICATIONFAILED] No"), einvoices.inbox, True),
    ]
    for library, error, sign_in, wrong in replies:
        with mock.patch(library) as connection:
            connection.return_value.login.side_effect = error
            try:
                sign_in()
            except Exception as raised:
                assert isinstance(raised, einvoices.WrongPassword) == wrong, error
            else:
                raise AssertionError(error)


def test_main():
    invoice = queued("q")
    assert run(3) == [60] * 3 and state(invoice)["status"] == "sent"
    cache["set"].assert_called_with(sending.READY, True, timeout=1200)

    # A wrong password is tried twice, because some providers lock the mailbox, and the warning
    # is repeated until it leaves.
    signed_in = mock.Mock(side_effect=einvoices.WrongPassword)
    tell = mock.Mock(side_effect=[TimeoutError, TimeoutError, None])
    assert run(9, new_messages=signed_in, tell=tell) == [600] * 3
    assert signed_in.call_count == 2 and tell.call_count == 3
    cache["delete"].assert_called_once_with(sending.READY)
    with mock.patch("imaplib.IMAP4_SSL") as connection:
        for password in ("old\nnew", "pas£word", ""):
            assert run(9, new_messages=real_new_messages, PASSWORD=password) == [600]
            assert [subject for subject, *_ in emails] == [einvoices.LOCKED_OUT[0]]
        assert not connection.called

    # The provider is away for two days: one email.
    away = mock.Mock(side_effect=ConnectionRefusedError)
    run(6 * 48, new_messages=away)
    assert [subject for subject, *_ in emails] == [einvoices.NOT_WORKING[0]]

    # Answers come in also while nothing can be sent.
    invoice = queued("z")
    go()
    queued("z2")
    run(2, new_messages=lambda seen: [answer("z", "NS", "00305")], outbox=away)
    assert [subject for subject, *_ in emails] == news("rejected")

    # An email of ours that can't leave doesn't stop the invoices.
    failed, invoice = queued("r"), queued("s")
    sending.set_state(failed, "rejected", file="r", message="", news=True)
    run(2, tell=mock.Mock(side_effect=TimeoutError))
    assert state(invoice)["status"] == "sent"
    assert go() == ([], news("rejected")) and go() == ([], []), "it must leave later, once"


mailbox, emails = Mailbox(), []
real_outbox, real_new_messages = einvoices.outbox, einvoices.new_messages
backend = type(caches["default"])
methods = [name for name in dir(backend) if not name.startswith("_") and callable(getattr(backend, name))]
with (
    transaction.atomic(),
    mock.patch.multiple(backend, **dict.fromkeys(methods, mock.DEFAULT)) as cache,
    mock.patch("django.utils.timezone.now", lambda: now),
    mock.patch.multiple(einvoices, outbox=lambda: mailbox, tell=lambda *email: emails.append(email)),
):
    org = Org.objects.create(name="Einvoices test")
    set_rls_context(org.id)
    client = Account.objects.create(name="Acme", org=org)
    with mock.patch.object(Org.objects, "all", lambda: [org]):
        for name, test in list(globals().items()):
            if name.startswith("test_"):
                test()
                Invoice.objects.filter(org=org).delete()
    # Reading a value of the cache would run what is in it, next to the password of the mailbox.
    assert {name for name in methods if cache[name].called} <= {"set", "delete", "close"}
    transaction.set_rollback(True)
