#!/bin/sh
# SPDX-License-Identifier: MIT
set -eu

cd "$(dirname "$0")/.."
environment=${1:-}
[ "$#" -gt 0 ] && shift
set -- -f docker-compose.release.yml "$@"
case "$environment" in
    dev) set -- -f docker-compose.dev.yml -f docker-compose.upgrade-dev.yml "$@" ;;
    prod) set -- -f docker-compose.prod.yml "$@" ;;
    *) echo "usage: sh build/release-compose.sh dev|prod COMPOSE_COMMAND ..." >&2; exit 2 ;;
esac
unset WEB_IMAGE SCHEDULER_IMAGE LINKS_IMAGE
exec docker compose --env-file .env --env-file release.env "$@"
