"""Deletes website requests once the periods promised in the privacy notice have passed.

Runs once a day in BottleCRM's own image (the `crm-retention` service). Only leads tied to the
website's lead webhook are deleted. What BottleCRM leaves behind is cleared for every deleted
lead, client, deal, project, task and invoice, also the ones deleted by hand. The periods must
match `privacySections` in src/data/profile.ts and deploy/contact-intake/server.mjs, which also
sets the title prefix and the "Verificata" and "Ricevuta" lines.
"""

import os
from datetime import timedelta

import django

django.setup()

from accounts.models import Account
from automation.models import AutomationRun
from contacts.models import Contact
from django.contrib.contenttypes.models import ContentType
from django.db.models import Q
from django.utils import timezone

from common.models import (
    Activity,
    Attachments,
    Comment,
    CommentFiles,
    Notification,
    PortalAccessToken,
)
from common.portal_tokens import resolve_portal_org
from common.tasks import set_rls_context
from invoices.models import Invoice
from leads.models import Lead, LeadIntake, LeadIntakeEvent
from opportunity.models import Opportunity
from projects.models import Project
from tasks.models import Task

UNVERIFIED_PREFIX = "[Non verificata] "
UNVERIFIED_DAYS = 30
REQUEST_DAYS = 730

# What can hold a person's details, by the name BottleCRM's automation log uses for it.
RECORDS = {
    "lead": Lead,
    "account": Account,
    "contact": Contact,
    "deal": Opportunity,
    "project": Project,
    "task": Task,
    "invoice": Invoice,
}


def delete_leftovers(org_id, webhook_id, now):
    """Clear what still names or quotes a person once their record is gone.

    BottleCRM links these rows to a record by its id alone, so deleting the record keeps them.
    """
    leftovers = []
    for key, model in RECORDS.items():
        existing = model.objects.filter(org_id=org_id).values("pk")
        on_records = {
            "org_id": org_id,
            "content_type": ContentType.objects.get_for_model(model),
        }
        comments = Comment.objects.filter(**on_records).exclude(object_id__in=existing)
        attachments = Attachments.objects.filter(**on_records).exclude(
            object_id__in=existing
        )
        for row in CommentFiles.objects.filter(comment__in=comments):
            row.comment_file.delete(save=False)
        for row in attachments:
            row.attachment.delete(save=False)

        of_records = {"org_id": org_id, "entity_type": model.__name__}
        leftovers += [
            comments,
            attachments,
            Notification.objects.filter(**of_records).exclude(entity_id__in=existing),
            Activity.objects.filter(**of_records).exclude(entity_id__in=existing),
            AutomationRun.objects.filter(org_id=org_id, object_key=key).exclude(
                record_id__in=existing
            ),
        ]
    # The webhook's log keeps a copy of each request. A day's grace, because a repeated
    # delivery is recognized by its row here.
    leftovers.append(
        LeadIntakeEvent.objects.filter(
            org_id=org_id,
            intake_id=webhook_id,
            lead=None,
            received_at__lt=now - timedelta(days=1),
        )
    )
    return sum(rows.delete()[0] for rows in leftovers)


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
    # The text ends with the lines contact-intake adds; anything above them is the sender's own.
    has_verified = website.filter(
        interactions__body__regex=r"\nVerificata: sì\nRicevuta: [^\n]*$"
    )
    expired = website.filter(old) | website.filter(unverified).exclude(
        pk__in=has_verified.values("pk")
    )
    count = 0
    for lead in expired.distinct():
        lead.delete()
        count += 1

    leftovers = delete_leftovers(org_id, webhook_id, now)

    # BottleCRM drops log rows older than 30 days only when the next request arrives, which on
    # a quiet site can take long.
    LeadIntake.objects.get(pk=webhook_id, org_id=org_id).drop_old_events()
    print(
        f"retention: {count} expired requests deleted, {leftovers} leftovers cleared"
    )


main()
