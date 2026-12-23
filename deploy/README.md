# Hosting riccardozuliani.com at home

The site runs on a home PC with Ubuntu Server. The PC opens the connection to Cloudflare (Cloudflare Tunnel) and visitors arrive through it, so you need no open router ports, static IP or dynamic DNS.

```
visitor ──HTTPS──▶ Cloudflare ◀──tunnel── cloudflared ──▶ caddy ──┬─▶ static site
                                          └─────── home PC ───────┤
                                                                  └─▶ CRM and form (Docker network "edge")

you, away from home ──Tailscale──▶ SSH on the PC
```

| File | What it does |
|---|---|
| `Dockerfile` | Builds the site and packs it into one image with Caddy |
| `caddy/Caddyfile` | Host names, caching, redirect from `www` |
| `caddy/paths/`, `caddy/hosts/` | One route per extra app (path or subdomain) |
| `editor/` | The page for writing articles, with [its own guide](editor/README.md) |
| `compose.yml` | The PC's two containers: `caddy` and `cloudflared` |
| `install.sh` | Sets up a fresh Ubuntu Server and locks it down |
| `host/` | Rules for the PC: container firewall, SSH, Docker, updates, Tailscale |
| `check-security.sh` | Checks that every protection is active |
| `update.sh` | Downloads the new version; runs by itself every 10 minutes |
| `smoke-test.sh` | Checks an image before it is published |

**How an update arrives.** A push to `main` starts `.github/workflows/image.yml`, which builds the image, tests it and publishes it to `ghcr.io/zulle09/riccardozuliani.com`. The PC downloads it within 10 minutes. GitHub has no access to the PC. GitHub Pages keeps being updated and stays as the fallback.

## Security

No system is impossible to break into. The goal here is that there is nothing to connect to from outside, and that someone who does break an app stays locked inside it.

