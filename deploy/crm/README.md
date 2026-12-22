# CRM and contact form

The site's form saves its requests in [BottleCRM](https://github.com/django-crm/Django-CRM), which runs on the home PC. From anywhere, open `riccardozuliani.com/crm` (or `/admin`): it takes you to `crm.riccardozuliani.com`.

```
site form ──▶ Caddy ──▶ contact-intake ──▶ crm-backend ──▶ lead + email to you
                              └─ Turnstile check, copy on disk until the CRM confirms
you ──▶ Cloudflare Access ──▶ Caddy ──▶ crm-frontend
payments in the CRM ──▶ crm-payments ──▶ due dates in your Hostinger calendar
```

| File | What it does |
|---|---|
| `docker-compose.yml` | BottleCRM, its database, `contact-intake` and the daily cleanup |
| `create-env.sh` | Creates `.env` with generated passwords |
| `simplify.sh`, `simplify.py` | Leave only requests, clients, projects and payments in the menu |
| `owner_only.py` | Lets only `info@` sign in to BottleCRM |
| `payments.py` | Turns the CRM's invoices into a list of payments and writes their due dates in your calendar |
| `theme.html`, `theme.mjs` | The website's logo and colours and the Light, Auto and Dark switch, added to BottleCRM's pages when it starts |
| `retention.py` | Deletes expired requests, as promised in `/privacy/`, and what is left of deleted ones |
| `create-storage.sh`, `unlock.sh` | Encrypted storage for everything the CRM saves |
| `update.sh`, `riccardozuliani-crm-update.*` | Weekly security updates for the containers around BottleCRM |
| `smoke-test.sh`, `fake-hostinger.py` | Test the whole path from form to lead, and the payments with a stand-in calendar; run in CI, never on a real CRM |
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

1. Open `https://crm.riccardozuliani.com`, sign in with `info@riccardozuliani.com` and create the organization. That is also where the CRM writes to you about new requests, as the privacy notice says.
2. On the PC, run `sudo ./simplify.sh`. It sets euros and Italian time, and takes seven sections out of the menu: pipeline (deals), goals, tasks, tickets, knowledge base, documents and timesheet. You can turn any of them on again in the CRM's settings. Do this before you create projects: the CRM starts in dollars, and a project's currency can't change once it has invoices.
3. **Settings → Lead capture → New webhook**: name `Website`, preset **Any tool**, source **Web form**. The CRM shows the address and the key only once.
4. On the webhook's page, choose yourself as owner. Without an owner the leads arrive but you get no email.
5. In `.env`, fill in `LEAD_WEBHOOK_ID` (the code in the address, between `/leads/` and the final `/`) and `LEAD_WEBHOOK_KEY` (the key), then run `sudo docker compose up -d`.

### 5. Show the form on the site

The form appears only when the site is built with the *site key*, and only in the version for the home PC: on GitHub Pages nothing would be there to receive it.

