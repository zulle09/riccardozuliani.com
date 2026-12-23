# riccardozuliani.com

Riccardo Zuliani's personal site: a portfolio and a blog, with a contact form that saves requests in a private CRM. The site is static and built with [Astro](https://astro.build/). The form, the CRM and the article editor run on a PC at home, behind Cloudflare.

This page explains how the whole project works. The commands for installing and running the home PC are in three guides, and this page links to them instead of repeating them:

- [Home server](deploy/README.md): the PC, Cloudflare, Tailscale, the domain
- [CRM and contact form](deploy/crm/README.md): installation, daily use, backups
- [Article editor](deploy/editor/README.md): access, writing, updates

**Contents:** [Status](#status) · [How it fits together](#how-it-fits-together) · [Work on it locally](#work-on-it-locally) · [Repository map](#repository-map) · [The site](#the-site) · [The blog](#the-blog) · [The contact form](#the-contact-form) · [The CRM](#the-crm) · [The home server](#the-home-server) · [Build and publish](#build-and-publish) · [Security and privacy](#security-and-privacy) · [Upkeep](#upkeep) · [Backups and recovery](#backups-and-recovery) · [Settings and secrets](#settings-and-secrets) · [Common changes](#common-changes) · [Troubleshooting](#troubleshooting) · [Decisions](#decisions)

## Status

As of 22 December 2026. Update this table when a part goes live.

| Part | State | Where it runs |
|---|---|---|
| Site and blog | **Live** | GitHub Pages |
| Home server | Code ready, PC not installed yet | Home PC |
| Contact form and privacy notice | Code ready, waiting for the home server | Home PC |
| CRM | Code ready, waiting for the home server | Home PC |
| Article editor | Code ready, waiting for the home server | Home PC |

Until the domain moves to the home PC, visitors see the version on GitHub Pages. It has no form, and visitors get in touch by email.

Automated tests cover the site, the form service, the server image and the path from a form request to a lead in the CRM. Some parts need the real PC and accounts, so they are still to be tried: the Cloudflare tunnel and Access, Tailscale, Turnstile with real keys, email sent through Hostinger, payment dates in the real Hostinger calendar, an electronic invoice sent from a real certified mailbox, and the editor with a real GitHub token.

### Going live

The order matters, because each step needs the one before it.

1. [Install the PC](deploy/README.md#1-install-the-pc) and [prepare the Cloudflare and Tailscale accounts](deploy/README.md#2-prepare-the-accounts).
2. [Start the server](deploy/README.md#3-start-the-server) and [try remote access](deploy/README.md#getting-in-from-outside).
3. [Move the DNS to Cloudflare](deploy/README.md#4-move-the-dns-to-cloudflare). Copy every email record, or `info@riccardozuliani.com` stops working.
4. [Try the preview](deploy/README.md#5-try-the-preview), then [move the domain](deploy/README.md#6-move-the-domain-to-the-pc).
5. [Install the CRM and turn on the form](deploy/crm/README.md#installation).
6. [Set up the article editor](deploy/editor/README.md#set-it-up).

## How it fits together

Today, a push to `main` builds the site and publishes it on GitHub Pages. Once the home server is running, the parts connect like this:

```mermaid
flowchart LR
  visitor([Visitor]) -->|HTTPS| cf[Cloudflare]
  owner([Riccardo]) -->|HTTPS, then Access sign-in| cf
  cf <-->|tunnel, opened by the PC| tunnel

  subgraph pc[Home PC]
    tunnel[cloudflared] --> caddy[Caddy: site and editor]
    caddy -->|"/webhook/contact"| intake[contact-intake]
    caddy -->|"crm subdomain"| front[crm-frontend]
    intake --> back[crm-backend]
    front --> back
    back --> db[(Database)]
    back --> worker[crm-worker]
    back --> einvoices[crm-einvoices]
  end

  worker -->|email| mail[Hostinger mailbox]
  einvoices -->|electronic invoices| pec[Certified mailbox] --> tax[Tax agency]
  github[GitHub: code and server image] -.->|downloaded every 10 minutes| caddy
```

| Address | What it is | Who can open it |
|---|---|---|
| `riccardozuliani.com` | Site and blog | Everyone |
| `riccardozuliani.com/webhook/contact` | Where the form sends requests | Everyone |
| `riccardozuliani.com/crm`, `/admin` | Shortcuts to the CRM | Everyone, but they only redirect |
| `crm.riccardozuliani.com` | CRM | Riccardo, through Cloudflare Access |
| `redazione.riccardozuliani.com` | Article editor | Riccardo, through Cloudflare Access |
| `www.riccardozuliani.com` | Redirect to the address without `www` | Everyone |

Services the project depends on:

| Service | Used for |
|---|---|
| GitHub | Code, automated tests, GitHub Pages, the home server's image |
| Hostinger | Domain registration and the `info@` mailbox. It manages the DNS too, until that moves to Cloudflare |
| Cloudflare | DNS, HTTPS, the tunnel to the PC, Access (sign-in) and Turnstile (spam check) |
| Tailscale | Remote SSH to the PC |
| A certified email provider (PEC), once chosen | Sends the electronic invoices to the tax agency |

## Work on it locally

You need Node 22.12 or later.

```bash
npm ci
npm run dev      # http://localhost:4321, drafts included
npm test         # builds the site with the form on, then runs every test
npm run build    # builds into dist/
npm run preview  # serves dist/
```

No other setup is needed for the site and the blog.

**The form.** It appears only when a Turnstile key is set. To see it, create `.env` in the main folder with Cloudflare's public test key, then restart `npm run dev`:

```bash
echo 'PUBLIC_TURNSTILE_SITE_KEY=1x00000000000000000000AA' > .env
```

Nothing answers the form in this mode, so sending it shows the error message. The tests cover the service that answers it.

**The server image.** With Docker running:

```bash
docker build -f deploy/Dockerfile -t rz-site .
deploy/smoke-test.sh rz-site
```

**The CRM.** `deploy/crm/smoke-test.sh` starts the whole CRM with made-up data, follows a request to its lead, takes two quotes to their invoices, checks an electronic invoice against the official schema, sends some to a stand-in for the tax agency, tests payments with a stand-in calendar, the Monday summary, deletion, and an encrypted backup with its restore, then removes everything. It needs Linux with Docker, `age` and `xmllint` on an x86-64 processor, and refuses to run where a real CRM is installed. From any computer, you can run it on GitHub instead: **Actions → Test the CRM project → Run workflow**.

**The editor.** Run `npm install` and `npm run dev` in `deploy/editor`, then open `http://localhost:5173`. In Chrome or Edge, choose **Work with Local Repository** to edit files on your computer.

**Everything together.** Riccardo's Mac has a complete test copy with made-up data in `local-test/`, a folder kept out of Git. It cannot publish anything or send real email.

```bash
local-test/dc start
local-test/dc stop
```

While it runs, the site is on `http://localhost:8080`, and on the same port you find the CRM at `crm.localhost`, the editor at `redazione.localhost` and the emails at `mail.localhost`.

> [!WARNING]
> If you sign in to the editor with a GitHub token, even locally, saving writes to the real `main` branch and the site updates.

## Repository map

| Path | What is in it |
|---|---|
| `src/data/profile.ts` | All the text of the portfolio, the form and the privacy notice |
| `src/data/blog.ts` | List of articles, dates, and the text of the invitation at the end of each one |
| `src/content/blog/` | The articles, one Markdown file each |
| `src/content/blog-template.md` | Template for a new article |
| `src/content.config.ts` | The fields an article can have |
| `src/components/` | The sections of the page and their parts |
| `src/layouts/Base.astro` | The frame of every page: metadata, fonts, theme, animations |
| `src/pages/` | Home page, blog and RSS feed |
| `src/contact-pages/` | Privacy notice and the form's result pages, built only when the form is on |
| `src/styles/global.css` | Colours, type sizes, spacing |
| `public/` | Files published as they are: CV, presentation, icons, link-preview image |
| `tests/` | Tests of the built pages and of the editor's fields |
| `deploy/` | Everything that runs on the home PC |
| `deploy/contact-intake/` | The service that receives the form |
| `deploy/crm/` | The CRM, its encrypted storage, cleanup and updates |
| `deploy/editor/` | The article editor |
| `.github/workflows/` | What GitHub runs by itself |
| `CLAUDE.md` | Detailed working notes for changing the code, including the design rules |

## The site

A static site: Astro turns the components into plain HTML and CSS when it builds. There is no UI framework. A few small scripts handle the menu, the theme, the animations and the form, and the pages still work without JavaScript.

| Page | Notes |
|---|---|
| `/` | The portfolio |
| `/blog/` and `/blog/<article>/` | The blog |
| `/privacy/` | Only when the form is on |
| `/contact/sent/`, `/contact/error/` | Results for visitors without JavaScript. Only when the form is on, and hidden from search engines |
| `/404.html` | Shown for addresses that do not exist |
| `/rss.xml`, `/sitemap-index.xml` | For feed readers and search engines |

**Content.** Text lives in `src/data/profile.ts`, and the components only display it. It follows the CV, which is kept outside this repository.

**Design.** The page looks like an engineering datasheet: paper background, black rules, square corners. Every section has a plain title and a datasheet label:

| Section | Label | Component |
|---|---|---|
| Opening | Pin diagram and signal plot | `Hero`, `Pinout`, `SignalLine` |
| Services | Features | `Services` |
| About | Description | `About` |
| Experience | Revision history | `Experience` |
| Projects | Application examples | `Projects` |
| Education | Qualification | `Education` |
| Skills | Specifications | `Skills` |
| Partners | Field deployments | `Partners` |
| Contact | Support resources | `Contact`, `ContactForm` |

The menu, the section numbers and their order come from `navItems` in `profile.ts`. Between Partners and Contact, `LatestPost` shows the newest article, without a number or a place in the menu.

**Themes.** Light is the default and the choice is remembered in the visitor's browser. Components use only the colour variables in `global.css`. If you change one, check that text stays readable in both themes (contrast of at least 4.5:1).

**Loading.** Fonts are served by the site itself. Turnstile is the only outside script: it loads when the form comes near the screen, so the version on GitHub Pages has none.

## The blog

Each article is a Markdown file in `src/content/blog/`. The file name becomes the address: `ai-agents.md` is published at `/blog/ai-agents/`.

| Field | Required | Meaning |
|---|---|---|
| `title` | Yes | Title |
| `description` | Yes | At most 200 characters. Shown in the list, on search engines and in link previews |
| `pubDate` | Yes | Publication date. A future date does not delay publication |
| `updatedDate` | No | Date of the last important change |
| `lang` | No | `en` (default) or `it` |
| `tags` | No | List of topics |
| `draft` | No | `true` keeps the article off the site |
| `linkedinUrl` | No | Adds a "Discuss on LinkedIn" link |

**To publish from the code,** copy `src/content/blog-template.md` into `src/content/blog/`, write, check it with `npm run dev`, set `draft: false` and push to `main`. The list, the latest article on the home page, the RSS feed, the sitemap and the closing invitation to get in touch update by themselves.

**To publish from the browser,** use the editor at `redazione.riccardozuliani.com` once the home server is running. It is [Sveltia CMS](https://sveltiacms.app/en/docs), a page that saves straight to this repository. See its [guide](deploy/editor/README.md).

> [!IMPORTANT]
> This repository is public. A draft is not on the site, but anyone can read it on GitHub, and it stays in the history after you delete it.

## The contact form

The form exists only in builds that have a Turnstile site key. GitHub Pages is built without one, because nothing there could receive a request.

What happens to a request:

1. The visitor sends the form. Turnstile checks in the background that they are a person.
2. Caddy passes the request to `contact-intake`, a small Node service with no dependencies.
3. The service checks the fields, the hidden field that catches bots, the request limits and the Turnstile result.
4. It writes the request to disk **before** answering the visitor.
5. It sends the request to the CRM and deletes its own copy once the CRM confirms. If the CRM is off, it tries again every minute.
6. The CRM creates a lead, or adds the message to the lead with the same address, and emails Riccardo.

| Field | Limit |
|---|---|
| `name` | Required, 200 characters |
| `email` | Required, 254 characters |
| `company` | Optional, 200 characters |
| `topic` | Required: `project`, `job` or `other` |
| `message` | Required, 5,000 characters |
| `website` | Hidden. If it is filled in, the request is silently dropped |

The service answers `POST /webhook/contact`:

| Answer | Meaning |
|---|---|
| `200` | Request accepted |
| `400` | A field is not valid, or the CRM refused the request |
| `405` | Not a `POST`. The automatic check of the form uses this answer |
| `413` | More than 64 KB |
| `429` | Too many requests: 5 per visitor in 10 minutes; in total 100 an hour from verified visitors and 10 from the others |
| `500` | The service failed |

These answers are for requests that ask for JSON, as the form's script does. Browsers without JavaScript are sent to `/contact/sent/` or `/contact/error/` instead.

A request that Turnstile cannot confirm is not lost. It arrives with `[Non verificata]` in its title.

The field names, the limits and the address appear both in `contactForm` in `profile.ts` and in `deploy/contact-intake/server.mjs`. Change them together.

## The CRM

[BottleCRM](https://github.com/django-crm/Django-CRM) is an open-source CRM, used here in its published version without changes to its code. When it starts, `theme.mjs` gives its pages this website's logo and colours, with a light, automatic and dark theme, and its name there, **MyCRM**. The pages and the emails to Riccardo are in Italian, while the site stays in English: `italian.js` replaces BottleCRM's English texts with those in [`italian.json`](deploy/crm/README.md#the-italian-texts). `simplify.sh` takes out of its menu everything except requests, clients, projects and payments. Quotes have their own pages in place of BottleCRM's (`documents/`), and quotes and invoices come out as PDFs in the style of Riccardo's documents. The CRM never sends them to clients: Riccardo does. It also writes the electronic invoice that Italian tax law asks for, sends it to the tax agency from Riccardo's certified mailbox (PEC) and reports the answer.

| Container | Job |
|---|---|
| `contact-intake` | Receives the form |
| `crm-frontend` | The pages you see |
| `crm-backend` | Data and rules, the quote pages, the PDFs and the electronic invoices |
| `crm-worker` | Background work and every email. The only container with the mailbox password |
| `crm-beat` | Starts scheduled jobs |
| `crm-retention` | Deletes expired requests once a day |
| `crm-payments` | Keeps the list of payments and writes their due dates in the Hostinger calendar. The only container with the calendar token |
| `crm-einvoices` | Sends the electronic invoices to the tax agency and reads its answers. The only container with the password of the certified mailbox |
| `crm-summary` | Writes the email you get on Monday morning |
| `crm-db`, `crm-redis` | Database (PostgreSQL) and queue |

Only `contact-intake` and `crm-frontend` can be reached through Caddy, and neither can reach the database.

Everything the CRM saves is in an encrypted storage on the PC. It closes when the PC turns off, so **after every restart the CRM and the form stay off until you unlock it**. The site and SSH come back by themselves. See [Daily use](deploy/crm/README.md#daily-use).

The calendar gets a link for each payment, without names or amounts.

The CRM's guide also explains [how to turn a request into a project](deploy/crm/README.md#from-request-to-project), [how to write quotes and invoices](deploy/crm/README.md#quotes-and-invoices), [how to make and send the electronic invoice](deploy/crm/README.md#the-electronic-invoice), and [how to follow payments](deploy/crm/README.md#payments).

## The home server

The PC runs Ubuntu Server with Docker. It opens the connection to Cloudflare by itself, so the router has no open ports and the home address stays hidden.

Two groups of containers share the Docker network `edge`:

- **Site** (`deploy/compose.yml`): `caddy`, which holds the site and the editor, and `cloudflared`, the tunnel.
- **CRM** (`deploy/crm/docker-compose.yml`): the containers above.

**Routes.** Caddy decides where each address goes. A new app gets one file in `deploy/caddy/paths/` for a path of the main site, or in `deploy/caddy/hosts/` for a subdomain.

**Installation.** `deploy/install.sh` sets up the PC: automatic updates, SSH with a key only, the firewall, Docker, Tailscale and the update timer. It is safe to run again. `deploy/check-security.sh` checks that each protection is active.

**Remote access.** SSH goes through Tailscale, not Cloudflare, so it still works when Cloudflare, Docker or the domain is the problem.

## Build and publish

| Workflow | When it runs | What it does |
|---|---|---|
| `deploy.yml` | Push to `main` | Builds the site without the form and publishes it on GitHub Pages |
| `image.yml` | Push to `main`, pull requests, Mondays at 03:17 UTC | Tests `contact-intake`, builds the server image and checks it. From `main` it also publishes it to `ghcr.io/zulle09/riccardozuliani.com` |
| `crm.yml` | Pull requests that change the CRM or `contact-intake`, or by hand | Runs the full CRM test |
| `form-check.yml` | 06:17, 12:17 and 18:17 UTC, once the form is on | Fails, so GitHub sends an email, when the form does not answer |

A push to `main` reaches GitHub Pages directly. The home PC looks for a new image every 10 minutes and downloads it, so GitHub never needs access to the PC.

An image has two tags: `latest` and `sha-<commit>`, with the first 7 characters of the commit. The second is used to [go back to an earlier version](deploy/README.md#going-back).

Changes to the scripts and Compose files in `deploy/` do **not** reach the PC by themselves. They run with full rights there, so you [read them and apply them by hand](deploy/README.md#everyday-use).

The workflows do not run the tests in `tests/`, so run `npm test` before you push. New work goes in a branch and a pull request, merged with **Squash and merge**.

## Security and privacy

- **Nothing to connect to from outside.** The PC accepts only SSH, with a key, from the home network or Tailscale.
- **A break-in stays contained.** Containers cannot reach the home network, and those open to the outside cannot reach the database.
- **Private pages have two locks.** Cloudflare Access comes first. Then the CRM accepts only `info@`, which gets a sign-in link by email, and the editor needs a GitHub token to save.
- **CRM data is encrypted on disk**, so a stolen PC that is off does not reveal it.
- **No secrets in this repository.** It is public, and none of the protections rely on it being secret.

What remains possible even so is listed in the guides: [server](deploy/README.md#security), [CRM](deploy/crm/README.md#security-and-privacy), [editor](deploy/editor/README.md#security).

**Personal data.** The site sets no cookies of its own and has no analytics. The form's data is handled as the privacy notice says, and code keeps most of its promises:

| Promise | Kept by |
|---|---|
| Unverified requests are deleted after 30 days, unless work on them has started or the sender had already written | `deploy/crm/retention.py`, and `contact-intake` for requests still waiting |
| Other requests are deleted 24 months after their last change | The same two |
| IP addresses are not stored | `contact-intake` keeps them in memory only, and Caddy has no access log |
| Deleted requests stay in backups for at most 90 more days | A rule of the Cloudflare bucket, which deletes them after 60 days. The Monday email warns if one is older than 70 |

If you change one of these periods, change the notice in `profile.ts` too. The notice is a draft, not legal advice.

If someone asks you to erase their data, [the order of the steps matters](deploy/crm/README.md#where-the-data-is).

## Upkeep

What happens by itself on the PC:

| What | When |
|---|---|
| Site, Caddy and tunnel updates | Every 10 minutes |
| Ubuntu updates | Automatic, with a restart at 04:30 when needed |
| Database, Redis and `contact-intake`'s base | Sundays at 05:30 |
| Deletion of expired requests | Once a day |
| Encrypted backup of the CRM, sent to Cloudflare | Every night at 3:00 |
| [Summary by email](deploy/crm/README.md#the-monday-summary): requests, payments, electronic invoices to send or check, projects, last backup | Mondays at 7:00 |

What is up to you:

| What | When |
|---|---|
| [Unlock the CRM](deploy/README.md#everyday-use) | After every restart. If you did not expect it, first check that the PC is still at home |
| Read the Monday email. If it does not come, or warns about the backup, look at the [CRM](deploy/crm/README.md#daily-use) | Every week |
| [Back up the CRM by hand](deploy/crm/README.md#backups) | Before updating BottleCRM |
| [Update BottleCRM](deploy/crm/README.md#daily-use) | When a new version is out. Check every month |
| Check that the scheduled workflows are still on, in GitHub's **Actions** | Every month. GitHub stops them after 60 days without activity |
| [Renew the editor's GitHub token](deploy/editor/README.md#set-it-up) | Every 90 days |
| Renew the Mac's Tailscale access | Every 180 days |
| [Renew the password of the certified mailbox](deploy/crm/README.md#daily-use) | When your provider makes it expire. With Aruba every 6 months, in its last two weeks |
| Update the site's packages, then run `npm test` | From time to time |

## Backups and recovery

| What | Where the copy is |
|---|---|
| Site, articles, configuration | This repository |
| CRM database and attachments | [Encrypted, in Cloudflare R2](deploy/crm/README.md#backups), one a night for the last 60 days |
| CRM settings | No copy needed: a new installation creates new ones |
| Passphrase of the encrypted storage | Your password manager. Without it the data is lost |
| Backup key | Your password manager. Without it no backup can be opened |

| If this happens | Do this |
|---|---|
| A bad version of the site is online | [Pin an earlier image](deploy/README.md#going-back) on the PC, or revert the commit on GitHub |
| The PC is broken or without internet | [Send the domain back to GitHub Pages](deploy/README.md#going-back). The site returns without the form |
| The PC is stolen | [Make its keys useless](deploy/README.md#if-the-pc-is-stolen), then restore the CRM on a new one |
| CRM data is lost | [Restore a backup](deploy/crm/README.md#restoring-a-backup) |
| The editor's token may be stolen | [Revoke it and check the latest commits](deploy/editor/README.md#security) |

## Settings and secrets

| Name | Where it goes | Secret | Purpose |
|---|---|---|---|
| `PUBLIC_TURNSTILE_SITE_KEY` | Repository variable on GitHub; `.env` in the main folder for local work | No | Turns the form on |
| `TUNNEL_TOKEN` | `deploy/.env` on the PC | **Yes** | Connects the PC to Cloudflare |
| `WEB_TAG` | `deploy/.env` on the PC | No | Pins the site to one version |
| `TURNSTILE_SECRET_KEY` | CRM's `.env` | **Yes** | Checks Turnstile's answers |
| `LEAD_WEBHOOK_ID`, `LEAD_WEBHOOK_KEY` | CRM's `.env` | **Yes** | Lets the form create leads |
| `BOTTLECRM_VERSION` | CRM's `.env` | No | Version of the CRM |
| Mailbox app password | `/srv/crm/email-password` on the PC | **Yes** | Lets the CRM send email |
| Hostinger API token | `/srv/crm/calendar-token` on the PC | **Yes** | Lets the CRM write in the calendar. It opens the whole mailbox |
| `PEC_ADDRESS`, `PEC_USER`, `PEC_SMTP`, `PEC_IMAP` | CRM's `.env` | No | The certified mailbox that sends the electronic invoices |
| PEC password | `/srv/crm/pec-password` on the PC | **Yes** | Opens that mailbox, which can write with legal value |
| R2 address and token | `/srv/crm/backup.conf` on the PC, written by `setup-backups.sh` | **Yes** | Lets the PC send backups |
| Backup key | Your password manager only | **Yes** | Opens the backups |
| Editor's GitHub token | The browser that uses the editor | **Yes** | Lets the editor save articles |

`create-env.sh` generates the CRM's other passwords. `.env` files are ignored by Git: never commit one.

## Common changes

| I want to… | Change |
|---|---|
| Edit text, services, experience, projects, skills or partners | `src/data/profile.ts` |
| Publish an article | A file in `src/content/blog/`, or the editor |
| Replace the CV or the presentation | The PDF in `public/`, with the same file name |
| Change colours, sizes or spacing | `src/styles/global.css`, and the same values in `deploy/crm/theme.html` for the CRM. A new accent colour also needs a new `public/og-image.png` |
| Add a section | An entry in `navItems`, a component wrapped in `Sheet`, and a line in `src/pages/index.astro` |
| Add an icon | `src/components/Icon.astro` |
| Change a form field or limit | `contactForm` in `profile.ts`, `ContactForm.astro` and `deploy/contact-intake/server.mjs` |
| Add a field to articles | `src/content.config.ts` and `deploy/editor/config.js`. A test checks that they match |
| Add an app to the home server | A file in `deploy/caddy/paths/` or `deploy/caddy/hosts/`, and a container on the `edge` network with no published ports |

Before a larger change, read [`CLAUDE.md`](CLAUDE.md): it records the details that are easy to break.

## Troubleshooting

| Problem | Likely cause |
|---|---|
| The form is missing from the site | The build has no `PUBLIC_TURNSTILE_SITE_KEY`, or the domain is still on GitHub Pages |
| The form shows an error, and GitHub reports that it is off | The PC restarted and the CRM's storage is locked. [Unlock it](deploy/README.md#everyday-use) |
| Requests arrive but no email does | The webhook in the CRM has [no owner](deploy/crm/README.md#4-connect-the-form), or the mailbox password is wrong |
| Every request is `[Non verificata]` | `TURNSTILE_SECRET_KEY` is missing or wrong |
| `contact-intake` is `unhealthy` | A request has been waiting for the CRM for more than 15 minutes |
| Due dates do not reach the calendar | The token is missing, wrong or revoked: `docker compose logs crm-payments` says which. [Change it](deploy/crm/README.md#daily-use) |
| The button to send an electronic invoice is missing | The certified mailbox is [not connected](deploy/crm/README.md#connect-the-certified-mailbox), or its password has expired: `docker compose logs crm-einvoices` says which |
| The Monday email warns about the backup | `journalctl -u riccardozuliani-crm-backup` says why. If the R2 token was deleted, [run the setup again](deploy/crm/README.md#6-turn-on-the-backups) |
| Something in the CRM is in English | BottleCRM changed or added that text. [Add it to the list](deploy/crm/README.md#the-italian-texts) |
| You cannot sign in to the CRM | Only `info@` can, and other addresses get no email. The sign-in link comes by email, so check the mailbox password and `crm-worker` |
| A new article is not online | `draft` is still `true`, or the build failed: look in GitHub's **Actions** |
| The home PC shows an old version | `WEB_TAG` is still set, or `image.yml` failed |
| A change in `deploy/` has no effect on the PC | Scripts and Compose files are [applied by hand](deploy/README.md#everyday-use) |
| `.env` changes are ignored locally | Restart `npm run dev` |

The commands for status and logs are in [Everyday use](deploy/README.md#everyday-use) for the site and [Daily use](deploy/crm/README.md#daily-use) for the CRM.

## Decisions

| Decision | Reason |
|---|---|
| Home PC instead of GitHub Pages | The form and the CRM need a server. GitHub Pages stays up to date as the fallback |
| Cloudflare Tunnel | No open ports on the router, no fixed address needed, and the home address stays hidden |
| Tailscale for remote SSH | It does not depend on the site's own setup, so it works when that breaks |
| CRM on a subdomain, not under `/crm` | BottleCRM does not work under a path. `/crm` and `/admin` redirect to it |
| A small service instead of n8n | There is one step, from the form to the CRM. n8n would be another service to protect and update |
| Editor on its own subdomain | Its GitHub token stays out of reach of any script on the public site |
| Only the CRM's data is encrypted, not the whole disk | The site and SSH come back by themselves after a restart |
| CRM email from `info@` | The email plan has a single mailbox. The CRM gets an app password, which can be revoked on its own |
| BottleCRM, simplified, instead of a CRM made to measure | Less code of our own to look after |
| Italian added from outside, with a list of texts, instead of a changed copy of BottleCRM | BottleCRM exists in English only, and its published images can still be updated. A text that an update changes shows in English until it is added |
| Our own quote pages inside BottleCRM | BottleCRM cannot change, delete or print a saved estimate, and its PDF has another style |
| Payment dates in a calendar of their own, without names or amounts | The calendar can be on any device, and the details stay in the CRM |
| CRM backups encrypted for a key the PC does not have, in Cloudflare R2 | They survive the loss of the PC, and neither a thief nor Cloudflare can read them |
| Electronic invoices by certified email, without a service in between | One program for the whole activity, no company sees the invoices besides the mailbox's provider, and the only cost is the mailbox. In return, an answer can get lost, so the CRM reports every invoice without one |
| No sender or amount in the Monday email | Emails outlive the requests that the CRM deletes |
| BottleCRM is updated by hand | A new version can change the database, so a backup comes first |
| Few packages, no UI framework | Less to update and a light page |
