"""The electronic invoice, the one that counts for tax: an invoice of the CRM as a FatturaPA file.

Only for Riccardo's case, the regime forfettario with clients in Italy: no VAT, no withholding,
and the 2 € stamp duty above 77.47 €. `problems` finds what the Sistema di Interscambio (SdI)
would refuse, before it does. ../fatturapa.xsd is the official schema, which the smoke test uses.
"""

import re
import unicodedata
import xml.etree.ElementTree as ET
from decimal import Decimal

from django.utils import timezone
from django.utils.crypto import get_random_string

from documents import texts
from documents.numbers import DRAFT, count
from documents.templatetags.documents import points

NAMESPACE = "http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2"
# The stamp duty and the amount above which an invoice without VAT needs it.
STAMP, STAMP_ABOVE, STAMP_NAME = Decimal(2), Decimal("77.47"), "Marca da bollo"
# In the words of the schema in force from 2027, which no longer names L. 190/2014.
LAW = "Regime forfetario, artt. 232-243 del D.Lgs. 117/2026"
REASONS = [f"Operazione senza IVA e compenso non soggetto a ritenuta d'acconto. {LAW}."]
DAYS_TO_SEND = 12  # From the date of the invoice.
# Where each thing is typed in the CRM.
MINE, TEXTS = "/settings/organization/edit", "/preventivi/testi"

# Letters that Unicode doesn't take apart into a plain one and an accent.
LETTERS = str.maketrans(
    dict(zip("’‘“”–—đĐłŁıħĦ", "''\"\"--dDlLihH")) | {"…": "...", "€": "EUR", "œ": "oe", "Œ": "OE"}
)
# As the schema wants an address, except the SdI's own, which it refuses.
ATOM = r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+"
PEC = rf"{ATOM}(\.{ATOM})*@(?!pec\.fatturapa\.it$)[a-z0-9-]+(\.[a-z0-9-]+)+"

ET.register_namespace("p", NAMESPACE)


def is_vat_number(code):
    """Whether the last digit of a partita IVA fits the others."""
    if not re.fullmatch(r"[0-9]{11}", code) or code == "0" * 11:
        return False
    digits = [int(c) * (1 + i % 2) for i, c in enumerate(code)]
    return sum(d - 9 if d > 9 else d for d in digits) % 10 == 0


def is_fiscal_code(code):
    """Whether the last letter of a person's codice fiscale fits the rest."""
    if not re.fullmatch(r"[A-Z]{6}[0-9A-Z]{2}[A-Z][0-9A-Z]{2}[A-Z][0-9A-Z]{3}[A-Z]", code):
        return False
    odd = [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23]
    values = [int(c) if c.isdigit() else ord(c) - 65 for c in code[:15]]
    return chr(65 + (sum(odd[v] for v in values[::2]) + sum(values[1::2])) % 26) == code[15]


def is_iban(iban):
    moved = iban[4:] + iban[:4]
    return bool(re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}", iban)) and (
        int("".join(str(int(c, 36)) for c in moved)) % 97 == 1
    )


def seller(org):
    """What the CRM's settings say about Riccardo, each thing from where it is typed for the PDFs."""
    codes = re.findall(r"\b(?:IT(?=\d{11}\b))?([0-9A-Z]{11,16})\b", org.tax_id.upper())
    payment = {label.upper(): line for label, line in points(texts.load(org)["payment_details"])}
    return {
        "name": org.company_name.strip(),
        "vat": next(filter(is_vat_number, codes), ""),
        "cf": next(filter(is_fiscal_code, codes), ""),
        "iban": re.sub(r"\s", "", payment.get("IBAN", "")).upper(),
    }


def client(account):
    fields = account.custom_fields
    vat, cf, sdi, pec = (fields.get(key) or "" for key in ("vat", "cf", "sdi", "pec"))
    vat, cf, sdi = (re.sub(r"[\s.]", "", code).upper() for code in (vat, cf, sdi))
    return {"vat": vat.removeprefix("IT"), "cf": cf, "sdi": sdi or "0000000", "pec": pec.strip()}


def lines(invoice):
    """[(description, quantity, price, amount)], with each discount on a line of its own."""
    rows = []
    for line in invoice.line_items.all():
        words = [line.name or "", line.description if line.description != line.name else ""]
        text = ", ".join(filter(None, map(str.strip, words)))
        rows.append((text, line.quantity, line.unit_price, line.subtotal))
        if less := line.net_amount - line.subtotal:
            rows.append(("Sconto", 1, less, less))
    # From the total, because BottleCRM rounds it and the discount each on its own.
    before = invoice.total_amount - invoice.tax_amount - invoice.shipping_amount
    if invoice.discount_amount and (less := before - sum(row[3] for row in rows)):
        rows.append(("Sconto", 1, less, less))
    return rows


