"""Stands in for a certified mailbox (PEC) and for the tax agency behind it, in smoke-test.sh.

SMTP on port 465 and IMAP on port 993, both over TLS, with the certificate in /tls. It answers
as the provider and the Sistema di Interscambio (SdI) do, with messages built like theirs, and
prints one line for each invoice it gets. What happens to an invoice depends on the client's
codice destinatario: see `deliver`. Nothing leaves this container.
"""

import base64
import re
import socketserver
import ssl
import sys
import threading
from email import message_from_bytes, policy
from email.message import EmailMessage

USER, PASSWORD = "riccardo@pec.example.com", "pec \\ \"2'"
SDI, NEXT_SDI = "sdi01@pec.fatturapa.it", "sdi07@pec.fatturapa.it"
ERRORS = {
    "00002": "Nome file duplicato",
    "00305": "IdCodice non valido <b>del cliente</b>",
    "00404": "Fattura duplicata",
}
inbox, files, numbers = [], set(), set()
lock = threading.Lock()


def message(sender, text, **headers):
    made = EmailMessage(policy=policy.SMTP)
    made["From"], made["To"], made["Subject"] = sender, USER, "Messaggio"
    for name, value in headers.items():
        made[name.replace("_", "-")] = value
    made.set_content(text)
    return made


def receipt(kind, about):
    made = message(
        "posta-certificata@pec.example.com", "Ricevuta",
        X_Ricevuta=kind, X_Riferimento_Message_ID=about,
    )
    made.add_attachment(b"<postacert/>", maintype="application", subtype="xml", filename="daticert.xml")
    inbox.append(made.as_bytes())


