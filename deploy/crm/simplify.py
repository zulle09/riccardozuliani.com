"""Cuts BottleCRM down to requests, clients, projects and payments. Run once, when the organization exists.

It only changes settings that the CRM's own Settings pages can change back.
"""

import django

django.setup()

from common.models import CustomFieldDefinition, Org, Profile
from common.module_settings import change_modules
from common.modules import KEYS
from common.tasks import set_rls_context

KEEP = ["leads", "projects", "invoices"]

org = Org.objects.first()
if org is None:
    raise SystemExit("Sign in to the CRM and create the organization first.")
set_rls_context(org.id)

org.default_currency = "EUR"
org.timezone = "Europe/Rome"
# F-2027-001, to which documents/numbers.py adds the client: F-2027-001-ACM.
org.invoice_number_prefix, org.number_date_part, org.number_padding = "F-", "YEAR", 3
org.save()

off = [key for key in KEYS if key not in KEEP]
admin = Profile.objects.filter(org=org, role="ADMIN", is_active=True).first()
errors = change_modules(org, admin, {"off": off, "order": KEEP + off})
if errors:
    raise SystemExit(f"BottleCRM refused: {errors}")

# BottleCRM can neither change an invoice's number and dates nor delete an invoice. payments.py
# does both, when it finds these filled in on the invoice's page. The number and the date must be
# those of the electronic invoice, which needs the client's tax data one by one.
fields = [
    ("Invoice", "number", "Numero", "text"),
    ("Invoice", "issued_on", "Data", "date"),
    ("Invoice", "due_on", "Scadenza", "date"),
    ("Invoice", "delete", "Elimina questa fattura", "checkbox"),
    ("Account", "vat", "Partita IVA", "text"),
    ("Account", "cf", "Codice fiscale", "text"),
    ("Account", "sdi", "Codice destinatario", "text"),
    ("Account", "pec", "PEC", "text"),
]
CustomFieldDefinition.objects.filter(org=org, target_model="Account", key="tax_id").delete()
for order, (model, key, label, kind) in enumerate(fields):
    CustomFieldDefinition.objects.update_or_create(
        org=org,
        target_model=model,
        key=key,
        defaults={"label": label, "field_type": kind, "display_order": order},
    )
print(f"Done. Sections left in the menu: {', '.join(KEEP)}.")
