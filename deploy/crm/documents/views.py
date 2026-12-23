"""The pages where Riccardo writes, changes and accepts quotes, and makes the electronic invoices.

They work on BottleCRM's own records. BottleCRM creates estimates but has no page to change, delete
or accept one, or to open its PDF. Nothing here emails anyone: the PDF is sent by hand.
"""

from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import wraps

from common.permissions import is_org_admin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone, translation
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_POST, require_safe
from invoices.models import Estimate, Invoice, InvoiceLineItem
from invoices.pdf import generate_estimate_pdf
from projects.models import Project
from rest_framework.exceptions import APIException
from rest_framework_simplejwt.authentication import JWTAuthentication

from documents import fatturapa, sending
from documents import texts as standard
from documents.fatturapa import STAMP, STAMP_ABOVE, STAMP_NAME
from documents.forms import AcceptForm, IssueForm, LineFormSet, QuoteForm, TextsForm
from documents.numbers import DRAFT, out_of_order, quote_number, typed_fields
from documents.templatetags.documents import price

KINDS = {"progetto": "Progetto", "ore": "Pacchetto ore"}
STATUSES = {
    "Draft": "Bozza",
    "Sent": "Inviato",
    "Viewed": "Inviato",
    "Accepted": "Accettato",
    "Declined": "Rifiutato",
    "Expired": "Scaduto",
}
COPIED = [
    "title",
    "account",
    "contact",
    "currency",
    "introduction",
    "terms",
    "discount_type",
    "discount_value",
]


