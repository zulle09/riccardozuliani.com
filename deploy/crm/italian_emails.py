"""BottleCRM's settings, plus one thing: the emails it writes to you are in Italian.

BottleCRM's emails exist in English only. `crm-worker`, the container that sends every email, loads
this file in place of `crm.settings`, and each email to OWNER_EMAIL passes through here on its way
out. A text that is not in the list below, such as one an update changed, stays in English. An
email to anyone else leaves exactly as it was written.
"""

import logging
import os
import re

from crm.settings import *
from django.utils.module_loading import import_string

OWNER_EMAIL = os.environ["OWNER_EMAIL"].strip().lower()

# English: Italian. {name} stands for a part that varies and is kept.
TEXTS = {
    # Signing in
    "Your BottleCRM sign-in link": "Il tuo link per accedere a MyCRM",
    "Your sign-in link for BottleCRM": "Il tuo link per accedere a MyCRM",
    "Your BottleCRM sign-in code: {code}": "Il tuo codice per accedere a MyCRM: {code}",
    "Your BottleCRM sign-in code": "Il tuo codice per accedere a MyCRM",
    "Sign in to BottleCRM": "Accedi a MyCRM",
    "Click the button below to sign in to your account. This link expires in 10 minutes.":
        "Premi il pulsante qui sotto per accedere. Il link scade tra 10 minuti.",
    "Enter this code in the BottleCRM mobile app to sign in. The code expires in 10 minutes.":
        "Per accedere, scrivi questo codice nell'app per il telefono. Il codice scade tra 10 minuti.",
    "If you didn't request this link, you can safely ignore this email.":
        "Se non hai chiesto tu questo link, ignora pure questa email.",
    "If you didn't request this code, you can safely ignore this email.":
        "Se non hai chiesto tu questo codice, ignora pure questa email.",
    "Welcome to BottleCRM": "Ti diamo il benvenuto in MyCRM",
    "Your account has been created. You can now set up your organization and start managing your "
    "contacts, deals, and more.":
        "Il tuo account è pronto. Ora puoi creare la tua organizzazione e iniziare a gestire "
        "richieste, clienti e progetti.",
    "Get Started": "Inizia",
    # Something was assigned to you
    "Hi {name},": "Ciao {name},",
    "Assigned by": "Assegnazione fatta da",
    "Source": "Origine",
    "Assigned a lead for you.": "Hai un nuovo lead",
    "A lead has been assigned to you in BottleCRM": "Hai un nuovo lead in MyCRM",
    "A lead has been assigned to you.": "Ti è stato assegnato un lead.",
    "{name} assigned a lead to you.": "{name} ti ha assegnato un lead.",
    "View Lead": "Apri il lead",
    "Assigned a account for you.": "Hai un nuovo cliente",
    "An account has been assigned to you in BottleCRM": "Hai un nuovo cliente in MyCRM",
    "{name} assigned an account to you.": "{name} ti ha assegnato un cliente.",
    "Account": "Cliente",
    "View Account": "Apri il cliente",
    "Assigned a contact for you.": "Hai un nuovo contatto",
    "A contact has been assigned to you in BottleCRM": "Hai un nuovo contatto in MyCRM",
    "{name} assigned a contact to you.": "{name} ti ha assegnato un contatto.",
    "Contact": "Contatto",
    "View Contact": "Apri il contatto",
    "Assigned a task for you.": "Hai una nuova attività",
    "A task has been assigned to you in BottleCRM": "Hai una nuova attività in MyCRM",
    "{name} assigned a task to you.": "{name} ti ha assegnato un'attività.",
    "Task": "Attività",
    "View Task": "Apri l'attività",
    "Invoice #{number} has been assigned to you": "Hai una nuova fattura: {number}",
    "An invoice has been assigned to you by {name}.": "{name} ti ha assegnato una fattura.",
    "An invoice has been assigned to you.": "Ti è stata assegnata una fattura.",
    "Invoice": "Fattura",
    "View Invoice": "Apri la fattura",
    "Assigned an opportunity for you.": "Hai una nuova trattativa",
    "An opportunity has been assigned to you in BottleCRM": "Hai una nuova trattativa in MyCRM",
    "{name} assigned an opportunity to you.": "{name} ti ha assegnato una trattativa.",
    "Opportunity": "Trattativa",
    "View Opportunity": "Apri la trattativa",
    "Assigned to case.": "Hai un nuovo ticket",
    "A case has been assigned to you in BottleCRM": "Hai un nuovo ticket in MyCRM",
    "{name} assigned a case to you.": "{name} ti ha assegnato un ticket.",
    "Case": "Ticket",
    "View Case": "Apri il ticket",
    # Someone wrote again. The name comes first, in bold.
    "{name} enquired again": "{name} ha scritto di nuovo",
    "enquired again through {channel}.": "ha scritto di nuovo tramite {channel}.",
    "enquired again.": "ha scritto di nuovo.",
    "They are already a contact, so the new enquiry was added to their contact record.":
        "È già tra i contatti, quindi la nuova richiesta è stata aggiunta alla scheda del contatto.",
    "The new enquiry was added to their lead, and any field that was already filled in was left as "
    "it was.":
        "La nuova richiesta è stata aggiunta al suo lead. I campi già compilati sono rimasti com'erano.",
    "Open the contact": "Apri il contatto",
    "Open the lead": "Apri il lead",
    "Open the ticket": "Apri il ticket",
    # Web forms. The form's name follows, in bold.
    "New submission: {form}": "Nuova richiesta dal modulo {form}",
    "New ticket: {form}": "Nuovo ticket dal modulo {form}",
    "A new submission arrived through": "È arrivata una nuova richiesta dal modulo",
    "A new ticket was opened through": "È stato aperto un nuovo ticket dal modulo",
    "They are already a contact, so the submission was added to their contact record rather than "
    "creating a lead.":
        "Chi scrive è già tra i contatti, quindi la richiesta è stata aggiunta alla sua scheda e non "
        "è stato creato un lead.",
    "This address already had a lead, so the details were merged into it rather than creating a "
    "second record. Any field that was already filled in was left as it was.":
        "Questo indirizzo aveva già un lead, quindi i dati sono stati uniti a quello, senza crearne "
        "un secondo. I campi già compilati sono rimasti com'erano.",
    # Automations
    "Open the record": "Apri la scheda",
    "Open the record: {address}": "Apri la scheda: {address}",
    "Sent by BottleCRM": "Inviata da MyCRM",
    # Deals that stand still. Their number comes first, in bold.
    "[BottleCRM] {n} deal went stale": "{n} trattativa ferma",
    "[BottleCRM] {n} deals went stale": "{n} trattative ferme",
    "Hello {name}": "Ciao {name}",
    "of your deal just went stale, past the time its stage expects:":
        "trattativa è ferma da più tempo di quanto prevede la sua fase:",
    "of your deals just went stale, past the time their stages expect:":
        "trattative sono ferme da più tempo di quanto prevede la loro fase:",
    "Deal": "Trattativa",
    "Stage": "Fase",
    "Days in Stage": "Giorni nella fase",
    "Expected": "Previsti",
    "Each deal is emailed about once in each stage.":
        "Per ogni trattativa ricevi una sola email in ogni fase.",
    "Each deal is emailed about once in each stage. {n} more stale deal from earlier is still "
    "waiting.":
        "Per ogni trattativa ricevi una sola email in ogni fase. Un'altra, ferma da prima, aspetta "
        "ancora.",
    "Each deal is emailed about once in each stage. {n} more stale deals from earlier are still "
    "waiting.":
        "Per ogni trattativa ricevi una sola email in ogni fase. Altre {n}, ferme da prima, "
        "aspettano ancora.",
    "View Stale Deals": "Vedi le trattative ferme",
    # Goals. The goal's name and the percentage are in bold between these pieces.
    "[BottleCRM] Goal '{goal}' reached {percent}!": "Obiettivo '{goal}': hai raggiunto il {percent}",
    "Congratulations, {name}!": "Complimenti, {name}!",
    "Your sales goal": "Il tuo obiettivo di vendita",
    "has reached the": "è arrivato al",
    "milestone!": "del risultato previsto!",
    "Goal": "Obiettivo",
    "Type": "Tipo",
    "Milestone": "Traguardo",
    "Progress": "Avanzamento",
    "Achieved": "Risultato",
    "Target": "Previsto",
    "Period": "Periodo",
    "View Goals": "Vedi gli obiettivi",
}

