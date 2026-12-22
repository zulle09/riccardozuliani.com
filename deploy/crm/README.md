# CRM and contact form

The site's form saves its requests in [BottleCRM](https://github.com/django-crm/Django-CRM), which runs on the home PC. From anywhere, open `riccardozuliani.com/crm` (or `/admin`): it takes you to `crm.riccardozuliani.com`.

```
site form ──▶ Caddy ──▶ contact-intake ──▶ crm-backend ──▶ lead + email to you
                              └─ Turnstile check, copy on disk until the CRM confirms
you ──▶ Cloudflare Access ──▶ Caddy ──▶ crm-frontend
```

| File | What it does |
|---|---|
| `docker-compose.yml` | BottleCRM, its database, `contact-intake` and the daily cleanup |
| `create-env.sh` | Creates `.env` with generated passwords |
| `retention.py` | Deletes expired requests, as promised in `/privacy/` |
| `smoke-test.sh` | Tests the whole path from form to lead; runs in CI, never on a real CRM |
| `../contact-intake/` | The service that receives the form |

**Why a subdomain.** BottleCRM does not work under a path: built for `/crm`, version 1.45.1 still redirects to `/login` and answers 404.

**Why not n8n.** There is a single step, from the form to the CRM. n8n would be one more service to update and protect, with the flow kept outside Git. If you need other automations later, BottleCRM can call n8n with its outgoing webhooks.

## Installation

You need the PC already set up with [the site guide](../README.md) up to step 6, and an x86-64 processor, the only kind BottleCRM publishes images for. The CRM uses about 1–1.5 GB of RAM.

### 1. Turnstile

In the Cloudflare dashboard, **Turnstile → Add widget**: any name, region **Rest of World**, hostname `riccardozuliani.com`, mode **Managed**. You get two keys: the *site key* (public) and the *secret key*.

### 2. Start the CRM

On the PC:

```bash
cd /opt/riccardozuliani/deploy/crm
sudo ./create-env.sh
sudo nano .env      # EMAIL_HOST_PASSWORD and TURNSTILE_SECRET_KEY, in single quotes
sudo docker compose up -d --build --wait
```

`EMAIL_HOST_PASSWORD` is the password of the `info@riccardozuliani.com` mailbox. It is needed right away: BottleCRM only lets you in with a link sent by email. The first start takes a few minutes.

### 3. Open it to yourself only

Follow "Connect the CRM and the form" in the [site guide](../README.md#connect-the-crm-and-the-form), **Access first and the route second**: anyone who can reach BottleCRM can register.

### 4. Connect the form

1. Open `https://crm.riccardozuliani.com`, sign in with your email and create the organization.
2. **Settings → Lead capture → New webhook**: name `Website`, preset **Any tool**, source **Web form**. The CRM shows the address and the key only once.
3. On the webhook's page, choose yourself as owner. Without an owner the leads arrive but you get no email.
4. In `.env`, fill in `LEAD_WEBHOOK_ID` (the code in the address, between `/leads/` and the final `/`) and `LEAD_WEBHOOK_KEY` (the key), then run `sudo docker compose up -d`.

### 5. Show the form on the site

The form appears only when the site is built with the *site key*, and only in the version for the home PC: on GitHub Pages nothing would be there to receive it.

1. On GitHub, **Settings → Secrets and variables → Actions → Variables → New repository variable**: name `PUBLIC_TURNSTILE_SITE_KEY`, value the *site key*.
2. **Actions → Build home server image → Run workflow**. The PC downloads the new version within 10 minutes.
3. Send a test request from the site: it must appear among the leads and reach you by email.

## How requests arrive

- Someone who writes again does not create a duplicate: the message is added to their lead.
- `[Unverified]` in the title means Turnstile did not confirm that the sender is a person: it is often spam. The lead is deleted after 30 days, unless you change its status.
- All other requests are deleted 24 months after their last change.
- If the CRM is off or being updated, requests stay on disk and go out by themselves when it comes back.

## Security and privacy

| What | How it is protected | What risk remains |
|---|---|---|
| Form address, open to everyone | Turnstile, a hidden field that catches bots, size limits, at most 5 requests per visitor every 10 minutes and 100 per hour in total. The service that receives it runs without privileges, can write only its waiting requests and cannot reach the database | Some spam gets through, marked `[Unverified]`. Someone could use up the 100 per hour on purpose: other visitors would then see an error and your email address |
| CRM | No open port. Cloudflare Access lets in only your email, then BottleCRM asks for its own link by email | Both checks go through email: whoever gets into your mailbox gets into the CRM. Turn on two-step verification there and on Cloudflare |
| BottleCRM itself | Runs in containers that cannot reach your home network, without the Google Analytics that its pages would load | It is someone else's software, and flaws have been published for earlier versions. Behind Access strangers cannot reach it, but update it anyway |
| Data in transit | HTTPS up to Cloudflare, then the encrypted tunnel to the PC | Cloudflare decrypts the traffic in between and could read it |

**Where the data is.** Requests are only on the PC: in the CRM's database, in its delivery log (30 days) and, until the CRM confirms them, in a file waiting on disk. The email you get names the topic, plus the sender's name when they write again; the message stays in the CRM. Visitors' IP addresses are not stored. The disk is encrypted if you chose so in [step 1 of the site guide](../README.md#1-install-the-pc), which also says what happens if someone takes the whole PC.

**What is not automatic.** The deletion periods cover the CRM only. Emails you exchange with people, and old backups, are yours to delete. If someone asks you to erase their data, delete the lead, those emails and the backups that contain it.

## Daily use

```bash
cd /opt/riccardozuliani/deploy/crm
sudo docker compose ps                          # contact-intake "unhealthy" = requests stuck for over 15 minutes
sudo docker compose logs -f contact-intake      # what arrived, without personal data
```

**Backup.** Keep these three things outside the PC: the database, the attachments and `.env`, whose passwords cannot be generated again. They hold personal data and keys, so these commands encrypt them with a passphrase that `gpg` asks for:

```bash
export GPG_TTY=$(tty); sudo -v
sudo docker compose exec -T crm-db pg_dump -U postgres -Fc crm_db | gpg -c -o ~/crm.dump.gpg
sudo docker compose exec -T crm-backend tar -cf - -C /app/media . | gpg -c -o ~/crm-media.tar.gpg
sudo cat .env | gpg -c -o ~/crm-env.gpg
```

A backup still holds requests that the CRM has since deleted, so keep only the most recent ones.

**Updating BottleCRM.** Only the latest release gets security fixes, and nothing updates it for you: on its GitHub page choose **Watch → Custom → Releases** to be told. Make a backup, change `BOTTLECRM_VERSION` in `.env` to a [published version](https://github.com/django-crm/Django-CRM/releases), then:

```bash
sudo docker compose pull --ignore-buildable && sudo docker compose up -d --wait
```

**After a change to this folder or to `contact-intake`:** `sudo git pull && sudo docker compose up -d --build --wait`.