1. On GitHub, **Settings → Secrets and variables → Actions → Variables → New repository variable**: name `PUBLIC_TURNSTILE_SITE_KEY`, value the *site key*.
2. **Actions → Build home server image → Run workflow**. The PC downloads the new version within 10 minutes.
3. Send a test request from the site: it must appear among the leads and reach you by email.
4. Make sure the alert for when the form is off reaches you. GitHub sends it to whoever last turned the check on, so in **Actions → Check the contact form**, open the **…** menu and choose **Disable workflow**, then **Enable workflow**. In your [GitHub notification settings](https://github.com/settings/notifications), emails for Actions must be on.

## Who can sign in

Only `info@riccardozuliani.com`, the address in `OWNER_EMAIL` in `.env`. BottleCRM alone would give an account to anyone who asks for a sign-in link. Here it refuses every other address, also with Google or an invitation from the CRM's settings: no email goes out and no account is created. This holds even if Cloudflare Access is set up wrong.

The sign-in page answers a refused address with the same "check your email" message, so it does not reveal which address is right.

## How requests arrive

- Someone who writes again does not create a duplicate: the message is added to their lead.
- `[Unverified]` in the title means Turnstile did not confirm that the sender is a person: it is often spam. The lead is deleted after 30 days, unless you change its status. If the address already has a lead, the message joins it and stays as long as that lead does; its text then ends with `Verified: no`.
- All other requests are deleted 24 months after their last change.
- **Don't trust the sender's address.** A request without `[Unverified]` was sent by a person, but nobody checked that the email address is theirs. If someone writes with a client's address, the message is added to that client's lead. Before acting on something like new bank details, ask the client through a contact you already have.
- If the CRM is off or being updated, requests stay on disk and go out by themselves when it comes back.

## From request to project

1. While you are still talking, keep the request as a lead. Convert it only when the work is agreed: leads expire by themselves, clients don't.
2. On the lead, **Convert lead**. It creates an account (the client) and a contact, and can't be undone.
3. **Projects → New project**: choose the account, billing **Fixed fee**, and the agreed price under **Fixed fee**.
4. Keep the project's status up to date with **Edit**. The **Projects** page lists them all with their status.

For a client who did not use the form, start from **Accounts → New account** and go on from step 3.

## Payments

In the CRM a payment is an "invoice". Think of it as a line in your list of expected payments: nobody receives it.

1. On the project, press **Invoice an amount** for each payment you agreed, such as a deposit and a balance. Type an amount or a percentage of the fee.
2. It falls due after 30 days. For another date, open it, press **Edit fields** and change **Due date**.
3. When the money arrives, press **Record** on its page. For part of it, type the amount first.

The **Invoices** page shows what is late, due and paid. The project's **Invoices** tab shows how much of the fee is covered.

**In your calendar.** `crm-payments` looks at the CRM every minute and keeps a separate calendar, "CRM payments", in your Hostinger mailbox. Each payment has a "Payment due" entry at 9:00 on its due date, with an alert. If it is late, a "Payment late" entry follows a week after the due date. The entries disappear when the payment is recorded in full or deleted. They hold a link to the CRM and no name or amount. To see them on your phone, open the calendar in Hostinger's webmail and follow **Settings → Connect apps & devices**.

**To delete a payment**, press **Edit fields**, tick **Delete this payment** and save. It goes within a minute, even if it was already paid, and can't be recovered. BottleCRM alone can only cancel invoices.

**Clients get no email from these invoices.** Within a minute `crm-payments` removes the client's address and turns off BottleCRM's automatic reminders, whose links would not open for clients anyway: Cloudflare Access protects the whole CRM. So don't press the buttons that send or remind.

**Leave the Estimates and Recurring tabs alone.** The CRM's pages cannot delete what you create there, and a client who has some can't be deleted either. BottleCRM does not issue Italian electronic invoices: keep using your usual tool for estimates and invoices.

## Security and privacy

| What | How it is protected | What risk remains |
|---|---|---|
| Form address, open to everyone | Turnstile, a hidden field that catches bots, size limits, and at most 5 requests per visitor every 10 minutes. In total, 100 an hour from people Turnstile verified and 10 from the rest. The service that receives them runs without privileges, can write only its waiting requests and cannot reach the database | Some spam gets through, marked `[Unverified]`. Someone could use up the 10 on purpose: until the hour is over, visitors Turnstile cannot verify would see an error and your email address |
| CRM | No open port. Cloudflare Access lets in only your Cloudflare account, then BottleCRM accepts only `info@` and sends it a link | Someone who gets into both accounts gets into the CRM. Turn on two-factor authentication on both |
| BottleCRM itself | Runs in containers that cannot reach your home network, and its pages load nothing from Google. Only the container that sends the emails gets the `info@` password, only `crm-payments` gets the calendar token, and neither answers web requests | It is someone else's software, and flaws have been published for earlier versions. Behind Access strangers cannot reach it, but update it anyway. Someone who got into all of it could read the `info@` mailbox and send from it |
| Data in transit | HTTPS up to Cloudflare, then the encrypted tunnel to the PC | Cloudflare decrypts the traffic in between and could read it |

### Where the data is

Requests are only on the PC: in the CRM's database, in its delivery log (30 days) and, until the CRM confirms them, in a file waiting on disk. The email you get names the topic, plus the sender's name when they write again; the message stays in the CRM. Visitors' IP addresses are not stored.

All of this, the attachments, the settings, the mailbox password and the calendar token are in the encrypted storage, `/srv/crm`. It closes when the PC turns off and opens only with your passphrase. Two things stay outside it, on the plain disk:

- **The technical logs.** They leave out what they can, but an error can quote an address or another detail, and the log of sign-ins to the CRM can hold your own IP address. They hold 30 MB per container, then the oldest lines go.
- **The CRM's own keys** (database, sessions, Turnstile), which Docker saves with the containers. Without the database they open nothing.

The storage protects a PC that is off. While the CRM runs it is open, like on any computer in use.

**What is deleted by itself.** The daily job deletes expired requests. It also clears what BottleCRM keeps after a lead, client, project or payment is deleted, by the job or by you: notifications, history, notes, attachments and the copy in the delivery log. That takes up to two days.

**What is not.** Clients, emails you exchange with people and old backups are yours to delete. If someone asks you to erase their data, delete in this order:

1. the payments, as in [Payments](#payments): a client who still has one can't be deleted;
2. the project, the contact, the account and the lead;
3. the emails, and the backups that contain them.

If you turned tasks, time or deals on again, delete those first: when a project is deleted, BottleCRM keeps its tasks and logged time without any link to the client, and they are hard to find afterwards. Keep what the law makes you keep, such as your electronic invoices. To clear the old technical logs too, run `sudo docker compose up -d --force-recreate`.

## Daily use

**Light or dark.** At the bottom of the CRM's side menu, choose **Light**, **Auto** or **Dark**. Auto, the choice at the start, follows your device, also when it changes by itself in the evening. Each browser remembers its own choice.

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
```

**Backup.** Keep two things outside the PC: the database and the attachments. They hold personal data, so these commands encrypt them with a passphrase that `gpg` asks for:

```bash
export GPG_TTY=$(tty); sudo -v
sudo docker compose exec -T crm-db pg_dump -U postgres -Fc crm_db | gpg -c -o ~/crm.dump.gpg
sudo docker compose exec -T crm-backend tar -cf - -C /app/media . | gpg -c -o ~/crm-media.tar.gpg
```

`.env` needs no backup: a new installation makes new keys, and the rest comes from Cloudflare, Hostinger and the CRM. A backup still holds requests that the CRM has since deleted. **Delete backups older than 90 days**: the privacy notice promises it.

**Restoring a backup** replaces everything in the CRM. On a new PC, first do [step 2](#2-start-the-crm) of the installation, with the latest `BOTTLECRM_VERSION` in `.env`. Copy the two files to your home folder on the PC, then:

```bash
export GPG_TTY=$(tty); sudo -v
sudo docker compose stop && sudo docker compose up -d --wait crm-db
gpg -d ~/crm.dump.gpg | sudo docker compose exec -T crm-db pg_restore -U postgres --clean --if-exists --create --exit-on-error -d postgres
sudo docker compose up -d --wait
gpg -d ~/crm-media.tar.gpg | sudo docker compose exec -T crm-backend tar -xf - -C /app/media
```

- **On a new PC, connect the form again.** In **Settings → Lead capture**, open the website's webhook and press **Replace key**. Put the code in its address and the new key in `.env`, as in [step 4](#4-connect-the-form), then run `sudo docker compose up -d`. Don't create another webhook: the daily job finds the website's old requests by this one.
- **Delete again** whoever you had deleted by hand after the backup was made.

**Changing the app password.** Put the new one in `/srv/crm/email-password` with `sudo nano`, then run `sudo docker compose restart crm-worker`.

**Adding or changing the calendar token.** Put it alone in `/srv/crm/calendar-token` with `sudo nano`, in place of the old one, then run `sudo docker compose restart crm-payments`. When `sudo docker compose logs crm-payments` says that the token works, revoke the old one in Hostinger.

**Updating BottleCRM.** The weekly updates cover the database, Redis and `contact-intake`, not BottleCRM. Only its latest release gets security fixes: on its GitHub page choose **Watch → Custom → Releases** to be told. Make a backup, change `BOTTLECRM_VERSION` in `.env` to a [published version](https://github.com/django-crm/Django-CRM/releases), then:

```bash
sudo docker compose pull --ignore-buildable && sudo docker compose up -d --wait
```

Then sign out and ask for a sign-in link with another address of yours: no email must arrive.

If BottleCRM's orange look is back afterwards, everything still works: the new version has moved its page template, and `theme.mjs` needs a fix.

**After a change to this folder or to `contact-intake`**, read it before applying it, as in the [site guide](../README.md#everyday-use):

```bash
sudo git fetch
sudo git diff HEAD origin/main -- . ../contact-intake   # anything you do not recognise? stop here
sudo git merge --ff-only origin/main && sudo docker compose up -d --build --force-recreate --wait
```

Without `--force-recreate`, Docker would keep running the old version of scripts such as `payments.py`.
