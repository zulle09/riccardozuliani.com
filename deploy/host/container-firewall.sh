#!/usr/bin/env bash
# Containers may talk to each other and to the internet, never to the home
# network: a break-in stays inside its container. Run every time Docker starts
# (see install.sh); if it fails, Docker does not start.
set -euo pipefail

iptables --flush DOCKER-USER

# Name lookups go through whatever resolver the PC uses, often the router.
iptables --append DOCKER-USER --protocol udp --dport 53 --jump RETURN
iptables --append DOCKER-USER --protocol tcp --dport 53 --jump RETURN

# br-+ and docker0 are Docker's own bridges; everything else leaves the PC.
for bridge in br-+ docker0; do
  for range in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 100.64.0.0/10; do
    iptables --append DOCKER-USER --in-interface "$bridge" ! --out-interface br-+ \
      --destination "$range" --jump REJECT
  done
done
