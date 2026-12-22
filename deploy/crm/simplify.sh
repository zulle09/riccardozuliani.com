#!/usr/bin/env bash
# Leave only requests, clients, projects and payments in the CRM's menu. Run once, after creating
# the organization.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

docker compose exec -T crm-payments python /simplify.py
