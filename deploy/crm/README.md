# CRM e form di contatto

Il form del sito salva le richieste in [BottleCRM](https://github.com/django-crm/Django-CRM), che gira sul PC di casa. Da qualsiasi posto apri `riccardozuliani.com/crm` (o `/admin`): ti porta a `crm.riccardozuliani.com`.

```
form del sito ──▶ Caddy ──▶ contact-intake ──▶ crm-backend ──▶ lead + email a te
                                 └─ controllo Turnstile, copia su disco finché il CRM non conferma
tu ──▶ Cloudflare Access ──▶ Caddy ──▶ crm-frontend
```

| File | A cosa serve |
|---|---|
| `docker-compose.yml` | BottleCRM, database, `contact-intake` e la pulizia giornaliera |
| `create-env.sh` | Crea `.env` con le password generate |
| `retention.py` | Cancella le richieste scadute, come promesso in `/privacy/` |
| `smoke-test.sh` | Prova tutto il giro dal form al lead; gira nella CI, mai su un CRM vero |
| `../contact-intake/` | Il servizio che riceve il form |

**Perché un sottodominio.** BottleCRM non funziona sotto un percorso: compilato per `/crm`, la versione 1.45.1 rimanda comunque a `/login` e risponde 404.

**Perché non n8n.** Il passaggio è uno solo, dal form al CRM. n8n sarebbe un altro servizio da aggiornare e proteggere, con il flusso fuori da Git. Se in futuro serviranno altre automazioni, BottleCRM può avvisare n8n con i suoi webhook in uscita.

## Installazione

Serve il PC già configurato con [la guida del sito](../README.md) fino al punto 6, e un processore x86-64: BottleCRM pubblica le immagini solo per quello. Il CRM occupa circa 1–1,5 GB di RAM.

### 1. Turnstile

Nella dashboard di Cloudflare, **Turnstile → Add widget**: hostname `riccardozuliani.com`, modalità **Managed**. Ottieni due chiavi: la *site key* (pubblica) e la *secret key*.

### 2. Avviare il CRM

```bash
cd /opt/riccardozuliani/deploy/crm
sudo ./create-env.sh
sudo nano .env      # EMAIL_HOST_PASSWORD e TURNSTILE_SECRET_KEY
sudo docker compose up -d --build --wait
```

`EMAIL_HOST_PASSWORD` è la password della casella `info@riccardozuliani.com`. Serve subito: BottleCRM fa entrare solo con un link mandato per email. Il primo avvio richiede qualche minuto.

### 3. Aprirlo solo a te

Segui "Collegare CRM e form" nella [guida del sito](../README.md#collegare-crm-e-form), **prima Access e poi la route**: chiunque raggiunga BottleCRM può registrarsi.

### 4. Collegare il form

1. Apri `https://crm.riccardozuliani.com`, entra con la tua email e crea l'organizzazione.
2. **Settings → Lead capture → New webhook**: nome `Sito web`, preset **Any tool**, source **Web form**. Il CRM mostra una volta sola indirizzo e chiave.
3. Nella pagina del webhook scegli te stesso come owner. Senza, i lead arrivano ma non ricevi l'email.
4. In `.env` scrivi `LEAD_WEBHOOK_ID` (il codice nell'indirizzo, tra `/leads/` e la `/` finale) e `LEAD_WEBHOOK_KEY` (la chiave), poi `sudo docker compose up -d`.

### 5. Mostrare il form sul sito

Il form compare solo se il sito è costruito con la *site key*, e solo nella versione per il PC di casa: su GitHub Pages non ci sarebbe nessuno a riceverlo.

1. Su GitHub, **Settings → Secrets and variables → Actions → Variables → New repository variable**: nome `PUBLIC_TURNSTILE_SITE_KEY`, valore la *site key*.
2. **Actions → Build home server image → Run workflow**. Il PC scarica la nuova versione entro 10 minuti.
3. Manda una richiesta di prova dal sito: deve comparire tra i lead e arrivarti per email.

## Come arrivano le richieste

- La stessa persona che scrive di nuovo non crea un doppione: il messaggio si aggiunge al suo lead.
- `[Unverified]` nel titolo vuol dire che Turnstile non ha confermato che è una persona: spesso è spam. Dopo 30 giorni il lead viene cancellato, a meno che tu ne cambi lo stato.
- Tutte le altre richieste vengono cancellate 24 mesi dopo l'ultima modifica.
- Se il CRM è spento o in aggiornamento, le richieste restano sul disco e partono da sole quando torna.

## Uso quotidiano

```bash
cd /opt/riccardozuliani/deploy/crm
sudo docker compose ps                          # contact-intake "unhealthy" = richieste ferme da oltre 15 minuti
sudo docker compose logs -f contact-intake      # cosa è arrivato, senza dati personali
```

**Backup.** Tieni queste tre cose fuori dal PC: il database, gli allegati e `.env`, le cui password non si possono rigenerare.

```bash
sudo docker compose exec -T crm-db pg_dump -U postgres -Fc crm_db > crm.dump
sudo docker compose exec -T crm-backend tar -cf - -C /app/media . > media.tar
```

**Aggiornare BottleCRM.** Fai un backup, cambia `BOTTLECRM_VERSION` in `.env` con una [versione pubblicata](https://github.com/django-crm/Django-CRM/releases), poi:

```bash
sudo docker compose pull --ignore-buildable && sudo docker compose up -d --wait
```

**Dopo una modifica a questa cartella o a `contact-intake`:** `sudo git pull && sudo docker compose up -d --build --wait`.
