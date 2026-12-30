#!/bin/sh
# SPDX-License-Identifier: MIT
set -eu

# Resolve each deployment without any of the repository's other files.
tmp=$(mktemp -d)
trap 'rm -f "$tmp/compose.yml" "$tmp/.env"; rmdir "$tmp"' EXIT
printf 'ATTU_DB_PASSWORD=fixture\n' > "$tmp/.env"
unset COMPOSE_FILE COMPOSE_PROJECT_NAME WIKI_VERSION
for channel in dev prod; do
    cp "deploy/$channel/compose.yml" "$tmp/compose.yml"
    (
        cd "$tmp"
        docker compose config -q
        images=$(docker compose config --images)
        for name in web scheduler links; do
            printf '%s\n' "$images" | grep -q "/$name:46-$channel$"
        done
        if docker compose config --no-path-resolution | grep -Eq 'build:|source: \./(config|link_app|scripts)/'; then
            echo "Unexpected checkout dependency in $channel" >&2
            exit 1
        fi
    )
done
