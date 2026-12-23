from crm.urls import urlpatterns as bottlecrm
from django.urls import path

from documents import views

# Before BottleCRM's own addresses, of which none starts like these.
urlpatterns = [
    path("preventivi", views.quotes, name="quotes"),
    path("preventivi/testi", views.texts, name="texts"),
    path("preventivi/nuovo/<slug:kind>", views.new, name="new-quote"),
    path("preventivi/<uuid:pk>", views.quote, name="quote"),
    path("preventivi/<uuid:pk>/pdf", views.pdf, name="quote-pdf"),
    path("preventivi/<uuid:pk>/accetta", views.accept, name="accept-quote"),
    path("preventivi/<uuid:pk>/duplica", views.duplicate, name="duplicate-quote"),
    path("preventivi/<uuid:pk>/elimina", views.delete, name="delete-quote"),
    path("preventivi/<uuid:pk>/stato/<slug:status>", views.set_status, name="quote-status"),
    path("fatture/<uuid:pk>", views.invoice, name="invoice"),
    path("fatture/<uuid:pk>/xml", views.invoice_xml, name="invoice-xml"),
    path("fatture/<uuid:pk>/<slug:step>", views.invoice_send, name="invoice-send"),
    *bottlecrm,
]