# BottleCRM's own list, as italian.json has it.
SOURCES = {
    "call": "Chiamata",
    "existing customer": "Cliente esistente",
    "public relations": "Pubbliche relazioni",
    "campaign": "Campagna",
    "other": "Altro",
    "web form": "Modulo web",
    "meta ads": "Meta Ads",
    "google ads": "Google Ads",
    "linkedin ads": "LinkedIn Ads",
    "directory or marketplace": "Elenchi e marketplace",
    "referral": "Passaparola",
    "walk-in": "Visita di persona",
}

PATTERNS = [
    (re.compile(re.sub(r"\\{(\w+)\\}", r"(?P<\1>.+?)", re.escape(english))), italian)
    for english, italian in sorted(TEXTS.items(), key=lambda text: "{" in text[0])
]


def translate(text):
    """The Italian for a whole text, with the spaces around it. Without one, only MyCRM's name."""
    words = " ".join(text.split())
    for pattern, italian in PATTERNS:
        if match := pattern.fullmatch(words):
            return text.replace(text.strip(), italian.format(**match.groupdict()))
    return re.sub(r"(?<![/\w.-])BottleCRM\b", "MyCRM", text)  # Not inside an address.


def translate_html(html):
    # Where a request came from is the only value to translate. The others are names.
    html = re.sub(
        r"(>Source<.*?metadata-value[^>]*>)([^<]+)",
        lambda text: text[1] + SOURCES.get(text[2].lower(), text[2]),
        html,
        count=1,
        flags=re.DOTALL,
    )
    texts = r"(class=\"[^\"]*metadata-value[^\"]*\"[^>]*>[^<]*)|(?<=>)[^<]+"
    return re.sub(texts, lambda text: text[1] or translate(text[0]), html)


def translate_email(message):
    message.subject = translate(message.subject)
    if message.content_subtype == "html":
        message.body = translate_html(message.body)
    else:
        message.body = "\n".join(map(translate, message.body.split("\n")))
    message.alternatives = [
        part._replace(content=translate_html(part.content)) if part.mimetype == "text/html" else part
        for part in getattr(message, "alternatives", [])
    ]


class ItalianEmails(import_string(MAILERS["default"]["BACKEND"])):
    """The way .env chose to send emails, after the translation."""

    def send_messages(self, email_messages):
        for message in email_messages:
            to_owner = [address.lower() for address in message.recipients()] == [OWNER_EMAIL]
            # summary.py writes in Italian, and a project can be called "Target".
            if not to_owner or message.subject.startswith("MyCRM questa settimana"):
                continue
            try:
                translate_email(message)
            except Exception:  # In English it is still useful: it can be the sign-in link.
                logging.getLogger(__name__).exception("email not translated")
        return super().send_messages(email_messages)


MAILERS["default"]["BACKEND"] = "italian_emails.ItalianEmails"
