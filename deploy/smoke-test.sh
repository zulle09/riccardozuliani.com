#!/usr/bin/env bash
# Start an image and check the responses that matter. Usage: smoke-test.sh IMAGE
set -euo pipefail

container="$(docker run --detach --publish 127.0.0.1::80 "$1")"
trap 'docker rm --force "$container" >/dev/null' EXIT
address="$(docker port "$container" 80/tcp)"

# check HOST PATH EXPECTED: EXPECTED is matched against status line and headers.
check() {
  local response
  response="$(curl --silent --show-error --head --retry 10 --retry-connrefused --retry-all-errors \
    --retry-delay 1 --header "Host: $1" "http://$address$2")"
  if ! grep --quiet --ignore-case --extended-regexp "$3" <<<"$response"; then
    printf 'FAIL %s%s: expected "%s", got:\n%s\n' "$1" "$2" "$3" "$response" >&2
    exit 1
  fi
  echo "ok   $1$2  $3"
}

site=riccardozuliani.com
asset="$(docker exec "$container" sh -c 'cd /srv && ls _astro/*.css _astro/*.woff2 | head -n 1')"

check "$site" / '^HTTP/1.1 200'
check "$site" / '^cache-control: public, max-age=600'
check "$site" / "^content-security-policy: frame-ancestors 'none'"
check "$site" /Riccardo_Zuliani_CV.pdf '^content-type: application/pdf'
check "$site" /email/banner.png '^HTTP/1.1 200'
check "$site" "/$asset" '^cache-control: .*immutable'
check "$site" /missing '^HTTP/1.1 404'
check "$site" /missing '^content-type: text/html'
check "www.$site" '/a?b=1' '^location: https://riccardozuliani.com/a\?b=1'
check "redazione.$site" / '^HTTP/1.1 200'
check "redazione.$site" / "^content-security-policy: default-src 'none'; .*connect-src 'self' blob: data: https://api.github.com https://www.githubstatus.com;"
check "redazione.$site" / '^cache-control: private, no-cache'
check unknown.example / '^HTTP/1.1 404'
check "$site" /crm '^location: https://crm.riccardozuliani.com/'
check "$site" /admin/ '^location: https://crm.riccardozuliani.com/'
