#!/usr/bin/env bash
# Containers may talk to each other and to the internet, never to the home
# network: a break-in stays inside its container. The router counts as home too,
# so docker-daemon.json gives containers public name servers. Run every time
# Docker starts (see install.sh); if it fails, Docker does not start.
set -euo pipefail

iptables --flush DOCKER-USER

# br-+ and docker0 are Docker's own bridges; everything else leaves the PC.
for bridge in br-+ docker0; do
  for range in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 100.64.0.0/10; do
    iptables --append DOCKER-USER --in-interface "$bridge" ! --out-interface br-+ \
      --destination "$range" --jump REJECT
  done
done
