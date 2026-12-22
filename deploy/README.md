# Self-hosting di riccardozuliani.com

Il sito gira su un PC di casa con Ubuntu Server. Visitatori e PC si incontrano su Cloudflare: è il PC ad aprire il collegamento (Cloudflare Tunnel), quindi non servono porte aperte sul router, IP statico o DNS dinamico.

```
visitatore ──HTTPS──▶ Cloudflare ◀──tunnel── cloudflared ──▶ caddy ──┬─▶ sito statico
                                             └──────── PC di casa ───┤
                                                                     └─▶ CRM e form (rete Docker "edge")
```

| File | A cosa serve |
|---|---|
| `Dockerfile` | Costruisce il sito e lo mette in un'immagine con Caddy |
| `caddy/Caddyfile` | Indirizzi, cache, redirect da `www` |
| `caddy/paths/`, `caddy/hosts/` | Una rotta per ogni app aggiuntiva (percorso o sottodominio) |
| `editor/` | La pagina di redazione degli articoli |
| `compose.yml` | I due container del PC: `caddy` e `cloudflared` |
| `install.sh` | Prepara un Ubuntu Server appena installato |
| `update.sh` | Scarica la versione nuova; parte da solo ogni 10 minuti |
| `smoke-test.sh` | Controlla un'immagine prima che venga pubblicata |

**Come arriva un aggiornamento.** Un push su `main` fa partire `.github/workflows/image.yml`, che costruisce l'immagine, la prova e la pubblica su `ghcr.io/zulle09/riccardozuliani.com`. Il PC la scarica entro 10 minuti. GitHub non ha accesso al PC. GitHub Pages continua a essere aggiornato e resta il ripiego.

## 1. Installare il PC

