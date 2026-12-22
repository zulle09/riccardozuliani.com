#!/usr/bin/env bash
# Check on the PC itself that the protections are in place. Run with sudo.
set -u
cd "$(dirname "$(readlink -f "$0")")" || exit 1

failed=0
# report DESCRIPTION: ok if the previous command succeeded.
report() {
  if [ "$?" -eq 0 ]; then
    echo "ok      $1"
  else
    echo "FAILED  $1"
    failed=1
  fi
}
in_container() { docker compose exec -T caddy "$@" >/dev/null 2>&1; }

firewall="$(ufw status verbose)"
[[ "$firewall" == *"Status: active"*"deny (incoming)"* ]]
report "firewall on, incoming connections closed"

# Loopback and Tailscale's own addresses do not count.
listening="$(ss -Htln | awk '{print $4}' | grep -vE '^(127\.|\[::1\]|100\.|\[fd7a:)|:22$')"
[ -z "$listening" ]
report "nothing listens except SSH $listening"

mkdir -p /run/sshd
ssh_settings="$(sshd -T)"
[[ "$ssh_settings" == *"passwordauthentication no"* && "$ssh_settings" == *"permitrootlogin no"* ]]
report "SSH with a key only, no root"

lan_address="$(ip route get 1.1.1.1 | sed -n 's/.* src \([^ ]*\).*/\1/p')"
router="$(ip route show default | awk '{print $3; exit}')"
[[ "$(iptables -S DOCKER-USER)" == *"-d 192.168.0.0/16 -i br-+ ! -o br-+ -j REJECT"* ]] &&
  ! in_container nc -z -w 2 "$router" 80 && ! in_container nc -z -w 2 "$router" 53 &&
  ! in_container nc -z -w 2 "$lan_address" 22
report "containers cannot reach the home network"

in_container nc -z -w 5 www.cloudflare.com 443
report "containers can reach the internet"

if [ ! -L crm/.env ]; then
  echo "-       CRM not installed yet"
elif ! mountpoint -q /srv/crm; then
  echo "-       CRM and form off until you run: sudo $PWD/crm/unlock.sh"
else
  [[ "$(lsblk -nso TYPE "$(findmnt -no SOURCE /srv/crm)" 2>/dev/null)" == *crypt* ]] &&
    [ -z "$(swapon --show)" ]
  report "CRM data encrypted"
  if [ ! -e /srv/crm/backup.conf ]; then
    echo "-       CRM backups not set up yet: sudo $PWD/crm/setup-backups.sh"
  else
    [ -n "$(find /srv/crm/backups/last -mmin -2880 2>/dev/null)" ]
    report "CRM backed up in the last two days"
  fi
fi

[ "$(systemctl is-enabled unattended-upgrades)" = enabled ]
report "automatic updates on"

tailscale status >/dev/null 2>&1
report "Tailscale connected"

# A tunnel that has just started needs a few seconds.
for _ in 1 2 3 4 5 6; do
  docker compose exec -T cloudflared cloudflared tunnel --metrics 127.0.0.1:20241 ready >/dev/null 2>&1 && break
  sleep 5
done
docker compose exec -T cloudflared cloudflared tunnel --metrics 127.0.0.1:20241 ready >/dev/null 2>&1
report "Cloudflare tunnel connected"

exit "$failed"
