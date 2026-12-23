"""The texts that every quote and invoice repeats, typed on the "Testi fissi" page.

They are kept in two of BottleCRM's invoice templates, one for each kind of quote, which BottleCRM
itself never prints. A table of our own would need a migration, which its start-up skips.
"""

from invoices.models import InvoiceTemplate

TEMPLATES = {"progetto": "Progetti", "ore": "Pacchetti ore"}
# Lines left empty after the colon are not printed.
CONDITIONS = """Pagamenti: {}, con bonifico a 30 giorni data fattura.
Avvio e tempi:
Compresi:
A carico del cliente:
Come confermare: per confermare basta rispondermi via email."""


def load(org):
    rows = {row.name: row for row in InvoiceTemplate.objects.filter(org=org)}
    projects, hours = (rows.get(name) for name in TEMPLATES.values())
    return {
        "progetto": projects.default_terms
        if projects
        else CONDITIONS.format("50% all'avvio dei lavori e 50% alla consegna"),
        "ore": hours.default_terms
        if hours
        else CONDITIONS.format("intero importo prima dell'avvio dei lavori"),
        "tax_note": projects.footer_text if projects else "",
        "payment_details": projects.default_notes if projects else "",
    }


def save(org, texts):
    for kind, name in TEMPLATES.items():
        InvoiceTemplate.objects.update_or_create(
            org=org,
            name=name,
            defaults={
                "default_terms": texts[kind],
                "footer_text": texts["tax_note"],
                "default_notes": texts["payment_details"],
            },
        )
