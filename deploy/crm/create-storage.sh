#!/usr/bin/env bash
# Create the encrypted storage that holds everything the CRM saves. Run once, with sudo, before
# create-env.sh. Usage: create-storage.sh [SIZE], 20G if left out.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

image=/var/lib/riccardozuliani-crm.img
folder=/srv/crm

if [ "$EUID" -ne 0 ]; then
  echo "Run this script with sudo: sudo $0" >&2
  exit 1
fi
if [ -e "$image" ]; then
  echo "$image already exists. To open it: sudo ./unlock.sh" >&2
  exit 1
fi

apt-get install --yes --quiet cryptsetup-bin >/dev/null

# What is in memory must not end up on the plain disk.
swapon --show=NAME,TYPE --noheadings | while read -r name type; do
  swapoff "$name"
  if [ "$type" = file ]; then rm "$name"; fi
done
sed -i -E '/^[^#]\S*\s+\S+\s+swap\s/s/^/# /' /etc/fstab

echo "Choose the passphrase and save it in your password manager: without it the data is lost."
trap 'cryptsetup close crm 2>/dev/null; rm -f "$image"' ERR INT
(umask 077 && fallocate --length "${1:-20G}" "$image")
cryptsetup luksFormat --type luks2 --batch-mode --verify-passphrase "$image"
echo "Once more, to open it:"
cryptsetup open "$image" crm
mkfs.ext4 -q -m 0 /dev/mapper/crm
trap - ERR INT

# While the storage is locked nothing can write here, so the CRM cannot start on the plain disk.
install -d -m 700 "$folder"
chattr +i "$folder"

# When the PC turns off, Docker stops before the storage is closed. The second unit is LVM's, which
# would otherwise unmount it early.
cat > /etc/systemd/system/docker.service.d/crm-storage.conf <<UNIT
[Unit]
After=srv-crm.mount blk-availability.service
UNIT
systemctl daemon-reload

mount -o nodev,nosuid /dev/mapper/crm "$folder"
chmod 700 "$folder"
echo "The storage is ready in $folder. After every restart: sudo $PWD/unlock.sh"
