#!/usr/bin/env bash
# Test the homepage's scripts in a headless Chrome: the menu's scrolling and
# underline, the contact window and the contact form (see test/test_site.py).
# Needs Docker, Python 3 and an internet connection; nothing is sent to
# Web3Forms. Run it before pushing:
#
#   ./test.sh
#
# It tests the local preview if one is running (./preview.sh), so what you see
# is what is tested; otherwise it starts one, and stops it afterwards. The
# first run downloads a Chrome image (about 1 GB).
#
# Linux only: Chrome reaches the preview through the host's network.
set -euo pipefail
cd "$(dirname "$0")"

site=http://127.0.0.1:4000/
port=9333                  # Chrome's DevTools port, on 127.0.0.1
chrome=nkons-test-chrome   # Docker container name
started_preview=

cleanup() {
  docker rm -f "$chrome" >/dev/null 2>&1 || true
  if [ -n "$started_preview" ]; then
    docker stop nkons-preview >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

up() {
  python3 -c "import urllib.request; urllib.request.urlopen('$site', timeout=2)" 2>/dev/null
}

if ! up; then
  echo "Starting the preview (the first run takes a few minutes)..."
  started_preview=1
  ./preview.sh </dev/null >/dev/null 2>&1 &
  for _ in $(seq 150); do up && break; sleep 2; done
  up || { echo "The preview did not start; run ./preview.sh to see why." >&2; exit 1; }
fi

docker rm -f "$chrome" >/dev/null 2>&1 || true   # left over from an interrupted run
docker run -d --rm --name "$chrome" --network host zenika/alpine-chrome \
  --no-sandbox --disable-gpu \
  --remote-debugging-address=127.0.0.1 --remote-debugging-port="$port" \
  about:blank >/dev/null

SITE_URL=$site CDP_PORT=$port python3 -B test/test_site.py
