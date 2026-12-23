"""How far the electronic invoice has got, kept with the invoice in the CRM.

The page of an invoice puts the finished file in the queue. einvoices.py, the only one with the
password of the certified mailbox (PEC), sends it to the tax agency's Sistema di Interscambio (SdI)
and writes here what comes back.
"""

from common.models import CustomFieldDefinition
from django.core.cache import cache
from django.utils import timezone

FIELD = "einvoice"
READY = "einvoices:ready"  # einvoices.py keeps this in the cache while it can use the mailbox.

QUEUED = "queued"  # It can still be taken back.
SENDING = "sending"  # Given to the mailbox's provider, which hasn't confirmed yet.
SENT = "sent"  # The provider took it. Now the SdI has up to five days to answer.
UNCLEAR = "unclear"  # No answer, or a doubtful one: only the tax agency's site can tell.
DELIVERED = "delivered"
UNDELIVERED = "undelivered"  # Valid all the same: the client finds it on the tax agency's site.
RECORDED = "recorded"  # The tax agency has it, as Riccardo saw there or as the SdI said.
REJECTED = "rejected"  # By the SdI: as if never issued.
FAILED = "failed"  # It never left the mailbox.

WAITING = {SENDING, SENT, UNCLEAR}
ISSUED = WAITING | {QUEUED, DELIVERED, UNDELIVERED, RECORDED}


def state(invoice):
    return (invoice.custom_fields or {}).get(FIELD) or {}


def is_issued(invoice):
    """Whether its number, date and amounts are, or may be, those of a real electronic invoice."""
    return state(invoice).get("status") in ISSUED


def set_state(invoice, status, **details):
    """Save it on an invoice that the caller has locked. What isn't in `details` is forgotten."""
    # BottleCRM throws away what it has no definition for, and shows the inactive ones only in its
    # settings.
    CustomFieldDefinition.objects.get_or_create(
        org=invoice.org,
        target_model="Invoice",
        key=FIELD,
        defaults={"label": "Fattura elettronica (non eliminare)", "field_type": "textarea", "is_active": False},
    )
    new = {"status": status, "at": timezone.now().isoformat(), **next_address(invoice), **details}
    save(invoice, (invoice.custom_fields or {}) | {FIELD: new})


def queue(invoice, name, xml):
    """Ready to leave. An earlier file without a clear answer stays with it: it may have arrived."""
    now = state(invoice)
    earlier = {key: now[key] for key in ("file", "xml", "message")} if now.get("status") == UNCLEAR else None
    set_state(invoice, QUEUED, file=name, xml=xml, **({"previous": earlier} if earlier else {}))


def take_back(invoice, **details):
    """Forget the file in the queue, or the mark that it arrived."""
    if previous := state(invoice).get("previous"):
        set_state(invoice, UNCLEAR, **previous | details)
    else:
        save(invoice, (invoice.custom_fields or {}) | {FIELD: next_address(invoice)})


def next_address(invoice):
    """The tax agency's address for the next invoice, if an answer about this one gave it."""
    return {"next": state(invoice)["next"]} if "next" in state(invoice) else {}


def save(invoice, fields):
    invoice.custom_fields = fields
    invoice.save(update_fields=["custom_fields", "updated_at"])


def is_ready():
    return bool(cache.get(READY))