| Protection | What it stops |
|---|---|
| Outgoing tunnel, no open router ports | Anyone trying to connect to your home address |
| PC firewall: only SSH gets in, from the home network or Tailscale | Everything else, even if the router is misconfigured |
| Containers cannot reach the home network or the PC | Someone who breaks the site or the CRM and tries to move on to your other devices |
| Containers without extra privileges; Caddy and cloudflared are also read-only | Someone who breaks an app and tries to take over the PC |
| SSH with a key only, never as root | Password guessing |
| Tailscale: only your devices, only to SSH on this PC | Remote access by anyone else; the PC cannot connect to your devices either |
| CRM behind Cloudflare Access | Anyone without your email address, before they even see the sign-in page |
| CRM data on [encrypted storage](crm/README.md#where-the-data-is), unlocked by you after each restart | Reading the contacts and the mailbox password from a PC or disk that is stolen, sold or thrown away |
| Automatic updates for Ubuntu, Docker, Tailscale, cloudflared, Caddy and the site, with a restart at 04:30 when needed | Flaws that already have a fix |

Three things are up to you:

1. **Two-factor authentication** on GitHub, Cloudflare, Hostinger, the account you use for Tailscale, and the mailbox that opens the CRM. Whoever gets into one of these can change the site or move the domain without touching the PC.
2. **On the router**, no port forwarding to the PC, and UPnP turned off.
3. **Never share** the tunnel token or the `.env` files.

What remains, even with all of this:

- **BottleCRM does not update itself.** It changes only when you follow the update steps in the CRM guide, so check for a new version about once a month.
- **The weekly rebuild can stop.** It brings Caddy's fixes to the PC, but GitHub turns off scheduled workflows in a public repository after 60 days without activity. In the same monthly check, open Actions → "Build home server image" on GitHub: if it is disabled, enable it and press "Run workflow". Do the same for "Check the contact form", which emails you when the form is off.
- **A stolen GitHub login or token** can change the site and the Caddy routes, because both are in the image that updates by itself. A changed route could show the CRM's sign-in page on the public domain without Cloudflare Access in front, leaving only BottleCRM's own sign-in, which accepts only `info@`. It could also change the scripts in this folder, which run as root on the PC, so read the changes before applying them ("Everyday use" shows how).
- **A flaw in BottleCRM or in the form service** could expose the contacts stored in the CRM. At worst, one in BottleCRM also exposes the `info@` mailbox, because the CRM sends its emails from there and writes in its calendar. Neither opens the way to the home network.
- **A flaw in Docker or in the Linux kernel** could let someone out of a container and onto the PC. Automatic updates shorten that window, but do not remove it.
- **Someone who takes the PC** cannot open the CRM's storage, but can read the rest of the disk, including the keys of Cloudflare and Tailscale. "If the PC is stolen" says how to make them useless.
- **Cloudflare can read the traffic**, form messages and CRM pages included, because it handles HTTPS before the tunnel. In return, visitors never see your home address.
- **The repository is public**, so this configuration is too. It contains no passwords, and none of the protections rely on it being secret.

## 1. Install the PC

The PC needs a 64-bit Intel or AMD processor (x86-64), because BottleCRM is not published for ARM.

These steps are for the HP EliteDesk 800 G1 TWR.

1. If Windows is still on it, first install [HP's last BIOS update](https://ftp.hp.com/pub/softpaq/sp103501-104000/sp103785.html) (02.78): its installer needs Windows.
2. In the BIOS (press F10 at startup):
   - **After Power Loss: On**, so the PC comes back by itself after a power cut. It is off by default.
   - **Intel AMT: off**, if it is listed (not every processor has it). It lets someone on the network control the PC from underneath Ubuntu, where the firewall cannot block it.
   - **Secure Boot: on.** If the Ubuntu USB stick does not start, turn it off.
3. Install [Ubuntu Server 26.04 LTS](https://ubuntu.com/download/server). Two choices matter during the installation:
   - **Disk:** leave **Encrypt the LVM group with LUKS** off. With the whole disk encrypted, this PC would wait for the passphrase at every start, with SSH off too, because its security chip (TPM 1.2) is too old to unlock it. Only the CRM's data gets encrypted, when you [install the CRM](crm/README.md).
   - **SSH:** turn on **OpenSSH server**.
4. Connect the PC to the router with a cable.
5. From the Mac, on the same network, copy your SSH key to the PC. `user` is the name you chose during installation; `hostname -I` on the PC shows the address.

   ```bash
   ls ~/.ssh/id_ed25519.pub || ssh-keygen -t ed25519   # creates the key if there is none; choose a passphrase
   ssh-copy-id user@ADDRESS
   ```

## 2. Prepare the accounts

**Cloudflare** (free). In the [dashboard](https://dash.cloudflare.com/): **Networking → Tunnels → Create Tunnel**, name `casa`, environment **Docker**. Copy the command it shows: it contains the token, which is as sensitive as a password.

**Tailscale** (free for personal use). A private network between your devices, used to get into the PC when you are away. It does not depend on Cloudflare, Docker or the domain, so it still works when one of those is the problem.

1. Create the account on [tailscale.com](https://tailscale.com/) and install the app on the Mac.
2. In [Access controls](https://login.tailscale.com/admin/acls/file), replace the content with [`host/tailscale-policy.json`](host/tailscale-policy.json). Do this before step 3: the PC cannot register without it. The rule only allows SSH from your devices to the PC. If you already use Tailscale for something else, add the rule to yours instead of replacing them.

## 3. Start the server

From the Mac, `ssh user@ADDRESS`, then:

```bash
sudo git clone https://github.com/zulle09/riccardozuliani.com.git /opt/riccardozuliani
sudo /opt/riccardozuliani/deploy/install.sh
```

The script asks for the Cloudflare token and shows an address to open, which connects the PC to Tailscale. It ends by running `check-security.sh`: every line should start with `ok`.

Keep this window open until you have tried remote access (below) from a new one.

If the token is wrong, correct `TUNNEL_TOKEN` in `/opt/riccardozuliani/deploy/.env` and run `sudo ./update.sh` from that folder. Up to here the public site has not changed.

### Getting in from outside

With Tailscale on, from any network:

```bash
ssh user@casa
```

Try it right away with the Mac on your phone's hotspot. To see the PC's copy of the site before it is public: `ssh -L 8080:localhost:8080 user@casa`, then open `http://localhost:8080`.

- The PC's Tailscale access does not expire. The Mac's has to be renewed in the app every 180 days.
- If you lose the Mac, remove it from [Machines](https://login.tailscale.com/admin/machines) and delete its key from `~/.ssh/authorized_keys` on the PC.
- Keep a second way in by adding the key of another device. If the PC is off or has no internet, someone still has to be at home.

## 4. Move the DNS to Cloudflare

The tunnel needs Cloudflare to manage the domain's DNS. The domain stays registered at Hostinger. In this step you **copy the records exactly as they are**: the site stays on GitHub Pages and the email on Hostinger.

1. In Cloudflare: **Domains → Onboard a domain**, `riccardozuliani.com`, Free plan.
2. Compare the records it found with the DNS zone in the Hostinger panel and add the missing ones. The automatic scan can miss some, and without the email records `info@riccardozuliani.com` stops working. As of 22 December 2026:

   | Type | Name | Value | Proxy |
   |---|---|---|---|
   | A | `@` | `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153` | DNS only |
   | CNAME | `www` | `riccardozuliani.com` | DNS only |
   | MX | `@` | `mx1.hostinger.com` (priority 5), `mx2.hostinger.com` (priority 10) | – |
   | TXT | `@` | `v=spf1 include:_spf.mail.hostinger.com ~all` | – |
   | CNAME | `hostingermail-a._domainkey` | `hostingermail-a.dkim.mail.hostinger.com` | DNS only |

   This table was read from outside and is not complete. In the Hostinger panel, also look for the other `hostingermail-…._domainkey` records, `_dmarc`, `autodiscover` and `autoconfig`.

   If there is no `_dmarc` record, add a TXT record with that name and the value `v=DMARC1; p=none`. After two weeks of email working normally, change it to `v=DMARC1; p=quarantine`, so messages forged in your name go to spam.
3. In Hostinger, replace the nameservers with the two Cloudflare gives you. DNSSEC is not active, so there is nothing else to turn off.
4. When the domain shows as **Active** (up to 24 hours), send an email to `info@riccardozuliani.com` and reply from it: both directions must work.

Then four Cloudflare settings. The first two keep the site as private as its privacy notice says:

- **Web Analytics → Manage RUM Settings → Disable.** Cloudflare turns it on by itself for free domains and adds its own script to your pages. Trust the setting, not the page: visitors from the EU do not get the script by default, so you would not see it from Italy.
- **Bot Fight Mode: leave it off.** It sets a cookie in every visitor's browser.
- **Security → Settings → Email Address Obfuscation: Off.** It is on by default and rewrites the email addresses in the site's HTML.
- **Caching → Configuration → Browser Cache TTL: Respect Existing Headers.** Otherwise Cloudflare can extend the 10 minutes set by Caddy, and an updated CV would show up late.

## 5. Try the preview

In the tunnel: **Routes → Add route → Published application**, hostname `preview.riccardozuliani.com`, service URL `http://caddy:80`. Open `https://preview.riccardozuliani.com`: this is the site served by the home PC.

## 6. Move the domain to the PC

1. In **DNS**, delete the four A records of `@` and the `www` CNAME.
2. Right after, add two routes to the tunnel like the preview one, also to `http://caddy:80`: `riccardozuliani.com` (empty subdomain) and `www.riccardozuliani.com`.
3. In **SSL/TLS → Edge Certificates**, turn on **Always Use HTTPS** and set **Minimum TLS Version** to 1.2.
4. Check: `curl -I https://riccardozuliani.com` answers `200` with `server: cloudflare`, and `www` redirects to the address without `www`.
5. Delete the preview route.

The order matters: Cloudflare refuses a route while a record with the same name exists. Between 1 and 2 the site does not respond.

## Going back

- **A version of the site is wrong:** in `/opt/riccardozuliani/deploy/.env` add `WEB_TAG=sha-<commit>` with an earlier commit (first 7 characters), then `sudo ./update.sh`. Remove the line to return to automatic updates.
- **The PC is out of action:** in Cloudflare, delete the `@` and `www` routes and recreate the A and CNAME records from the table, as **DNS only**. The site returns to GitHub Pages. If GitHub's certificate has expired in the meantime, GitHub renews it from **Settings → Pages**.

## If the PC is stolen

The CRM's data stays locked. Make the keys on the rest of the disk useless:

1. In Tailscale, remove `casa` from [Machines](https://login.tailscale.com/admin/machines).
2. In Cloudflare, delete the tunnel. Then bring the site back on GitHub Pages as in "Going back".
3. In Hostinger, delete the CRM's app password and its API token. With your PEC provider, cancel or change the password of the certified mailbox. In Cloudflare, replace the Turnstile secret key and delete the R2 token of the backups. Do it before you restore anything, and keep the bucket: it holds your backups.
4. On the new PC, install the CRM again, with new keys, and restore a backup uploaded **before the theft**, as described in the [CRM guide](crm/README.md#restoring-a-backup).

## Everyday use

**After every restart** the site and SSH return by themselves, but the CRM and the form stay off until you unlock their storage. From any network, with Tailscale on:

```bash
ssh -t user@casa sudo /opt/riccardozuliani/deploy/crm/unlock.sh
```

**Before you type the passphrase, be sure the PC is yours and untouched.** If you did not expect the restart, check that the PC is still at home: a thief could start it elsewhere, changed to record what you type, and it would still answer as `casa`. Never unlock a PC that has been in someone else's hands. Reinstall it.

The PC restarts at 04:30 when an update needs it, and after a power cut. While the form is off, visitors see your email address instead, and GitHub emails you (checked three times a day).

```bash
cd /opt/riccardozuliani/deploy
sudo docker compose ps                                  # status
sudo docker compose logs -f caddy cloudflared           # logs
sudo ./check-security.sh                                # are the protections active?
sudo ./update.sh                                        # update now
systemctl list-timers riccardozuliani-update.timer      # next check
```

After a change to this folder, read it before applying it, because these scripts run as root:

```bash
sudo git fetch
sudo git diff HEAD origin/main -- .                     # anything you do not recognise? stop here
sudo git merge --ff-only origin/main && sudo ./install.sh
```

Run `install.sh` again if the PC moves from cable to Wi-Fi or back: the firewall accepts SSH only from the network card in use.

The timer only updates the images. Changes to `compose.yml` and the scripts are applied by hand, so a push alone cannot change what runs on the PC itself.

## Connect the CRM and the form

The CRM's containers have their own Compose project, connected to the external network `edge` and with no published ports.

| Address | Container | Access |
|---|---|---|
| `crm.riccardozuliani.com` | `crm-frontend:3000` | Only you, through Cloudflare Access |
| `riccardozuliani.com/webhook/contact` | `contact-intake:8080` | Public, used by the form |

To open the CRM to the outside, in this order:

1. **Zero Trust → Access controls → Applications → Create new application → Self-hosted and private**: hostname `crm.riccardozuliani.com`, an **Allow** policy with only your email address. Do this before the next step, so that strangers never reach BottleCRM. New Cloudflare accounts ask you to sign in here with the Cloudflare account itself, so allow the email address of that account. Zero Trust may ask for a payment method even on the Free plan.
2. In the tunnel, add the route `crm.riccardozuliani.com` to `http://caddy:80`. In its additional settings, turn on **Protect with Access** and choose the application from step 1, so the PC itself rejects requests that did not come through Access.

The form's address needs nothing else: it uses the main domain's route.

To install the CRM and turn on the form, follow [`crm/README.md`](crm/README.md).

For other apps, the route is a file in `caddy/paths/` (path) or `caddy/hosts/` (subdomain) and enters the image with the next push. Use first-level subdomains only: Cloudflare's free certificate does not cover `api.crm.riccardozuliani.com`.