def page(view):
    """Only for the signed-in owner, whose session crm-frontend sends as a bearer token."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        try:
            signed_in = JWTAuthentication().authenticate(request)
        except APIException:
            signed_in = None
        if not signed_in or not is_org_admin(getattr(request, "profile", None)):
            raise PermissionDenied
        request.user = signed_in[0]
        with translation.override("it"):
            return view(request, *args, **kwargs)

    return wrapped


def find(request, pk, lock=False):
    quotes = Estimate.objects.filter(org=request.org)
    quote = get_object_or_404(quotes.select_for_update() if lock else quotes, pk=pk)
    quote.kind = kind_of(quote)
    return quote


def kind_of(quote):
    return "ore" if quote.custom_fields.get("kind") == "ore" else "progetto"


def on_offer(quote):
    """The lines that count for the price: all of them, or only the option that was chosen."""
    lines = list(quote.line_items.all())
    chosen = quote.custom_fields.get("chosen")
    return [line for line in lines if str(line.pk) == chosen] or lines


def amount(quote):
    """1.800 €, or from the cheapest option to the dearest."""
    if not quote.custom_fields.get("options"):
        return price(quote.total_amount, quote.currency)
    prices = sorted(line.net_amount for line in on_offer(quote)) or [0]
    return " – ".join(price(one, quote.currency) for one in dict.fromkeys([prices[0], prices[-1]]))


@page
@require_safe
def quotes(request):
    rows = Estimate.objects.filter(org=request.org).select_related("account")
    rows = list(rows.prefetch_related("line_items"))
    for row in rows:
        row.kind_name, row.amount = KINDS[kind_of(row)], amount(row)
        row.status_name = "Scaduto" if row.is_expired else STATUSES[row.status]
    return render(request, "documents/list.html", {"quotes": rows, "kinds": KINDS})


def write(request, quote):
    """The form of a new or an open quote."""
    form = QuoteForm(request.POST or None, instance=quote)
    lines = LineFormSet(request.POST or None, instance=quote, prefix="lines")
    if request.method == "POST" and form.is_valid() and lines.is_valid():
        if form.cleaned_data["discount_value"] > lines.total():
            form.add_error("discount_value", "Lo sconto supera il totale.")
        else:
            with transaction.atomic():
                form.save()
                lines.save()
                for order, line in enumerate(lines.forms):
                    quote.line_items.filter(pk=line.instance.pk).update(order=order)
                quote.recalculate_totals()
                quote.save()
            return redirect("quote", quote.pk)
    context = {
        "quote": quote,
        "saved": not quote._state.adding,
        "form": form,
        "lines": lines,
        "kind_name": KINDS[quote.kind],
        "status_name": STATUSES[quote.status],
    }
    return render(request, "documents/edit.html", context)


@page
def new(request, kind):
    if kind not in KINDS:
        raise Http404
    today = timezone.localdate()
    quote = Estimate(
        org=request.org,
        currency=request.org.default_currency or "EUR",
        issue_date=today,
        expiry_date=today + timedelta(days=30),
        terms=standard.load(request.org)[kind],
        custom_fields={"kind": kind},
        public_link_enabled=False,  # Cloudflare Access would keep it closed to the client.
    )
    quote.kind = kind
    return write(request, quote)


@page
def quote(request, pk):
    quote = find(request, pk)
    if quote.status != "Accepted":
        return write(request, quote)
    if request.method == "POST":
        raise PermissionDenied
    chosen = on_offer(quote)[0] if quote.custom_fields.get("options") else None
    context = {
        "quote": quote,
        "kind_name": KINDS[quote.kind],
        "amount": amount(quote),
        "chosen": chosen,
    }
    return render(request, "documents/accepted.html", context)


@page
@require_safe
def pdf(request, pk):
    quote = find(request, pk)
    name = f"Preventivo {quote.estimate_number}.pdf".replace("/", "-")
    return HttpResponse(
        generate_estimate_pdf(quote),
        content_type="application/pdf",
        headers={"Content-Disposition": content_disposition_header(False, name)},
    )


@page
@require_POST
def duplicate(request, pk):
    quote = find(request, pk)
    lines = list(quote.line_items.all())
    today = timezone.localdate()
    with transaction.atomic():
        copy = Estimate(
            org=request.org,
            issue_date=today,
            expiry_date=today + timedelta(days=30),
            public_link_enabled=False,
            custom_fields={k: v for k, v in quote.custom_fields.items() if k != "chosen"},
            **{name: getattr(quote, name) for name in COPIED},
        )
        copy.estimate_number = quote_number(copy)
        copy.save()
        for line in lines:
            line.pk, line.estimate, line._state.adding = None, copy, True
            line.save()
        copy.save()
    return redirect("quote", copy.pk)


@page
@require_POST
def delete(request, pk):
    find(request, pk).delete()
    return redirect("quotes")


@page
@require_POST
def set_status(request, pk, status):
    statuses = {"bozza": "Draft", "inviato": "Sent", "rifiutato": "Declined"}
    with transaction.atomic():
        quote = find(request, pk, lock=True)
        if status not in statuses or quote.status == "Accepted":
            raise Http404
        quote.status = statuses[status]
        now = timezone.now()
        quote.sent_at = None if status == "bozza" else quote.sent_at or now
        quote.declined_at = now if status == "rifiutato" else None
        quote.save(update_fields=["status", "sent_at", "declined_at", "updated_at"])
    return redirect("quote", quote.pk)


@page
def accept(request, pk):
    """Ask for the dates, then make the project and its invoices, once."""
    with transaction.atomic():
        quote = find(request, pk, lock=True)
        if quote.status == "Accepted" or not quote.account_id:
            return redirect("quote", quote.pk)
        hours = quote.kind == "ore"
        today = timezone.localdate()
        month = timedelta(days=30)
        initial = {"start": today, "delivery": today + month, "days": 30, "stamp": True}
        options = quote.custom_fields.get("options") and list(quote.line_items.all())
        form = AcceptForm(
            request.POST or None,
            hours=hours,
            options=options,
            currency=quote.currency,
            initial=initial,
        )
        if request.method == "POST" and form.is_valid():
            data = form.cleaned_data
            if option := data.pop("option", None):
                quote.custom_fields = quote.custom_fields | {"chosen": option}
            start_work(quote, request.profile, **data)
            return redirect("quote", quote.pk)
    half = first_half(quote.total_amount)
    context = {
        "quote": quote,
        "form": form,
        "amount": amount(quote),
        "halves": [half, quote.total_amount - half],
    }
    return render(request, "documents/accept.html", context)


def first_half(total):
    return (total / 2).quantize(Decimal("0.01"), ROUND_HALF_UP)


def start_work(quote, profile, stamp, days, start=None, delivery=None):
    hours, lines, total = quote.kind == "ore", on_offer(quote), quote.total_amount
    today, wait = timezone.localdate(), timedelta(days=days)
    if quote.custom_fields.get("chosen"):
        total = lines[0].net_amount
    project = Project.objects.create(
        org=quote.org,
        name=quote.title,
        account=quote.account,
        currency=quote.currency,
        billing_type="fixed_fee",
        budget_amount=total,
        budget_hours=sum(line.quantity for line in lines) if hours else None,
        start_date=start,  # Hours start when they are paid, so nobody knows yet.
        due_date=delivery,
        created_by=profile.user,
    )
    project.assigned_to.add(profile)

    source = f"{quote.title}, preventivo n. {quote.estimate_number}"
    if hours:
        issued = [("Pacchetto ore", total, today)]
    else:
        half = first_half(total)
        issued = [
            ("Acconto del 50% all'avvio dei lavori", half, start),
            ("Saldo del 50% alla consegna", total - half, delivery),
        ]
    for title, amount, issue_date in issued:
        if not amount:
            continue
        invoice = Invoice.objects.create(
            org=quote.org,
            invoice_title=title,
            account=quote.account,
            contact=quote.contact,
            project=project,
            currency=quote.currency,
            issue_date=issue_date,
            due_date=issue_date + wait,
            payment_terms="CUSTOM",
            # As payments.py leaves them, so that nothing is ever sent to the client.
            reminder_enabled=False,
            public_link_enabled=False,
        )
        rows = [(title, source, 1, amount)]
        if hours and not quote.discount_amount:
            rows = [(line.name, source, line.quantity, line.unit_price) for line in lines]
        if stamp and amount > STAMP_ABOVE:
            rows.append((STAMP_NAME, "", 1, STAMP))
        for order, (name, description, quantity, price) in enumerate(rows):
            InvoiceLineItem.objects.create(
                invoice=invoice,
                org=quote.org,
                name=name,
                description=description,
                quantity=quantity,
                unit_price=price,
                order=order,
            )
        invoice.save()  # The totals follow the lines while it is a draft.
        invoice.assigned_to.add(profile)
        invoice.status, invoice.sent_at = "Sent", timezone.now()
        invoice.save()

    quote.project = project
    quote.status, quote.accepted_at = "Accepted", timezone.now()
    quote.save(
        update_fields=["project", "status", "accepted_at", "custom_fields", "updated_at"]
    )


def find_invoice(request, pk):
    """The invoice, locked, with what was just typed in its fields and payments.py has yet to see."""
    found = get_object_or_404(Invoice.objects.select_for_update(), org=request.org, pk=pk)
    found.sending = sending.state(found)
    if found.status not in ("Paid", "Cancelled"):
        new = {}
        if not sending.is_issued(found):
            standard.name_in_italian(found, new)
        if new := new | typed_fields(found):
            for name, value in new.items():
                setattr(found, name, value)
            found.save(update_fields=[*new, "updated_at"])
    return found


@page
def invoice(request, pk):
    """What the electronic invoice still needs, and the number and dates it is issued with."""
    with transaction.atomic():
        invoice = find_invoice(request, pk)
        form = IssueForm(request.POST or None, invoice=invoice)
        if request.method == "POST" and sending.is_issued(invoice):
            raise PermissionDenied
        if request.method == "POST" and form.is_valid():
            # As if typed in the invoice's fields, which payments.py applies every minute.
            invoice.custom_fields = invoice.custom_fields | {
                key: str(value) for key, value in form.cleaned_data.items()
            }
            for name, value in typed_fields(invoice).items():
                setattr(invoice, name, value)
            invoice.save()
            return redirect("invoice", invoice.pk)
    problems = fatturapa.problems(invoice)
    context = {
        "invoice": invoice,
        "form": form,
        "problems": problems,
        "other": out_of_order(invoice),
        "late": (timezone.localdate() - invoice.issue_date).days > fatturapa.DAYS_TO_SEND,
        "client": fatturapa.client(invoice.account),
        "sent": invoice.sending,
        "issued": sending.is_issued(invoice),
        "ready": sending.is_ready(),
        "recordable": recordable(invoice),
        "at": invoice.sending.get("at") and datetime.fromisoformat(invoice.sending["at"]),
        "site": "https://ivaservizi.agenziaentrate.gov.it/portale/",
    }
    return render(request, "documents/invoice.html", context)


@page
@require_safe
def invoice_xml(request, pk):
    with transaction.atomic():
        invoice = find_invoice(request, pk)
    if sending.is_issued(invoice) and "xml" in invoice.sending:
        name, xml = invoice.sending["file"], invoice.sending["xml"]
    elif fatturapa.problems(invoice):
        return redirect("invoice", pk)
    else:
        name, xml = fatturapa.file(invoice)
    return HttpResponse(
        xml,
        content_type="application/xml",
        headers={"Content-Disposition": content_disposition_header(True, name)},
    )


def recordable(invoice):
    """Whether it can be with the tax agency already, also when MyCRM can't make its file."""
    final = not invoice.invoice_number.startswith(DRAFT) and invoice.status != "Cancelled"
    return final and invoice.issue_date <= timezone.localdate()