def answer(kind, file, code="", sender=SDI, doctype=""):
    """An answer of the SdI, in the envelope that the provider puts around certified email."""
    inner = message(
        sender, "Il nuovo indirizzo da utilizzare per inviare le prossime fatture al Sistema\n"
        f"di Interscambio, fino ad un eventuale nuovo avviso, e' {NEXT_SDI}\n",
    )
    error = f"<Errore><Codice>{code}</Codice><Descrizione>{ERRORS[code]}</Descrizione></Errore>" if code else ""
    error = error.replace("<b>", "&lt;b&gt;").replace("</b>", "&lt;/b&gt;")
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>{doctype}
        <types:Risposta xmlns:types="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fattura/messaggi/v1.0">
        <IdentificativoSdI>1234567</IdentificativoSdI><NomeFile>{file}</NomeFile>
        <ListaErrori>{error}</ListaErrori></types:Risposta>"""
    name = f"{file.removesuffix('.xml')}_{kind}_001.xml"
    inner.add_attachment(xml.encode(), maintype="application", subtype="xml", filename=name)
    made = message(
        f'"Per conto di: {sender}" <posta-certificata@pec.example.com>', "Messaggio di posta certificata",
        X_Trasporto="posta-certificata",
    )
    made.add_attachment(inner, filename="postacert.eml")
    inbox.append(made.as_bytes())


def deliver(recipient, raw):
    """What the provider and the SdI do with an email. It returns what the provider says."""
    sent = message_from_bytes(raw, policy=policy.default)
    if not sent["Date"] or not sent["Message-ID"]:
        return "554 5.6.0 A header is missing"
    attachment = next(sent.iter_attachments())
    file, xml = attachment.get_filename(), attachment.get_content().decode()
    code = re.search("<CodiceDestinatario>(.*?)<", xml)[1]
    number = re.search("<Numero>(.*?)<", xml)[1]
    print(f"{number} for {code} to {recipient}", flush=True)
    if code == "REFUSED":
        return "554 5.7.1 Virus <b>found</b>"
    receipt("accettazione", sent["Message-ID"])
    receipt("avvenuta-consegna", sent["Message-ID"])
    if file in files:
        answer("NS", file, "00002")
    elif number in numbers:
        answer("NS", file, "00404")
    elif code == "NS00000":
        answer("NS", file, "00305")
    elif code == "FORGERY":
        answer("RC", file, sender="sdi01@pec.fatturapa.it.example.com")
        answer("RC", file, sender="someone@pec.example.com")
        answer("RC", file, doctype="<!DOCTYPE a [<!ENTITY b 'c'>]>")
        answer("RC", "IT00000000000_00000.xml")
        receipt("non-accettazione", "<IT00000000000_00000.xml@pec.example.com>")
    elif code != "SILENCE":
        answer("MC" if code == "MC00000" else "RC", file)
        numbers.add(number)
    first = file not in files
    files.add(file)
    # The connection breaks after the email has left, which the sender can't know.
    return None if code == "BROKEN0" and first else "250 Ok"


class Smtp(socketserver.StreamRequestHandler):
    def say(self, line):
        self.wfile.write(f"{line}\r\n".encode())

    def handle(self):
        self.say("220 pec.example.com")
        known, recipient = False, ""
        for line in self.rfile:
            line = line.decode().strip()
            command = line.upper()
            if command.startswith("EHLO"):
                self.say("250-pec.example.com\r\n250 AUTH PLAIN")
            elif command.startswith("AUTH PLAIN "):
                known = base64.b64decode(line[11:]).decode().split("\0")[1:] == [USER, PASSWORD]
                self.say("235 Ok" if known else "535 Wrong password")
            elif command.startswith("QUIT"):
                return self.say("221 Bye")
            elif not known:
                self.say("530 Sign in first")
            elif command.startswith("RCPT TO:"):
                recipient = line[8:].strip("<>")
                self.say("250 Ok")
            elif command == "DATA":
                self.say("354 Go on")
                raw = b""
                while (part := self.rfile.readline()) != b".\r\n":
                    raw += part.removeprefix(b".")
                with lock:
                    said = deliver(recipient, raw)
                if said is None:
                    return
                self.say(said)
            else:
                self.say("250 Ok")


class Imap(socketserver.StreamRequestHandler):
    def say(self, line):
        self.wfile.write(line if isinstance(line, bytes) else f"{line}\r\n".encode())

    def handle(self):
        self.say("* OK ready")
        for line in self.rfile:
            tag, _, command = line.decode().strip().partition(" ")
            if command == "CAPABILITY":
                self.say("* CAPABILITY IMAP4rev1")
            elif command.startswith("LOGIN "):
                quoted = PASSWORD.replace("\\", "\\\\").replace('"', '\\"')
                if command != f'LOGIN {USER} "{quoted}"':
                    self.say(f"{tag} NO [AUTHENTICATIONFAILED] Wrong password")
                    continue
            elif command == "EXAMINE INBOX":  # SELECT would let the client change the mailbox.
                self.say(f"* {len(inbox)} EXISTS\r\n* OK [UIDVALIDITY 1] Ok")
            elif found := re.fullmatch(r"UID SEARCH UID (\d+):\* SINCE \d\d-\w{3}-\d{4}", command):
                uids = [uid for uid in range(1, len(inbox) + 1) if uid >= int(found[1])]
                self.say(" ".join(["* SEARCH", *map(str, uids or [len(inbox)] * bool(inbox))]))
            elif found := re.fullmatch(r"UID FETCH (\d+) \(BODY\.PEEK(\[.*\])<0\.(\d+)>\)", command):
                raw = inbox[int(found[1]) - 1]
                if fields := re.fullmatch(r"\[HEADER\.FIELDS \((.*)\)\]", found[2]):
                    head = re.split(rb"\r\n(?![ \t])", raw.split(b"\r\n\r\n")[0])  # A header can be folded.
                    wanted = fields[1].lower().encode().split()
                    head = [line for line in head if line.lower().split(b":")[0] in wanted]
                    raw = b"\r\n".join([*head, b"", b""])
                raw = raw[: int(found[3])]
                self.say(f"* {found[1]} FETCH (UID {found[1]} BODY{found[2]}<0> {{{len(raw)}}}")
                self.say(raw + b")\r\n")
            elif command == "LOGOUT":
                self.say("* BYE")
            else:
                self.say(f"{tag} BAD {command.split()[0]}")
                continue
            self.say(f"{tag} OK Done")


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True

    def get_request(self):
        connection, address = super().get_request()
        return tls.wrap_socket(connection, server_side=True), address


tls = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
tls.load_cert_chain(*(sys.argv[1:] or ["/tls/cert.pem", "/tls/key.pem"]))
threading.Thread(target=Server(("0.0.0.0", 993), Imap).serve_forever, daemon=True).start()
Server(("0.0.0.0", 465), Smtp).serve_forever()
