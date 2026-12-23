# CRM and contact form

The site's form saves its requests in [BottleCRM](https://github.com/django-crm/Django-CRM), which runs on the home PC. From anywhere, open `riccardozuliani.com/crm` (or `/admin`): it takes you to `crm.riccardozuliani.com`.

On its pages and in its emails the CRM is called **MyCRM** and speaks [Italian](#the-italian-texts). This guide is in English and gives its buttons and pages the Italian names you see.

```
site form ──▶ Caddy ──▶ contact-intake ──▶ crm-backend ──▶ lead + email to you
                              └─ Turnstile check, copy on disk until the CRM confirms
you ──▶ Cloudflare Access ──▶ Caddy ──▶ crm-frontend ──▶ crm-backend (quotes, PDFs, electronic invoices)
payments in the CRM ──▶ crm-payments ──▶ due dates in your Hostinger calendar
electronic invoice ──▶ crm-einvoices ──▶ your PEC mailbox ──▶ tax agency ──▶ client
                             ◀──────────── its answers ────────────┘
every Monday ──▶ crm-summary ──▶ email to you
every night ──▶ backup.sh ──▶ encrypted copy in Cloudflare R2
```

| File | What it does |
|---|---|
| `docker-compose.yml` | BottleCRM, its database, `contact-intake` and the daily cleanup |
| `create-env.sh` | Creates `.env` with generated passwords |
| `simplify.sh`, `simplify.py` | Leave only requests, clients, projects and payments in the menu |
| `owner_only.py` | Lets only `info@` sign in to BottleCRM |
| `documents/`, `quotes.mjs` | Your quotes, in place of BottleCRM's Estimates, the PDF of quotes and invoices, and the electronic invoice (`documents/fatturapa.py`) |
| `payments.py` | Turns the CRM's invoices into a list of payments and writes their due dates in your calendar |
| `einvoices.py` | Sends the electronic invoices from your certified mailbox (PEC) and reads the tax agency's answers |
| `summary.py` | Emails you the summary on Monday morning |
| `setup-backups.sh`, `backup.sh`, `restore.sh` | Encrypted backups outside the PC. `backup-lib.sh` is what they share, `riccardozuliani-crm-backup.*` runs them every night |
| `theme.html`, `theme.mjs` | The website's logo and colours and the switch between light and dark, added to BottleCRM's pages when it starts |
| `italian.json`, `italian.js` | The Italian texts of the pages, and the script that shows them |
| `italian_emails.py` | The Italian texts of the emails |
| `retention.py` | Deletes expired requests, as promised in `/privacy/`, and what is left of deleted ones |
| `create-storage.sh`, `unlock.sh` | Encrypted storage for everything the CRM saves |
| `update.sh`, `riccardozuliani-crm-update.*` | Weekly security updates for the containers around BottleCRM |
| `smoke-test.sh`, `fake-hostinger.py`, `fake-pec.py`, `invoice-test.py`, `sending-test.py`, `einvoices-test.py`, `fatturapa.xsd` | Test the whole path from form to lead, the quotes, the electronic invoice against the tax agency's official schema, its sending with a stand-in mailbox and tax agency, the payments with a stand-in calendar, the summary, and a backup with a stand-in for R2; run in CI, never on a real CRM |
| `../contact-intake/` | The service that receives the form |

**Why a subdomain.** BottleCRM does not work under a path: built for `/crm`, version 1.45.1 still redirects to `/login` and answers 404.

**Why not n8n.** There is a single step, from the form to the CRM. n8n would be one more service to update and protect, with the flow kept outside Git. If you need other automations later, BottleCRM can call n8n with its outgoing webhooks.

## Installation

You need the PC already set up with [the site guide](../README.md) up to step 6, and an x86-64 processor, the only kind BottleCRM publishes images for. The CRM uses about 1–1.5 GB of RAM. Without swap the PC needs at least 4 GB in total.

### 1. Turnstile

In the Cloudflare dashboard, **Turnstile → Add widget**: any name, region **Rest of World**, hostname `riccardozuliani.com`, mode **Managed**. You get two keys: the *site key* (public) and the *secret key*.

### 2. Start the CRM

The CRM sends its emails from `info@riccardozuliani.com`, so it needs a password for that mailbox. Don't give it the one you sign in with: create one only for the CRM. In the Hostinger panel, open the domain's **Emails → Mailboxes**, then next to `info@` choose **Options → Third-party app passwords → Generate** and name it `CRM`. Hostinger shows it [only once](https://www.hostinger.com/support/how-to-create-an-app-password-for-hostinger-email/). If your email plan doesn't offer app passwords, the mailbox's own password works too, but then you would have to change it everywhere after a break-in.

**An app password still opens the whole mailbox.** Whoever got hold of it could read your business email and write as you. It cannot open Hostinger's webmail, though, and deleting it on that same page cuts it off at once, without touching your other devices. Do that if the PC is stolen or you suspect that someone got into the CRM.

For the same reason, avoid `info@` as the sign-in address of your Cloudflare, Hostinger, GitHub and Tailscale accounts, and turn on two-factor authentication there: someone who reads that mailbox could ask for a new password.

To write due dates in your calendar, the CRM also needs an API token. In the Hostinger panel, open the domain's **Agentic Mail → API access**, create a token named `CRM calendar`, choose **Selected mailboxes** and tick only `info@`. Hostinger shows it only once. It has no kind limited to the calendar, so **this token opens the whole mailbox too**, and you can revoke it on that same page. Without a token everything works except the calendar, so you can also [add it later](#daily-use).

The script also asks for the password of your certified mailbox. Press Enter: you [connect it](#connect-the-certified-mailbox) when you have an invoice to send.

On the PC:

```bash
cd /opt/riccardozuliani/deploy/crm
sudo ./create-storage.sh      # asks for a new passphrase
sudo ./create-env.sh          # asks for the app password and the token you just created
sudo nano .env                # fill in TURNSTILE_SECRET_KEY
sudo docker compose up -d --build --wait
sudo systemctl link "$PWD/riccardozuliani-crm-update.service"
sudo systemctl enable --now "$PWD/riccardozuliani-crm-update.timer"
```

The first script creates the encrypted storage (20 GB, only on the PC) and turns off swap, which would copy memory to the plain disk. Let your password manager generate the passphrase, at least five random words or 20 characters, and save it there: **without it the data cannot be recovered**.

The app password is needed right away: BottleCRM only lets you in with a link sent by email. The first start takes a few minutes. The last two lines turn on the weekly updates.

### 3. Open it to yourself only

Follow "Connect the CRM and the form" in the [site guide](../README.md#connect-the-crm-and-the-form), **Access first and the route second**, so that strangers never reach BottleCRM. Access asks for your Cloudflare account, so turn on two-factor authentication there.

### 4. Connect the form

1. Open `https://crm.riccardozuliani.com`, sign in with `info@riccardozuliani.com` and create the organization. Call it `MyCRM`: the menu shows that name at the top. The address is also where the CRM writes to you about new requests, as the privacy notice says.
2. On the PC, run `sudo ./simplify.sh`. It sets euros and Italian time, and takes seven sections out of the menu: **Pipeline** (deals), **Obiettivi** (goals), **Attività** (tasks), **Ticket**, **Knowledge base**, **Documenti** and **Ore** (time). You can turn any of them on again in the CRM's settings. It also adds the fields that [quotes and invoices](#quotes-and-invoices) need. Do this before you create projects: the CRM starts in dollars, and a project's currency can't change once it has invoices.
3. **Impostazioni → Raccolta lead → Nuovo webhook**: name `Website`, **I lead arrivano da** on **Qualsiasi strumento che invia JSON o un modulo**, **Registra l'origine come** on **Modulo web**. The CRM shows the address and the key only once.
4. On the webhook's page, choose yourself under **Responsabile di ogni nuovo lead**. Without an owner the leads arrive but you get no email.
5. In `.env`, fill in `LEAD_WEBHOOK_ID` (the code in the address, between `/leads/` and the final `/`) and `LEAD_WEBHOOK_KEY` (the key), then run `sudo docker compose up -d`.

### 5. Show the form on the site

The form appears only when the site is built with the *site key*, and only in the version for the home PC: on GitHub Pages nothing would be there to receive it.

1. On GitHub, **Settings → Secrets and variables → Actions → Variables → New repository variable**: name `PUBLIC_TURNSTILE_SITE_KEY`, value the *site key*.
2. **Actions → Build home server image → Run workflow**. The PC downloads the new version within 10 minutes.
3. Send a test request from the site: it must appear among the leads and reach you by email.
4. Make sure the alert for when the form is off reaches you. GitHub sends it to whoever last turned the check on, so in **Actions → Check the contact form**, open the **…** menu and choose **Disable workflow**, then **Enable workflow**. In your [GitHub notification settings](https://github.com/settings/notifications), emails for Actions must be on.

### 6. Turn on the backups

Until you do this, the data exists only on the PC. In the Cloudflare dashboard, open **Storage & databases → R2**. Cloudflare may ask for a payment method, but up to 10 GB is [free](https://developers.cloudflare.com/r2/pricing/).

1. **Create bucket**: name `crm-backups`, and under **Location** choose **Specify jurisdiction → EU**. It can't be changed later. Leave public access off.
2. In the bucket's **Settings**, add two rules. Leave the prefix empty in both, so that they cover every file.
   - **Object lifecycle rules → Add rule**: delete objects **60 days** after they are uploaded. This keeps the privacy notice's promise that backups don't last more than 90 days.
   - **Bucket lock rules → Add rule**: keep objects for **30 days**. Until then the PC's token can't delete or overwrite a backup, so someone who breaks into the PC can't either.
3. Back in the R2 overview, **API Tokens → Manage → Create Account API token**: permission **Object Read & Write**, **Apply to specific buckets only**, and choose `crm-backups`. Cloudflare shows the two keys only once.
4. On the PC:

   ```bash
   cd /opt/riccardozuliani/deploy/crm
   sudo ./setup-backups.sh
   ```

   It asks for the bucket's address (**S3 API** in its settings, like `https://….eu.r2.cloudflarestorage.com/crm-backups`) and the two keys, and warns you if the lock rule is missing. Then it shows your **backup key**. Save it in your password manager: **without it no backup can be opened**, and the PC does not keep it.

The script makes the first backup right away. Check that you see it in the bucket.

## Who can sign in

Only `info@riccardozuliani.com`, the address in `OWNER_EMAIL` in `.env`. BottleCRM alone would give an account to anyone who asks for a sign-in link. Here it refuses every other address, also with Google or an invitation from the CRM's settings: no email goes out and no account is created. This holds even if Cloudflare Access is set up wrong.

The sign-in page answers a refused address with the same "Controlla la tua email" message, so it does not reveal which address is right.

## How requests arrive

- Someone who writes again does not create a duplicate: the message is added to their lead.
- `[Non verificata]` in the title means Turnstile did not confirm that the sender is a person: it is often spam. The lead is deleted after 30 days, unless you change its status. If the address already has a lead, the message joins it and stays as long as that lead does; its text then ends with `Verificata: no`.
- All other requests are deleted 24 months after their last change.
- **Don't trust the sender's address.** A request without `[Non verificata]` was sent by a person, but nobody checked that the email address is theirs. If someone writes with a client's address, the message is added to that client's lead. Before acting on something like new bank details, ask the client through a contact you already have.
- If the CRM is off or being updated, requests stay on disk and go out by themselves when it comes back.

## From request to project

This is the way for work without a quote. With one, convert the lead, then write the [quote](#quotes-and-invoices): it creates the project when the client accepts.

1. While you are still talking, keep the request as a lead. Convert it only when the work is agreed, or when you write a quote: leads expire by themselves, clients don't.
2. On the lead, **Converti lead**. It creates a client and a contact, and can't be undone.
3. **Progetti → Nuovo progetto**: choose the client, **Prezzo fisso** as the kind of billing, and type the agreed price.
4. Keep the project's status up to date with **Modifica**. The **Progetti** page lists them all with their status.

For a client who did not use the form, start from **Clienti → Nuovo cliente** and go on from step 3.

## Quotes and invoices

Under **Fatture**, the **Preventivi** tab opens pages made for you, in place of BottleCRM's. Quotes and invoices come out as PDFs in the style of your documents, and you send them yourself.

**Before the first one**, fill in what every document repeats:

1. **Impostazioni → Organizzazione**: your name under **Ragione sociale** (a PDF without it says that it is missing), address, email, phone, and under **Partita IVA o codice fiscale** the text to print, such as `C.F. …`, and later `P.IVA … · C.F. …`. The electronic invoice needs both codes, and takes them from there.
2. **Preventivi → Testi fissi**: the usual conditions of projects and of hours packages, the tax note, and the IBAN. They stay in the CRM's encrypted storage. Don't put them in this repository, which is public.
3. For each client, on the client's page: address, **Partita IVA** or **Codice fiscale**, and **Codice destinatario** (7 characters) or **PEC**, which say where the electronic invoice arrives. Ask the client for them with the first quote.

**Writing a quote.** Choose **Preventivo di progetto** or **Preventivo a ore**.

- Leave **Numero** empty to get the next code, such as `P-2027-004-ACM`: the year, a counter that all clients share, and the client's first three letters. Your first quote in the CRM takes 001. If you already sent some this year, type the right number once, and the CRM goes on from there.
- Tick **Sono opzioni** when the client chooses one of the lines. The PDF then shows no total.
- A condition goes on one line, as `Pagamenti: 50% all'avvio…`. `Come confermare` goes in the green box, and a line with nothing after the colon is left out.

**When the client accepts**, press **Accettato** and check the dates. The CRM creates the project and its invoices:

| Quote | Invoices |
|---|---|
| Project | 50% when the work starts, the rest on delivery |
| Hours package | The whole amount, at once. The work starts when it is paid |

The client has 30 days from the invoice's date to pay. **Giorni per pagare** changes that.

The 2 € stamp duty is added when an invoice is above 77.47 €. Untick it if you don't charge it to the client. After that the quote can't be changed, only duplicated or deleted.

**When someone who wrote through the form says no**, and you have no other work with them, delete the quote, then the contact and the client. Only requests expire by themselves, and the privacy notice promises 24 months.

**Invoices.** The PDF is on the invoice's page. It says *Fattura*, but it is a courtesy copy: in Italy the invoice that counts for tax is the electronic one.

### The electronic invoice

It is a file in the official format (XML), which reaches the client through the tax agency's exchange, the Sistema di Interscambio (SdI). The CRM writes it from the same invoice as the PDF, so the two always agree. On the invoice's page, press **Fattura elettronica**:

1. **Da sistemare prima** lists what is missing or wrong, with a link to where you correct it: the SdI would refuse the file.
2. **Numero e date** proposes the number and the date to issue it with. Press **Conferma**. An invoice with a later date, such as the balance of a project, is called `BOZZA-…` until then, because a number given in advance would leave a gap, or come before older invoices. The page also tells you when numbers and dates are not in the same order.
3. Open the PDF and check client, amount, number and date. Then tick the box and press **Invia la fattura elettronica**. It leaves within a minute, or as soon as the CRM can use the mailbox again, and until then **Fermala** takes it back. Send it within 12 days of the invoice's date.

Once it has left, its number and date don't change any more and it can't be deleted. The same page shows how far it got, and you get an email when there is something to do:

| The page says | What it means | What you do |
|---|---|---|
| **In partenza**, **Inviata** | The tax agency hasn't answered yet. It usually takes a few hours | Nothing |
| **Consegnata** | Accepted, and the client has it | Nothing |
| **Valida, ma non recapitata** | Accepted, but it could not reach the client, who finds it on the tax agency's site | Tell the client |
| **Scartata** | Refused, and it is as if you had never issued it. The page gives the reason | Correct it and send it again within 5 days, with the same number and date |
| **Non è partita** | Your PEC provider refused it. The page gives the reason | Send it again |
| **Da controllare** | No clear answer: nothing from the tax agency after three days, or no confirmation from your PEC provider after one. Certified email sometimes loses one | Look for the invoice on the tax agency's site, then press **L'ho trovata sul sito** or send it again. If the agency has it, it refuses the copy, so you can't issue it twice |
| **Già all'Agenzia delle Entrate** | You marked it so, or the tax agency has one with the same number and date | Check on its site that it is this one |

If the CRM can't use the mailbox, the page gives you the file instead, with **Scarica l'XML**. If the invoice is already **In partenza**, press **Fermala** first, or the CRM will send it too. Upload it in [Fatture e Corrispettivi](https://ivaservizi.agenziaentrate.gov.it/portale/), on the tax agency's site. Then press **È già all'Agenzia**, which fixes the number and the date as if the CRM had sent it. Press it also for an invoice that you wrote on that site yourself, such as one for a client abroad. The [Monday summary](#the-monday-summary) lists the invoices that you have not sent, and those that are stuck.

What it covers, and what it doesn't:

- **Regime forfettario only**: no VAT (code N2.2), no withholding, and the 2 € stamp duty marked as paid electronically above 77.47 €. You pay the stamp duty itself to the tax agency, every quarter, outside the CRM. If your tax regime is another one, don't use it: the file would be wrong. Ask your accountant to look at the first one.
- **Clients in Italy that are not public bodies.** For anyone else the page says so and gives no file: write the invoice on the tax agency's site.
- **Before your VAT number is active, don't send any.** The tax agency has no test area for certified email, so your first real invoice is also the first real test. Ask your accountant to look at its file before you press the button.
- **A mistake in an invoice that was accepted** is corrected with a credit note, which the CRM doesn't make. Neither does it read the invoices you receive.
- **The law wants you to keep them for ten years.** The tax agency does it for free: in Fatture e Corrispettivi, sign the agreement for the storage service (*conservazione*) once, before the first invoice, and renew it every three years. The CRM doesn't replace it.

#### Connect the certified mailbox

You need a PEC mailbox of your own, with any provider that lets mail programs in. The tax agency asks for no registration.

1. Create the password for the CRM. Where the provider offers one made for mail programs, use that: you can cancel it without changing your own.

   | Provider | `PEC_SMTP` | `PEC_IMAP` | `PEC_USER` | Password |
   |---|---|---|---|---|
   | Aruba | `smtps.pec.aruba.it` | `imaps.pec.aruba.it` | empty | With two-step sign-in, a [password for mail programs](https://guide.aruba.it/pec/account-e-sicurezza/password/generare-password-programmi-posta). It lasts six months |
   | Legalmail | `sendm.cert.legalmail.it` | `mbox.cert.legalmail.it` | your User ID | The mailbox's own |
   | Others | In their guide, the SMTP server with SSL, port 465 | The IMAP server with SSL, port 993 | empty, or the user name they give | |

2. On the PC, put the password alone in its file and fill in the four `PEC_` lines of `.env` (add them if your `.env` is older). `PEC_ADDRESS` is the address of the mailbox.

   ```bash
   cd /opt/riccardozuliani/deploy/crm
   sudo nano /srv/crm/pec-password
   sudo nano .env
   sudo docker compose up -d --force-recreate crm-einvoices
   sudo docker compose logs crm-einvoices      # "connected, the password works"
   ```

3. Reload an invoice's **Fattura elettronica** page: the button to send it is there.

The CRM reads only the inbox. Don't make a rule in the mailbox that moves the receipts or the tax agency's messages elsewhere.

**Whoever has this password can write with legal value in your name.** So it is in the encrypted storage, and only `crm-einvoices` gets it, a container that answers no requests. That container sends messages only to the tax agency, and changes or deletes nothing in the mailbox. If you use the PEC for other things too, consider a second mailbox just for the invoices.

## Payments

In the CRM a payment is an "invoice" (*fattura*), and this is also your list of expected payments. An accepted [quote](#quotes-and-invoices) fills it in by itself. For other work, do it by hand:

1. On the project, press **Fattura un importo** for each payment you agreed, such as a deposit and a balance. Type an amount or a percentage of the fee, the Italian way: `1.500` or `1234,50`.
2. It has today's date and falls due after 30 days. For another date, open it, press **Modifica campi** and change **Scadenza**. If you will invoice it later, change **Data** too: it becomes a `BOZZA-…`, and gets its number when you [issue it](#the-electronic-invoice).
3. When the money arrives, press **Registra** on its page. For part of it, type the amount first.

The **Fatture** page shows what is late, due and paid. The project's **Fatture** tab shows how much of the fee is covered.

**In your calendar.** `crm-payments` looks at the CRM every minute and keeps a separate calendar, "Pagamenti MyCRM", in your Hostinger mailbox. Each payment has a "Pagamento in scadenza" entry at 9:00 on its due date, with an alert. If it is late, a "Pagamento in ritardo" entry follows a week after the due date. The entries disappear when the payment is recorded in full or deleted. They hold a link to the CRM and no name or amount. To see them on your phone, open the calendar in Hostinger's webmail and follow **Settings → Connect apps & devices**.

**To delete a payment**, press **Modifica campi**, tick **Elimina questa fattura** and save. It goes within a minute, even if it was already paid, and can't be recovered. BottleCRM alone can only cancel invoices. One that the tax agency has, or may have, stays, and the tick goes away by itself.

**Clients get no email from these invoices.** Within a minute `crm-payments` removes the client's address and turns off BottleCRM's automatic reminders, whose links would not open for clients anyway: Cloudflare Access protects the whole CRM. So don't press the buttons that send or remind.

**Leave the Ricorrenti (recurring) tab alone.** The CRM's pages cannot delete what you create there, and a client who has some can't be deleted either.

## The Monday summary

Every Monday at 7:00 you get an email with:

- the requests that arrived since the last summary, with their topic and day;
- the payments that are late, and those due within 7 days;
- the electronic invoices that you still have to send or check;
- the active projects;
- when the last backup was made. The subject warns you if the nightly backup is not working, or if Cloudflare stops deleting the old ones.

Each line links to its page in the CRM. If the CRM is locked on Monday morning, the email leaves soon after you unlock it. The first one comes on the first Monday after the installation.

**What it leaves out.** Emails stay in the mailbox after the CRM has deleted a request. So the summary has no sender's name or address, no message and no amount. It does show the names you gave to projects and payments: if you don't want a client's name in there, don't put it in the project's name.

It goes only to `info@`, the address in `OWNER_EMAIL`. To get it at another time, change `SEND_HOUR` in `summary.py`.

## Backups

Every night at 3:00 the PC encrypts the database and the attachments and sends them to your bucket in Cloudflare R2. Nights when the storage is locked are skipped. The Monday email tells you if the backups stop.

**Who can open them.** Only someone with your backup key. The PC has just the half that encrypts, so neither a thief, nor someone who breaks into the PC, nor Cloudflare can read them.

**Before a risky change**, such as an update of BottleCRM, make one by hand:

```bash
sudo ./backup.sh
```

**`.env` is not in the backup** and needs no copy: a new installation makes new keys, and the rest comes from Cloudflare, Hostinger and the CRM.

**Try a restore once**, while the CRM is still empty or nearly so. It is the only way to know that the key you saved works.

### Restoring a backup

This replaces everything in the CRM:

```bash
cd /opt/riccardozuliani/deploy/crm
sudo ./restore.sh
```

It lists the backups, asks which one you want and for your backup key, opens the backup, and only then asks you to confirm. If you downloaded a backup from Cloudflare yourself, add its path to the command.

**On a new PC**, first do [step 2](#2-start-the-crm) of the installation, with the latest `BOTTLECRM_VERSION` in `.env`. Then run `sudo ./setup-backups.sh` with a new R2 token and paste the backup key you already have. It connects the bucket without sending the empty CRM there. Then restore.

**After a break-in or a theft**, don't trust the newest backup. The key proves that a backup can be opened, not who made it: someone who had the PC's settings could have sent one of their own. Do this before you restore:

1. In Cloudflare, delete the PC's R2 token, so that nothing more can be sent.
2. In the bucket, look at when each backup was **uploaded**, not at the date in its name. Choose one from before the break-in, and paste its name when `restore.sh` asks.

Afterwards:

- **On a new PC, connect the form again.** In **Impostazioni → Raccolta lead**, open the website's webhook and press **Sostituisci chiave**. Put the code in its address and the new key in `.env`, as in [step 4](#4-connect-the-form), then run `sudo docker compose up -d`. Don't create another webhook: the daily job finds the website's old requests by this one.
- **Delete again** whoever you had deleted by hand after the backup was made.
- **On a new PC, connect the certified mailbox again**, as in [these steps](#connect-the-certified-mailbox): its password is not in the backups.
- **Check the last invoices** on the tax agency's site before you create or send any other: one sent after the backup was made looks unsent, or is missing. Don't send it again, because the CRM may give it another number, and the agency refuses a copy only if the number is the same. Create the missing ones again. Then, on the **Fattura elettronica** page of each, type the number and the date it has on the site, press **Conferma** and then **È già all'Agenzia**.

## Security and privacy

| What | How it is protected | What risk remains |
|---|---|---|
| Form address, open to everyone | Turnstile, a hidden field that catches bots, size limits, and at most 5 requests per visitor every 10 minutes. In total, 100 an hour from people Turnstile verified and 10 from the rest. The service that receives them runs without privileges, can write only its waiting requests and cannot reach the database | Some spam gets through, marked `[Non verificata]`. Someone could use up the 10 on purpose: until the hour is over, visitors Turnstile cannot verify would see an error and your email address |
| CRM | No open port. Cloudflare Access lets in only your Cloudflare account, then BottleCRM accepts only `info@` and sends it a link | Someone who gets into both accounts gets into the CRM. Turn on two-factor authentication on both |
| BottleCRM itself | Runs in containers that cannot reach your home network, and its pages load nothing from Google. Only the container that sends the emails gets the `info@` password, only `crm-payments` gets the calendar token, only `crm-einvoices` the password of the certified mailbox, and none of them answers web requests | It is someone else's software, and flaws have been published for earlier versions. Behind Access strangers cannot reach it, but update it anyway. Someone who got into all of it could read the `info@` mailbox and send from it |
| Electronic invoices | They leave only for the tax agency's addresses (`sdi…@pec.fatturapa.it`), over a connection whose certificate is checked. An email counts as an answer only if the certified sender is the tax agency and it names the file of an invoice that was sent. It can change only that invoice's state, and say which of the agency's addresses the next ones go to | The CRM relies on your PEC provider to check who the certified sender is, as mail programs do |
| Backups | Encrypted on the PC for a key that only you have, then kept by Cloudflare in the EU. They delete themselves after 60 days, and the PC's token can't delete those of the last 30 | Someone who gets into your Cloudflare account can't read them but can delete them. If you lose the backup key, nobody can open them |
| Data in transit | HTTPS up to Cloudflare, then the encrypted tunnel to the PC | Cloudflare decrypts the traffic in between and could read it |

### Where the data is

Requests are on the PC and, encrypted, in the [backups](#backups). On the PC they are in the CRM's database, in its delivery log (30 days) and, until the CRM confirms them, in a file waiting on disk. The email you get names the topic, plus the sender's name when they write again; the message stays in the CRM. The [Monday summary](#the-monday-summary) names no sender either. Visitors' IP addresses are not stored.

All of this, the attachments, the settings, the passwords of the two mailboxes, the calendar token and the backup settings are in the encrypted storage, `/srv/crm`. It closes when the PC turns off and opens only with your passphrase. Two things stay outside it, on the plain disk:

- **The technical logs.** They leave out what they can, but an error can quote an address or another detail, and the log of sign-ins to the CRM can hold your own IP address. They hold 30 MB per container, then the oldest lines go.
- **The CRM's own keys** (database, sessions, Turnstile), which Docker saves with the containers. Without the database they open nothing.

The storage protects a PC that is off. While the CRM runs it is open, like on any computer in use.

**What is deleted by itself.** The daily job deletes expired requests. It also clears what BottleCRM keeps after a lead, client, project or payment is deleted, by the job or by you: notifications, history, notes, attachments and the copy in the delivery log. That takes up to two days.

**What is not.** Clients and the emails you exchange with people are yours to delete. If someone asks you to erase their data, delete in this order:

1. the quotes, with **Elimina** on their page, and the payments, as in [Payments](#payments): a client who still has one can't be deleted;
2. the project, the contact, the client and the lead;
3. the emails, including Monday summaries that name their project.

Their data stays in the encrypted backups until these expire, at most 60 days later, as the privacy notice says. If you restore a backup in the meantime, delete them again.

If you turned tasks, time or deals on again, delete those first: when a project is deleted, BottleCRM keeps its tasks and logged time without any link to the client, and they are hard to find afterwards. Keep what the law makes you keep, such as your electronic invoices: the CRM doesn't delete one that was sent, nor its client. A copy of each also stays in the certified mailbox, in the message that carried it. To clear the old technical logs too, run `sudo docker compose up -d --force-recreate`.

## Daily use

**Light or dark.** At the bottom of the CRM's side menu, choose **Chiaro** (light), **Auto** or **Scuro** (dark). Auto, the choice at the start, follows your device, also when it changes by itself in the evening. Each browser remembers its own choice.

**After a restart of the PC** the CRM and the form are off until you run this and type the passphrase:

```bash
ssh -t user@casa sudo /opt/riccardozuliani/deploy/crm/unlock.sh
```

**Before you type the passphrase, be sure the PC is yours and untouched.** If you did not expect the restart, check that the PC is still at home: a thief could start it elsewhere, changed to record what you type, and it would still answer as `casa`. Never unlock a PC that has been in someone else's hands. Reinstall it.

```bash
cd /opt/riccardozuliani/deploy/crm
sudo docker compose ps                          # contact-intake "unhealthy" = requests stuck for over 15 minutes
sudo docker compose logs -f contact-intake      # what arrived, without personal data
sudo docker compose logs crm-payments           # whether the calendar is up to date
sudo docker compose logs crm-einvoices          # whether the certified mailbox works
sudo docker compose logs crm-summary            # whether the Monday email left
sudo journalctl -u riccardozuliani-crm-backup   # how the nightly backups went
```

**Changing the app password.** Put the new one in `/srv/crm/email-password` with `sudo nano`, then run `sudo docker compose restart crm-worker`.

**Adding or changing the calendar token.** Put it alone in `/srv/crm/calendar-token` with `sudo nano`, in place of the old one, then run `sudo docker compose restart crm-payments`. When `sudo docker compose logs crm-payments` says that the token works, revoke the old one in Hostinger.

**Changing the PEC password.** When the CRM can't get into the certified mailbox, it tries twice, emails you and stops, because some providers lock a mailbox after a few wrong passwords. Create a new password with the provider, put it alone in `/srv/crm/pec-password` with `sudo nano`, then run `sudo docker compose restart crm-einvoices`. It must be one line, without characters such as `£` or `è`. `sudo docker compose logs crm-einvoices` then says "connected, the password works". Invoices in the queue leave by themselves, and the answers that came in the meantime are read. Aruba's password for mail programs lasts six months, and you can extend it in its last two weeks: put a reminder in your calendar.

**Updating BottleCRM.** The weekly updates cover the database, Redis and `contact-intake`, not BottleCRM. Only its latest release gets security fixes: on its GitHub page choose **Watch → Custom → Releases** to be told. Run `sudo ./backup.sh`, change `BOTTLECRM_VERSION` in `.env` to a [published version](https://github.com/django-crm/Django-CRM/releases), then:

```bash
sudo docker compose pull --ignore-buildable && sudo docker compose up -d --wait
```

Then sign out and ask for a sign-in link with another address of yours: no email must arrive. Look around too: texts that the new version added or changed [show in English](#the-italian-texts).

If BottleCRM's orange look and English texts are back afterwards, everything still works: the new version has moved its page template, and `theme.mjs` needs a fix. Open a quote and the PDF of an invoice too: `documents/` relies on BottleCRM's own records, so a new version could break them.

**After a change to this folder or to `contact-intake`**, read it before applying it, as in the [site guide](../README.md#everyday-use):

```bash
sudo git fetch
sudo git diff HEAD origin/main -- . ../contact-intake   # anything you do not recognise? stop here
sudo git merge --ff-only origin/main && sudo docker compose up -d --build --force-recreate --wait
```

Without `--force-recreate`, Docker would keep running the old version of scripts such as `payments.py`. If it says that `pec-password` does not exist, your CRM is older than the electronic invoices: run `sudo install -m 644 /dev/null /srv/crm/pec-password`, then the last line again.

## The Italian texts

BottleCRM exists in English only. Its code is not changed: a script in every page replaces the English texts with those in `italian.json`, and also writes dates and amounts the Italian way. The emails sent to you are translated by `italian_emails.py`. What people typed, such as a message, a note or the name of a project, is never saved differently. A few names can only *look* translated: a tag called "Urgent" shows as "Urgente".

**What stays in English:**

- the files you export and the column names of the ones you import;
- the emails meant for clients, and part of the pages meant for them (their portal, surveys, the public help center), which you don't use;
- BottleCRM's app for phones. Use the website on the phone instead: it is in Italian too;
- a text that is not in `italian.json`, for example after an update of BottleCRM.

**To correct a text**, find its line in `italian.json` and change the Italian. **To add one**, write a new line inside the `"*"` block, which holds for the whole CRM:

```json
"{n} days late": "{n} giorni di ritardo",
```

- Copy the English as it is in the page's code (right click, **Inspect**): titles in capitals are often written normally there. A sentence interrupted by a link or by bold text needs a line for each piece.
- `{n}` stands for a number, `{t}` for a text that is translated in turn, and any other name, such as `{name}`, for something to leave as it is. Two of a kind are `{n1}` and `{n2}`.
- A text that needs another word in one place goes in the block of that page's address, of a CSS selector, or of both, such as `"/invoices .v2-pill"`. The longest one wins, but a whole text always wins over one with braces. Where the CRM shows names and notes, such as the title of a page, only the blocks with a selector count, so that a project called "Support" keeps its name.
- The texts of the emails are in the `TEXTS` list of `italian_emails.py`. There, every name in braces is kept as it is, and each can appear only once in a text.

The tests of the pull request find a line written twice or a part in braces that is missing. Then [apply the change](#daily-use).
