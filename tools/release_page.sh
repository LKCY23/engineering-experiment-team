#!/bin/sh
# Builds the status page and packs it as the file that each release carries: tools/release_page.sh <where to write it>
set -e
cd "$(dirname "$0")/.."
pnpm --dir status/ui install --frozen-lockfile --silent
pnpm --dir status/ui build >/dev/null
tar -czf "$1/status-page.tar.gz" -C status/ui/dist .
echo "$1/status-page.tar.gz"
