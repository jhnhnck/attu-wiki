#!/bin/sh
# SPDX-License-Identifier: MIT
set -eu

cd "$(dirname "$0")/.."
environment=${1:-}
[ "$#" -gt 0 ] && shift
case "$environment" in
    dev|prod) ;;
    *) echo "usage: sh build/release-compose.sh dev|prod COMPOSE_COMMAND ..." >&2; exit 2 ;;
esac
exec docker compose --project-directory . --env-file .env -f "deploy/$environment/compose.yml" "$@"