def needs_stamp(rows):
    return sum(row[3] for row in rows if row[0] != STAMP_NAME) > STAMP_ABOVE


def problems(invoice):
    """[(what to fix, where)]: with any of these the SdI would refuse the file, or get it wrong."""
    org, account, today = invoice.org, invoice.account, timezone.localdate()
    me, them, rows = seller(org), client(account), lines(invoice)
    theirs, here = f"/accounts/{account.pk}", ""
    italian = account.country in (None, "", "IT")
    checks = [
        (not me["name"], "Manca la tua ragione sociale.", MINE),
        (not me["vat"], "Manca la tua partita IVA, o ha una cifra sbagliata.", MINE),
        (not me["cf"], "Manca il tuo codice fiscale, o ha un carattere sbagliato.", MINE),
        (me["name"] and not writable(me["name"], org), "Il tuo nome o indirizzo ha lettere non latine.", MINE),
        (not is_iban(me["iban"]), "Manca l'IBAN nei dati per il pagamento, o è sbagliato.", TEXTS),
        *((missing, f"Il tuo indirizzo: {text}", MINE) for missing, text in address_gaps(org)),
        (
            not writable(account.name, account),
            "Il nome o l'indirizzo del cliente ha lettere non latine, che il formato non accetta.",
            theirs,
        ),
        (not italian, "Il cliente è all'estero: queste fatture non sono ancora previste.", theirs),
        (
            italian and not (them["vat"] or them["cf"]),
            "Manca la partita IVA o il codice fiscale del cliente.",
            theirs,
        ),
        (
            italian and them["vat"] and not is_vat_number(them["vat"]),
            "La partita IVA del cliente è sbagliata.",
            theirs,
        ),
        (
            italian and them["cf"] and not (is_fiscal_code(them["cf"]) or is_vat_number(them["cf"])),
            "Il codice fiscale del cliente è sbagliato.",
            theirs,
        ),
        (
            len(them["sdi"]) == 6,
            "Il codice destinatario ha 6 caratteri, come quelli degli enti pubblici: la loro fattura va firmata e non è prevista.",
            theirs,
        ),
        (
            len(them["sdi"]) != 6 and not re.fullmatch(r"(?!X{7})[A-Z0-9]{7}", them["sdi"]),
            "Il codice destinatario del cliente è sbagliato: ha 7 caratteri, e XXXXXXX è per l'estero.",
            theirs,
        ),
        (
            them["pec"] and (len(them["pec"]) > 256 or not re.fullmatch(PEC, them["pec"].lower())),
            "La PEC del cliente è sbagliata.",
            theirs,
        ),
        *(
            (missing and italian, f"L'indirizzo del cliente: {text}", theirs)
            for missing, text in address_gaps(account)
        ),
        (invoice.status == "Cancelled", "La fattura è annullata.", here),
        (invoice.currency != "EUR", "La fattura non è in euro.", here),
        (invoice.tax_amount, "Nel regime forfettario la fattura non ha IVA.", here),
        (
            invoice.total_amount <= 0 or sum(row[3] for row in rows) != invoice.total_amount,
            "Le voci non danno il totale della fattura.",
            here,
        ),
        (
            any(row[0] == STAMP_NAME for row in rows) and not needs_stamp(rows),
            "La marca da bollo non serve fino a 77,47 €.",
            here,
        ),
        (
            not re.fullmatch(r"(?=.*[0-9])[ -~]{1,20}", invoice.invoice_number)
            or invoice.invoice_number.startswith(DRAFT),
            "La fattura non ha ancora un numero definitivo: confermalo qui sotto.",
            here,
        ),
        (invoice.issue_date > today, "La data è nel futuro: confermala qui sotto.", here),
        (
            invoice.issue_date.year < 2000 or (invoice.due_date or today) < invoice.issue_date,
            "La data o la scadenza è sbagliata: correggila qui sotto.",
            here,
        ),
        (
            (counted := count(invoice.invoice_number)) and counted[0] != invoice.issue_date.year,
            "Il numero e la data sono di anni diversi: correggili qui sotto.",
            here,
        ),
    ]
    return [(text, where) for wrong, text, where in checks if wrong]


def address_gaps(place):
    return [
        (not plain(place.address_line or "", 60), "manca la via."),
        (not re.fullmatch(r"[0-9]{5}", (place.postcode or "").strip()), "il CAP ha 5 cifre."),
        (not plain(place.city or "", 60), "manca il comune."),
        (
            not re.fullmatch(r"[A-Za-z]{2}", (place.state or "").strip()),
            "la provincia si scrive con la sigla, come TV.",
        ),
    ]


