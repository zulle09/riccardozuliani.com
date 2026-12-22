"""Deletes website requests once the periods promised in the privacy notice have passed.

Runs once a day in BottleCRM's own image (the `crm-retention` service). Only leads tied to the
website's lead webhook are touched. The periods must match `privacySections` in
src/data/profile.ts; the title prefix and the "Verified" line must match
deploy/contact-intake/server.mjs.
"""

import os
from datetime import timedelta

import django

django.setup()

from django.db.models import Q
from django.utils import timezone

from common.models import PortalAccessToken
from common.portal_tokens import resolve_portal_org
from common.tasks import set_rls_context
from leads.models import Lead, LeadIntake

UNVERIFIED_PREFIX = "[Unverified] "
UNVERIFIED_DAYS = 30
REQUEST_DAYS = 730


def main():
    webhook_id = os.environ.get("LEAD_WEBHOOK_ID", "")
    if not webhook_id:
        print("retention: LEAD_WEBHOOK_ID is empty, nothing to do")
        return
    org_id = resolve_portal_org(webhook_id, PortalAccessToken.LEAD_INTAKE)
    if org_id is None:
        raise SystemExit("retention: LEAD_WEBHOOK_ID is not a webhook of this CRM")
    set_rls_context(org_id)

    now = timezone.now()
    # "assigned" is the status of a lead nobody has worked on yet.
    unverified = Q(
        title__startswith=UNVERIFIED_PREFIX,
        status="assigned",
        last_enquiry_at__lt=now - timedelta(days=UNVERIFIED_DAYS),
    )
    old = Q(updated_at__lt=now - timedelta(days=REQUEST_DAYS))
    website = Lead.objects.filter(
        org_id=org_id, external_source=f"intake:{webhook_id}"
    )
    # A repeat enquiry joins the existing lead and leaves its title alone, so a lead that started
    # unverified can hold a verified request.
    has_verified = website.filter(interactions__body__contains="\nVerified: yes")
    expired = website.filter(old) | website.filter(unverified).exclude(
        pk__in=has_verified.values("pk")
    )
    count = 0
    for lead in expired.distinct():
        lead.delete()
        count += 1

    # The webhook's own log keeps a copy of each request. BottleCRM drops copies older than
    # 30 days only when the next request arrives, which on a quiet site can take long.
    LeadIntake.objects.get(pk=webhook_id, org_id=org_id).drop_old_events()
    print(f"retention: {count} expired requests deleted")


main()