1. Installa [Ubuntu Server 26.04 LTS](https://ubuntu.com/download/server). Durante l'installazione attiva **OpenSSH server** e importa la tua chiave da GitHub (`zulle09`).
2. Nel BIOS imposta l'accensione automatica dopo un'interruzione di corrente (di solito "Restore on AC power loss").
3. Collega il PC al router via cavo.

## 2. Creare il tunnel

Serve un account Cloudflare gratuito. Nella [dashboard](https://dash.cloudflare.com/): **Networking → Tunnels → Create Tunnel**, nome `casa`, ambiente **Docker**. Copia il comando mostrato: contiene il token, che vale come una password.

## 3. Avviare il server

Sul PC:

```bash
sudo git clone https://github.com/zulle09/riccardozuliani.com.git /opt/riccardozuliani
sudo /opt/riccardozuliani/deploy/install.sh
```

Lo script chiede il token, installa Docker, attiva il firewall (resta aperta solo SSH) e avvia tutto. Alla fine:

- `curl -I http://localhost:8080/` risponde `200`;
- nella dashboard il tunnel è **Healthy**.

Se il token è sbagliato, correggi `TUNNEL_TOKEN` in `/opt/riccardozuliani/deploy/.env` e lancia `sudo ./update.sh` da quella cartella. Fin qui il sito pubblico non è cambiato.

## 4. Spostare il DNS su Cloudflare

Il tunnel richiede che il DNS del dominio sia gestito da Cloudflare. Il dominio resta registrato su Hostinger. In questo passaggio **si copiano i record così come sono**: il sito resta su GitHub Pages e la posta su Hostinger.

1. In Cloudflare: **Domains → Onboard a domain**, `riccardozuliani.com`, piano Free.
2. Confronta i record trovati con la zona DNS nel pannello Hostinger e aggiungi quelli mancanti. La scansione automatica può saltarne qualcuno, e senza quelli di posta `info@riccardozuliani.com` smette di funzionare. Situazione al 22/12/2026:

   | Tipo | Nome | Valore | Proxy |
   |---|---|---|---|
   | A | `@` | `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153` | DNS only |
   | CNAME | `www` | `riccardozuliani.com` | DNS only |
   | MX | `@` | `mx1.hostinger.com` (priorità 5), `mx2.hostinger.com` (priorità 10) | – |
   | TXT | `@` | `v=spf1 include:_spf.mail.hostinger.com ~all` | – |
   | CNAME | `hostingermail-a._domainkey` | `hostingermail-a.dkim.mail.hostinger.com` | DNS only |

   Questa tabella è stata letta dall'esterno e non è completa. Controlla nel pannello Hostinger anche gli altri record `hostingermail-…._domainkey`, `_dmarc`, `autodiscover` e `autoconfig`.
3. Su Hostinger sostituisci i nameserver con i due indicati da Cloudflare. DNSSEC non è attivo, quindi non c'è altro da disattivare.
4. Quando il dominio risulta **Active** (fino a 24 ore), manda una mail a `info@riccardozuliani.com` e rispondi da lì: devono funzionare entrambe le direzioni.

Poi due impostazioni di Cloudflare:

- **Security → Settings → Email Address Obfuscation: Off.** È attiva in partenza e riscrive nell'HTML gli indirizzi email del sito.
- **Caching → Configuration → Browser Cache TTL: Respect Existing Headers.** Altrimenti Cloudflare può allungare i 10 minuti decisi da Caddy, e un CV aggiornato si vedrebbe in ritardo.

## 5. Provare in anteprima

Nel tunnel: **Routes → Add route → Published application**, hostname `anteprima.riccardozuliani.com`, service URL `http://caddy:80`. Apri `https://anteprima.riccardozuliani.com`: è il sito servito dal PC di casa.

## 6. Passare il dominio al PC

1. In **DNS** elimina i quattro record A di `@` e il CNAME `www`.
2. Subito dopo aggiungi al tunnel due route come quella di anteprima, sempre verso `http://caddy:80`: `riccardozuliani.com` (sottodominio vuoto) e `www.riccardozuliani.com`.
3. In **SSL/TLS → Edge Certificates** attiva **Always Use HTTPS**.
4. Verifica: `curl -I https://riccardozuliani.com` risponde `200` con `server: cloudflare`, e `www` rimanda al dominio senza `www`.
5. Elimina la route di anteprima.

L'ordine è obbligato: Cloudflare non accetta una route finché esiste un record con lo stesso nome. Tra il punto 1 e il 2 il sito non risponde.

## Tornare indietro

- **Una versione del sito è sbagliata:** in `/opt/riccardozuliani/deploy/.env` aggiungi `WEB_TAG=sha-<commit>` con un commit precedente (primi 7 caratteri), poi `sudo ./update.sh`. Togli la riga per tornare agli aggiornamenti automatici.
- **Il PC è fuori uso:** in Cloudflare elimina le route di `@` e `www`, e ricrea i record A e CNAME della tabella, in **DNS only**. Il sito torna su GitHub Pages. Se il certificato di GitHub è scaduto nel frattempo, GitHub lo rigenera da **Settings → Pages**.

## Uso quotidiano

```bash
cd /opt/riccardozuliani/deploy
sudo docker compose ps                                  # stato
sudo docker compose logs -f caddy cloudflared           # log
sudo ./update.sh                                        # aggiorna subito
systemctl list-timers riccardozuliani-update.timer      # prossimo controllo
sudo git pull && sudo ./update.sh                       # dopo una modifica a compose.yml o agli script
```

Il timer aggiorna solo le immagini. Le modifiche a `compose.yml` e agli script si applicano a mano, così un push non può cambiare da solo cosa gira sul PC.

## Collegare CRM e form

I container del CRM hanno il loro progetto Compose, collegato alla rete esterna `edge` e senza porte pubblicate.

| Indirizzo | Container | Accesso |
|---|---|---|
| `crm.riccardozuliani.com` | `crm-frontend:3000` | Solo tu, con Cloudflare Access |
| `riccardozuliani.com/webhook/contact` | `contact-intake:8080` | Pubblico, lo usa il form |

Per aprire il CRM all'esterno, in quest'ordine:

1. **Zero Trust → Access controls → Applications → Create new application → Self-hosted and private**: hostname `crm.riccardozuliani.com`, policy **Allow** con la sola tua email. Va fatto prima del punto 2, perché chiunque raggiunga BottleCRM può registrarsi.
2. Nel tunnel aggiungi la route `crm.riccardozuliani.com` verso `http://caddy:80`.

Il percorso del form non richiede altro: passa dalla route del dominio principale.

Per altre app: la rotta è un file in `caddy/paths/` (percorso) o in `caddy/hosts/` (sottodominio) ed entra nell'immagine con il push successivo. Usa solo sottodomini di primo livello: il certificato gratuito di Cloudflare non copre `api.crm.riccardozuliani.com`.

## Redazione degli articoli

`redazione.riccardozuliani.com` è un editor ([Sveltia CMS](https://sveltiacms.app/en/docs)) per scrivere gli articoli del blog dal browser. È una pagina statica dentro l'immagine del sito: quando salvi, il tuo browser crea un commit su `main` tramite GitHub, e il sito si aggiorna come dopo ogni altro push. Sul PC di casa non passa e non resta nessuna credenziale.

### Attivarla

Il sito deve già passare da Cloudflare (punto 4). In quest'ordine:

1. **GitHub → Settings → Password and authentication**: attiva la verifica in due passaggi, se non c'è già.
2. **Zero Trust → Access controls → Applications → Create new application → Self-hosted and private**: hostname `redazione.riccardozuliani.com`, policy **Allow** con la sola tua email.
3. Nel tunnel aggiungi la route `redazione.riccardozuliani.com` verso `http://caddy:80`.
4. Crea il token da [questa pagina già compilata](https://github.com/settings/personal-access-tokens/new?name=Redazione+riccardozuliani.com&target_name=zulle09&expires_in=90&contents=write). In **Repository access** scegli **Only select repositories** e poi solo `riccardozuliani.com`. L'unico permesso da dare è **Contents: Read and write**.
5. Apri `https://redazione.riccardozuliani.com`, entra con la tua email, scegli **Accedi con Token di Accesso** e incolla il token. Il browser lo ricorda.

Dopo 90 giorni il token scade: ne crei un altro allo stesso modo.

### Scrivere

- **Nuovo** apre un articolo vuoto, con **Bozza** attiva. Per pubblicare spegni **Bozza** e salva.
- Una bozza non compare sul sito, ma il repository è pubblico: chi lo guarda su GitHub può leggerla. Non scriverci niente di riservato.
- Le immagini vengono convertite in WebP e finiscono in `public/images/blog/`. Compila sempre **Testo Alternativo**.

### Sicurezza

| Rischio | Protezione |
|---|---|
| Qualcuno trova l'indirizzo | Cloudflare Access fa entrare solo la tua email; senza token l'editor non può comunque salvare nulla |
| Uno script del sito pubblico legge il token | L'editor è su un sottodominio suo: il browser tiene separati i dati dei due indirizzi |
| Il codice dell'editor viene alterato | Versione fissa e verificata in `editor/package-lock.json`, servita dal PC e non da un CDN |
| La pagina manda dati altrove | La Content-Security-Policy in `caddy/hosts/redazione.caddy` permette connessioni solo verso GitHub |
| Il token viene rubato | Vale per un solo repository, non può modificare i workflow di GitHub e scade |

Quello che resta: chi ha il token può cambiare qualunque altro file del repository, compresa la configurazione in `deploy/`, e Cloudflare Access non lo ferma perché il token funziona direttamente su GitHub. Usa la redazione solo da un computer tuo. Se pensi che il token sia uscito:

1. Revocalo in [GitHub → Personal access tokens](https://github.com/settings/personal-access-tokens).
2. Guarda gli ultimi [commit su `main`](https://github.com/zulle09/riccardozuliani.com/commits/main) e annulla quelli che non riconosci.

### Aggiornare l'editor

```bash
cd deploy/editor
npm install --save-exact @sveltia/cms@latest
npm run dev    # prova su http://localhost:5173
```
