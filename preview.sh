#!/usr/bin/env bash
# Build the site and serve it at http://localhost:4000 using Docker, with the
# same Jekyll version and plugins as GitHub Pages. Nothing is pushed anywhere.
#
#   ./preview.sh            what would go live
#   ./preview.sh --drafts   also show unpublished posts from _drafts/
#
# Stop it with Ctrl-C, or: docker stop nkons-preview
set -euo pipefail
cd "$(dirname "$0")"

image=ruby:3.3
gems=nkons-site-gems   # Docker volume that caches installed gems between runs

docker volume create "$gems" >/dev/null
docker run --rm -v "$gems":/gems "$image" chown "$(id -u):$(id -g)" /gems

tty=()
[ -t 0 ] && tty=(-it)

exec docker run --rm "${tty[@]}" --name nkons-preview \
  --user "$(id -u):$(id -g)" \
  -e HOME=/tmp -e BUNDLE_PATH=/gems -e BUNDLE_APP_CONFIG=/gems/.config \
  -v "$PWD":/site -w /site -v "$gems":/gems \
  -p 127.0.0.1:4000:4000 \
  "$image" \
  bash -c 'bundle install --quiet && exec bundle exec jekyll serve --host 0.0.0.0 "$@"' bash "$@"