def plain(text, length):
    """The text with only the characters the format takes, on one line."""
    text = unicodedata.normalize("NFC", text).translate(LETTERS)
    text = "".join(c if c <= "ÿ" else unicodedata.normalize("NFKD", c) for c in text)
    text = "".join(c for c in text if c.isprintable() or c.isspace())
    return " ".join(text.encode("latin-1", "ignore").decode("latin-1").split())[:length]


def writable(name, place):
    """Whether there is a name, and `plain` loses no letter of it or of the address."""
    text = unicodedata.normalize("NFC", f"{name} {place.address_line} {place.city}")
    return plain(name, 80) and all(plain(c, 9) for c in text if c.isalpha())


def address(place):
    return {
        "Indirizzo": plain(place.address_line, 60),
        "CAP": place.postcode.strip(),
        "Comune": plain(place.city, 60),
        "Provincia": place.state.strip().upper(),
        "Nazione": "IT",
    }


def file(invoice):
    """(name, content). The SdI takes each name only once, so every file gets a new one."""
    code = get_random_string(5, "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    return f"IT{seller(invoice.org)['cf']}_{code}.xml", build(invoice, code)


def build(invoice, code):
    """The file, for an invoice without `problems`. `code` tells it from the others sent."""
    org, account = invoice.org, invoice.account
    me, them, rows = seller(org), client(account), lines(invoice)
    total = f"{invoice.total_amount:.2f}"
    exempt = {"AliquotaIVA": "0.00", "Natura": "N2.2"}
    header = {
        "DatiTrasmissione": {
            "IdTrasmittente": {"IdPaese": "IT", "IdCodice": me["cf"]},
            "ProgressivoInvio": code,
            "FormatoTrasmissione": "FPR12",
            "CodiceDestinatario": them["sdi"],
            "PECDestinatario": them["pec"] if them["sdi"] == "0000000" else "",
        },
        "CedentePrestatore": {
            "DatiAnagrafici": {
                "IdFiscaleIVA": {"IdPaese": "IT", "IdCodice": me["vat"]},
                "CodiceFiscale": me["cf"],
                "Anagrafica": {"Denominazione": plain(me["name"], 80)},
                "RegimeFiscale": "RF19",
            },
            "Sede": address(org),
        },
        "CessionarioCommittente": {
            "DatiAnagrafici": {
                "IdFiscaleIVA": them["vat"] and {"IdPaese": "IT", "IdCodice": them["vat"]},
                "CodiceFiscale": them["cf"],
                "Anagrafica": {"Denominazione": plain(account.name, 80)},
            },
            "Sede": address(account),
        },
    }
    body = {
        "DatiGenerali": {
            "DatiGeneraliDocumento": {
                "TipoDocumento": "TD01",
                "Divisa": "EUR",
                "Data": f"{invoice.issue_date:%Y-%m-%d}",
                "Numero": invoice.invoice_number,
                "DatiBollo": needs_stamp(rows)
                and {"BolloVirtuale": "SI", "ImportoBollo": f"{STAMP:.2f}"},
                "ImportoTotaleDocumento": total,
                "Causale": REASONS,
            }
        },
        "DatiBeniServizi": {
            "DettaglioLinee": [
                {
                    "NumeroLinea": str(number),
                    "Descrizione": plain(text, 1000) or "Servizi",
                    "Quantita": f"{quantity:.2f}",
                    "PrezzoUnitario": f"{price:.2f}",
                    "PrezzoTotale": f"{amount:.2f}",
                    **exempt,
                }
                for number, (text, quantity, price, amount) in enumerate(rows, 1)
            ],
            "DatiRiepilogo": {
                **exempt,
                "ImponibileImporto": total,
                "Imposta": "0.00",
                "RiferimentoNormativo": LAW,
            },
        },
        "DatiPagamento": {
            "CondizioniPagamento": "TP02",
            "DettaglioPagamento": {
                "ModalitaPagamento": "MP05",
                "DataScadenzaPagamento": invoice.due_date and f"{invoice.due_date:%Y-%m-%d}",
                "ImportoPagamento": total,
                "IBAN": me["iban"],
            },
        },
    }
    root = ET.Element(f"{{{NAMESPACE}}}FatturaElettronica", versione="FPR12")
    fill(root, {"FatturaElettronicaHeader": header, "FatturaElettronicaBody": body})
    ET.indent(root)
    return ET.tostring(root, encoding="UTF-8", xml_declaration=True)


def fill(parent, values):
    """Add the elements in order, leaving out the empty ones."""
    for name, value in values.items():
        for one in value if isinstance(value, list) else [value]:
            if not one:
                continue
            element = ET.SubElement(parent, name)
            if isinstance(one, dict):
                fill(element, one)
            else:
                element.text = one
