from django.apps import AppConfig


class Documents(AppConfig):
    name = "documents"

    def ready(self):
        from invoices import pdf
        from invoices.models import Invoice

        from documents.numbers import invoice_number

        Invoice.generate_invoice_number = lambda self: invoice_number(self.org, self.account)
        # The name of the file the client receives. BottleCRM's is "Invoice_...".
        pdf.generate_invoice_filename = lambda invoice: (
            f"Fattura {invoice.invoice_number}.pdf".replace("/", "-")
        )
