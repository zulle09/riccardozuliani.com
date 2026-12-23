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
org.save(update_fields=["default_currency", "timezone"])

off = [key for key in KEYS if key not in KEEP]
admin = Profile.objects.filter(org=org, role="ADMIN", is_active=True).first()
errors = change_modules(org, admin, {"off": off, "order": KEEP + off})
if errors:
    raise SystemExit(f"BottleCRM refused: {errors}")

# BottleCRM can neither move an invoice's due date nor delete an invoice. payments.py does both,
# when it finds these filled in on the invoice's page.
fields = [("due_on", "Scadenza", "date"), ("delete", "Elimina questa fattura", "checkbox")]
for order, (key, label, kind) in enumerate(fields):
    CustomFieldDefinition.objects.update_or_create(
        org=org,
        target_model="Invoice",
        key=key,
        defaults={"label": label, "field_type": kind, "display_order": order},
    )
print(f"Done. Sections left in the menu: {', '.join(KEEP)}.")