@page
@require_POST
def invoice_send(request, pk, step):
    """Queue the file for einvoices.py, take it back, or note what the tax agency's site shows."""
    with transaction.atomic():
        invoice = find_invoice(request, pk)
        now = invoice.sending.get("status")
        if step == "ferma" and now == sending.QUEUED:
            sending.take_back(invoice)
        elif step == "registrata" and (now == sending.UNCLEAR or not sending.is_issued(invoice)):
            # Found on the site after no answer came, or issued there by hand.
            if now == sending.UNCLEAR:
                kept = {key: invoice.sending[key] for key in ("file", "xml", "message")}
                previous = invoice.sending.get("previous", kept)
                sending.set_state(invoice, sending.RECORDED, by_hand=True, previous=previous, **kept)
            elif recordable(invoice):
                sending.set_state(invoice, sending.RECORDED, by_hand=True)
        elif step == "annulla" and now == sending.RECORDED:
            sending.take_back(invoice)
        elif step == "invia" and (now == sending.UNCLEAR or not sending.is_issued(invoice)):
            if request.POST.get("checked") and sending.is_ready() and not fatturapa.problems(invoice):
                name, xml = fatturapa.file(invoice)
                sending.queue(invoice, name, xml.decode())
    return redirect("invoice", pk)


@page
def texts(request):
    form = TextsForm(request.POST or None, initial=standard.load(request.org))
    if request.method == "POST" and form.is_valid():
        standard.save(request.org, form.cleaned_data)
        return redirect("quotes")
    return render(request, "documents/texts.html", {"form": form})
