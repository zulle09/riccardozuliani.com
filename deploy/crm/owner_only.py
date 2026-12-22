"""BottleCRM's settings, plus one rule: only OWNER_EMAIL can sign in.

BottleCRM has no setting to turn sign-up off. `crm-backend`, the container that answers sign-ins,
loads this file in place of `crm.settings`. Every way in saves one of the records below before it
gives access, so refusing to save them for anyone else (the API answers 403) means no sign-in
email, no new account, no session and no invited colleague, with an emailed link, a code or Google.
"""

import os

from crm.settings import *
from django.apps import AppConfig

OWNER_EMAIL = os.environ["OWNER_EMAIL"].strip().lower()
INSTALLED_APPS = [*INSTALLED_APPS, "owner_only.OwnerOnly"]


class OwnerOnly(AppConfig):
    name = "owner_only"

    def ready(self):
        from django.apps import apps
        from django.db.models.signals import pre_save

        # An existing account is saved too at each sign-in, to note the time.
        for model in ("User", "MagicLinkToken"):
            pre_save.connect(refuse_others, sender=apps.get_model("common", model))
        # Sign-in codes for clients, to a support portal that is not used here.
        pre_save.connect(refuse, sender=apps.get_model("common", "PortalLoginToken"))


def refuse(**kwargs):
    from django.core.exceptions import PermissionDenied

    raise PermissionDenied("Only the owner of this CRM can sign in.")


def refuse_others(instance, **kwargs):
    if instance.email.strip().lower() != OWNER_EMAIL:
        refuse()
