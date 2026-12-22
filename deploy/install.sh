#!/usr/bin/env bash
# Set up and lock down a fresh Ubuntu Server. Safe to run again.
set -euo pipefail

if [ "$EUID" -ne 0 ]; then
  echo "Run this script with sudo: sudo $0" >&2
  exit 1
fi
cd "$(dirname "$(readlink -f "$0")")"

# Password logins get switched off below, so a working key has to exist first.
user="${SUDO_USER:-root}"
home="$(getent passwd "$user" | cut -d: -f6)"
if [ "$user" = root ] || ! grep -qsE '^(ssh|ecdsa|sk-)' "$home/.ssh/authorized_keys"; then
  echo "The user you manage this PC with has no SSH key yet. From the Mac:" >&2
  echo "  ssh-copy-id $user@$(hostname -I | cut -d' ' -f1)" >&2
  echo "Then run this script again with sudo from that user." >&2
  exit 1
fi

if [ ! -s .env ]; then
  echo "Paste the Cloudflare tunnel token, or the whole command Cloudflare shows (it stays hidden):"
  read -rs token
  token="${token##* }"
  if [ -z "$token" ]; then
    echo "No token entered." >&2
    exit 1
  fi
  (umask 077 && printf 'TUNNEL_TOKEN=%s\n' "$token" > .env)
fi

echo "== Packages and automatic updates"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install --yes curl ufw unattended-upgrades openssh-server
install -m 644 host/apt.conf /etc/apt/apt.conf.d/52riccardozuliani

echo "== SSH with a key only"
install -m 644 host/sshd.conf /etc/ssh/sshd_config.d/00-riccardozuliani.conf
mkdir -p /run/sshd
sshd -t
systemctl try-reload-or-restart ssh.service

echo "== Firewall: SSH from the home network and Tailscale, nothing else"
lan="$(ip route show default | awk '{print $5; exit}')"
ufw default deny incoming
for range in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16; do
  ufw allow in on "$lan" from "$range" to any port 22 proto tcp
done
ufw allow in on tailscale0 to any port 22 proto tcp
ufw --force enable

echo "== Docker, cut off from the home network"
mkdir -p /etc/docker /etc/systemd/system/docker.service.d
install -m 644 host/docker-daemon.json /etc/docker/daemon.json
cat > /etc/systemd/system/docker.service.d/container-firewall.conf <<UNIT
[Service]
ExecStartPost=$PWD/host/container-firewall.sh
UNIT
systemctl daemon-reload
apt-get install --yes docker.io docker-compose-v2
systemctl enable docker
systemctl restart docker

echo "== Tailscale, for getting in from outside"
if ! command -v tailscale >/dev/null; then
  # shellcheck source=/dev/null
  codename="$(. /etc/os-release && echo "$VERSION_CODENAME")"
  repository="https://pkgs.tailscale.com/stable/ubuntu/$codename"
  curl -fsSL "$repository.noarmor.gpg" -o /usr/share/keyrings/tailscale-archive-keyring.gpg
  curl -fsSL "$repository.tailscale-keyring.list" -o /etc/apt/sources.list.d/tailscale.list
  apt-get update
  apt-get install --yes tailscale
fi
if ! tailscale status >/dev/null 2>&1; then
  tailscale up --hostname=casa --advertise-tags=tag:server --accept-dns=false
fi
tailscale set --auto-update

echo "== Site, updated every 10 minutes"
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

echo "== Final check"
./check-security.sh
