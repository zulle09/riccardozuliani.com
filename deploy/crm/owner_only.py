"""BottleCRM's settings, plus one rule, only OWNER_EMAIL can sign in, and the app in documents/.

BottleCRM has no setting to turn sign-up off. `crm-backend`, the container that answers sign-ins,
loads this file in place of `crm.settings`. For any other address it refuses to save the records
that sign-in and invitations need (the API answers 403), so no email goes out and no account is
made, with a link, a code or Google. An account that exists anyway, such as one from a restored
backup, counts as disabled: its password and open sessions stop working. Only an API token it had
already made would still work.
"""

import os

from crm.settings import *
from django.apps import AppConfig

OWNER_EMAIL = os.environ["OWNER_EMAIL"].strip().lower()
# Before BottleCRM's apps, so that its PDFs replace theirs.
INSTALLED_APPS = ["documents", *INSTALLED_APPS, "owner_only.OwnerOnly"]
ROOT_URLCONF = "documents.urls"
# Its forms are the only ones that rely on Django's cookie against forged requests.
CSRF_TRUSTED_ORIGINS = [*CSRF_TRUSTED_ORIGINS, FRONTEND_URL]
CSRF_COOKIE_HTTPONLY = CSRF_COOKIE_SECURE = True


class OwnerOnly(AppConfig):
    name = "owner_only"

    def ready(self):
        from django.apps import apps
        from django.db.models.signals import post_init, pre_save

        post_init.connect(disable_others, sender=apps.get_model("common", "User"))
        for model in ("User", "MagicLinkToken"):
            pre_save.connect(refuse_others, sender=apps.get_model("common", model))
        # Sign-in codes for clients, to a support portal that is not used here.
        pre_save.connect(refuse, sender=apps.get_model("common", "PortalLoginToken"))


def refuse(**kwargs):
    from django.core.exceptions import PermissionDenied

    raise PermissionDenied("Only the owner of this CRM can sign in.")


def is_owner(record):
    return record.email.strip().lower() == OWNER_EMAIL


def refuse_others(instance, **kwargs):
    if not is_owner(instance):
        refuse()


def disable_others(instance, **kwargs):
    # A query can leave the address out, and reading it here would start another one.
    if "email" in instance.__dict__ and not is_owner(instance):
        instance.is_active = False
