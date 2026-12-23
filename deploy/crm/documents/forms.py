from accounts.models import Account
from contacts.models import Contact
from django import forms
from django.core.validators import MinValueValidator
from django.db.models import Q
from django.utils import timezone
from invoices.models import Estimate, EstimateLineItem, Invoice

from documents.numbers import count, dated, invoice_number, issued_now, letters, quote_number
from documents.templatetags.documents import price


def day(**attrs):
    return forms.DateInput(format="%Y-%m-%d", attrs={"type": "date", **attrs})


def text(rows, **attrs):
    return forms.Textarea(attrs={"rows": rows, **attrs})


def clients(org):
    """[("account:contact", "Officine Esempio, Anna Bianchi")], each client also without a contact."""
    choices = []
    for account in Account.objects.filter(org=org, is_active=True).order_by("name"):
        people = Contact.objects.filter(Q(account=account) | Q(account_contacts=account))
        for contact in people.distinct().order_by("first_name", "last_name"):
            name = f"{contact.first_name} {contact.last_name}".strip()
            choices.append((f"{account.pk}:{contact.pk}", f"{account.name}, {name}"))
        choices.append((f"{account.pk}:", f"{account.name}, senza referente"))
    return choices


class QuoteForm(forms.ModelForm):
    client = forms.ChoiceField(label="Cliente e referente")
    # Kept in the estimate's custom fields, because BottleCRM has no place for them.
    discount_reason = forms.CharField(
        label="Motivo dello sconto",
        required=False,
        max_length=60,
        widget=forms.TextInput(attrs={"placeholder": "sconto primo cliente"}),
    )
    options = forms.BooleanField(
        label="Sono opzioni: il cliente ne sceglie una", required=False
    )
    EXTRA = ["discount_reason", "options"]

    class Meta:
        model = Estimate
        fields = [
            "estimate_number",
            "title",
            "issue_date",
            "expiry_date",
            "introduction",
            "discount_value",
            "terms",
        ]
        labels = {
            "estimate_number": "Numero",
            "title": "Titolo",
            "issue_date": "Data",
            "expiry_date": "Valido fino al",
            "introduction": "Descrizione breve",
            "discount_value": "Sconto in euro",
            "terms": "Una per riga",
        }
        help_texts = {"estimate_number": "Vuoto: il prossimo, con la sigla del cliente."}
        widgets = {
            "issue_date": day(),
            "expiry_date": day(),
            "introduction": text(3),
            "discount_value": forms.NumberInput(attrs={"min": 0, "step": "0.01"}),
            "terms": text(12),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["estimate_number"].required = False
        quote = self.instance
        self.fields["client"].choices = [("", "Scegli"), *clients(quote.org)]
        if quote.account_id:
            self.initial["client"] = f"{quote.account_id}:{quote.contact_id or ''}"
        for name in self.EXTRA:
            self.initial[name] = quote.custom_fields.get(name, "")

    def clean_estimate_number(self):
        number = self.cleaned_data["estimate_number"].strip()
        same = Estimate.objects.filter(org=self.instance.org, estimate_number=number)
        if number and same.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Un altro preventivo ha già questo numero.")
        return number

    def clean_discount_value(self):
        discount = self.cleaned_data["discount_value"]
        if discount < 0:
            raise forms.ValidationError("Lo sconto si scrive senza il segno meno.")
        return discount

    def clean(self):
        data = super().clean()
        issued, expires = data.get("issue_date"), data.get("expiry_date")
        if issued and expires and expires < issued:
            self.add_error("expiry_date", "È prima della data del preventivo.")
        if data.get("options") and data.get("discount_value"):
            self.add_error("discount_value", "Con le opzioni, scrivi il prezzo già scontato.")
        return data

    def save(self, commit=True):
        quote = self.instance
        account, _, contact = self.cleaned_data["client"].partition(":")
        before = letters(quote.account)
        quote.account_id, quote.contact_id = account, contact or None
        if not quote.estimate_number:
            quote.estimate_number = quote_number(quote)
        elif quote.estimate_number.endswith(f"-{before}"):
            quote.estimate_number = quote.estimate_number.removesuffix(before) + letters(quote.account)
        quote.discount_type = "FIXED"
        quote.custom_fields = quote.custom_fields | {
            name: self.cleaned_data[name] for name in self.EXTRA
        }
        # BottleCRM marks a quote as expired once a day. A later date opens it again.
        if quote.status == "Expired" and not (
            quote.expiry_date and quote.expiry_date < timezone.localdate()
        ):
            quote.status = "Sent" if quote.sent_at else "Draft"
        return super().save(commit)


class Lines(forms.CharField):
    """A line break counts as one character, as it does while typing."""

    def to_python(self, value):
        return super().to_python(value).replace("\r\n", "\n")


class LineForm(forms.ModelForm):
    class Meta:
        model = EstimateLineItem
        fields = ["name", "description", "quantity", "unit_price"]
        labels = {
            "name": "Voce",
            "description": "Cosa comprende",
            "quantity": "Quantità",
            "unit_price": "Prezzo",
        }
        field_classes = {"description": Lines}
        widgets = {
            "description": text(3, maxlength=500),
            "quantity": forms.NumberInput(attrs={"min": 0, "step": "0.01"}),
            "unit_price": forms.NumberInput(attrs={"min": 0, "step": "0.01"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].required = True
        self.initial["quantity"] = str(self.instance.quantity).removesuffix(".00")
        for name in ("quantity", "unit_price"):
            self.fields[name].validators.append(MinValueValidator(0))


class LineFormSet(
    forms.inlineformset_factory(
        Estimate, EstimateLineItem, form=LineForm, extra=0, min_num=1, validate_min=True
    )
):
    default_error_messages = {"too_few_forms": "Serve almeno una voce."}

    def total(self):
        return sum(
            form.cleaned_data["quantity"] * form.cleaned_data["unit_price"]
            for form in self.forms
            if form not in self.deleted_forms and form.cleaned_data
        )


class AcceptForm(forms.Form):
    """When an accepted quote gets paid: a project in two halves, a package of hours at once."""

    option = forms.ChoiceField(label="Opzione scelta", widget=forms.RadioSelect)
    start = forms.DateField(label="Avvio dei lavori", widget=day())
    delivery = forms.DateField(label="Consegna prevista", widget=day())
    days = forms.IntegerField(label="Giorni per pagare", min_value=0, max_value=365)
    stamp = forms.BooleanField(
        label="Aggiungi 2 € di marca da bollo alle fatture sopra 77,47 €", required=False
    )

    def __init__(self, *args, hours, options, currency, **kwargs):
        super().__init__(*args, **kwargs)
        if hours:
            del self.fields["start"], self.fields["delivery"]
        if options:
            self.fields["option"].choices = [
                (str(line.pk), f"{line.name}, {price(line.net_amount, currency)}")
                for line in options
            ]
        else:
            del self.fields["option"]

    def clean(self):
        data = super().clean()
        if "delivery" in data and "start" in data and data["delivery"] < data["start"]:
            self.add_error("delivery", "È prima dell'avvio dei lavori.")
        return data


class IssueForm(forms.Form):
    """The number and dates an invoice is issued with, named like the fields of its page."""

    number = forms.CharField(label="Numero", max_length=20, required=False)
    issued_on = forms.DateField(label="Data", widget=day())
    due_on = forms.DateField(label="Scadenza", widget=day())

    def __init__(self, *args, invoice, **kwargs):
        super().__init__(*args, **kwargs)
        self.invoice = invoice
        self.initial = issued_now(invoice)

    def clean_number(self):
        number = self.cleaned_data["number"]
        same = Invoice.objects.filter(org=self.invoice.org, invoice_number=number)
        if same.exclude(pk=self.invoice.pk).exists():
            raise forms.ValidationError("Un'altra fattura ha già questo numero.")
        return number

    def clean_issued_on(self):
        issued = self.cleaned_data["issued_on"]
        if issued > timezone.localdate():
            raise forms.ValidationError("Una fattura non può avere una data futura.")
        if issued.year < 2000:
            raise forms.ValidationError("Controlla l'anno.")
        return issued

    def clean(self):
        data = super().clean()
        issued, due = data.get("issued_on"), data.get("due_on")
        if issued and due and due < issued:
            self.add_error("due_on", "È prima della data della fattura.")
        number = data.get("number")
        if issued and number == "":
            data["number"] = invoice_number(dated(self.invoice, issued))
        elif issued and number and (counted := count(number)) and counted[0] != issued.year:
            self.add_error(
                "number", f"Non è del {issued.year}: cancellalo e la fattura prende il prossimo."
            )
        return data


class TextsForm(forms.Form):
    progetto = forms.CharField(
        label="Condizioni dei progetti",
        required=False,
        widget=text(8),
        help_text="Una per riga, come «Compresi: 60 giorni di garanzia». «Come confermare» va nel riquadro verde; le righe vuote dopo i due punti non compaiono.",
    )
    ore = forms.CharField(
        label="Condizioni dei pacchetti ore",
        required=False,
        widget=text(8),
        help_text="Vengono copiate in ogni nuovo preventivo, dove puoi cambiarle.",
    )
    tax_note = forms.CharField(
        label="Nota fiscale",
        required=False,
        widget=text(2),
        help_text="Sotto gli importi di preventivi e fatture.",
    )
    payment_details = forms.CharField(
        label="Dati per il pagamento",
        required=False,
        widget=text(3),
        help_text="Solo sulle fatture, una riga per dato, come «IBAN: IT…».",
    )
