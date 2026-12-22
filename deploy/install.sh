#!/usr/bin/env bash
# Set up a fresh Ubuntu Server. Safe to run again.
set -euo pipefail

if [ "$EUID" -ne 0 ]; then
  echo "Esegui lo script con sudo: sudo $0" >&2
  exit 1
fi
cd "$(dirname "$(readlink -f "$0")")"

if [ ! -s .env ]; then
  echo "Incolla il token del tunnel Cloudflare, o il comando intero mostrato da Cloudflare (non viene visualizzato):"
  read -rs token
  token="${token##* }"
  if [ -z "$token" ]; then
    echo "Nessun token inserito." >&2
    exit 1
  fi
  (umask 077 && printf 'TUNNEL_TOKEN=%s\n' "$token" > .env)
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install --yes docker.io docker-compose-v2 ufw unattended-upgrades
systemctl enable --now docker

# SSH is the only port open to the network.
ufw allow 22/tcp
ufw --force enable

cat > /etc/systemd/system/riccardozuliani-update.service <<UNIT
[Unit]
Description=Update riccardozuliani.com
Wants=network-online.target
After=network-online.target docker.service

[Service]
Type=oneshot
ExecStart=$PWD/update.sh
UNIT

cat > /etc/systemd/system/riccardozuliani-update.timer <<UNIT
[Unit]
Description=Look for a new version of riccardozuliani.com

[Timer]
OnBootSec=1min
OnUnitActiveSec=10min

[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
./update.sh
systemctl enable --now riccardozuliani-update.timer

docker compose ps
echo "Fatto. Prova locale: curl -I http://localhost:8080/"
