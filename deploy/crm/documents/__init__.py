"""Riccardo's quotes and invoices: a Django app that `crm-backend` adds to BottleCRM.

- `templates/invoices/pdf` replaces BottleCRM's invoice and estimate PDFs, because owner_only.py
  puts this app before BottleCRM's own in INSTALLED_APPS.
- `views.py` has the pages at /preventivi, where quotes are written, changed and accepted. A quote
  is one of BottleCRM's estimates. crm-frontend passes the requests on: see ../quotes.mjs.
- `texts.py` keeps the texts that every document repeats. They are typed in the CRM and never
  written here, because this repository is public.
"""
