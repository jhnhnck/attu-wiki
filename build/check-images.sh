#!/bin/sh
# SPDX-License-Identifier: MIT
set -eu

revision=${CI_COMMIT_SHA:-local}
web=attu-ci-web:$revision
scheduler=attu-ci-scheduler:$revision
links=attu-ci-links:$revision

for image in "$web" "$scheduler" "$links"; do
    test "$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")" = "$revision"
done

docker run --rm --network none --entrypoint sh "$web" -ec '
    test -x /usr/bin/ploticus
    test -x /usr/bin/convert
    test -s /app/mediawiki/resources/assets/attu-olive.svg
    php -l /app/mediawiki/LocalSettings.php
    php -l /app/mediawiki/LocalSettings.rehearsal.php
    BUILD_TYPE=dev ATTU_R2_ENABLED=1 frankenphp validate --config /etc/frankenphp/Caddyfile
    ATTU_R2_ENABLED=1 frankenphp validate --config /etc/frankenphp/Caddyfile
'
docker run --rm --network none -w /app/link_app --entrypoint python "$links" -c 'from main import create_app; create_app()'
docker run --rm --network none --user www-data --entrypoint php "$scheduler" -l /app/mediawiki/LocalSettings.rehearsal.php

docker run --rm --network none --entrypoint cat "$web" /app/source-revisions.txt > source-revisions.txt
docker run --rm --network none --entrypoint cat "$scheduler" /app/source-revisions.txt > scheduler-revisions.txt
cmp source-revisions.txt scheduler-revisions.txt
grep '^NovaWebhook ' source-revisions.txt

# the DinD daemon cannot bind mount the job container's checkout
fixture=$(docker create --network none --user root --entrypoint sh "$scheduler" -ec 'chmod 755 /fixture; chmod 644 /fixture/*.php; exec zsh /fixture/run.zsh')
trap 'docker rm -f "$fixture" >/dev/null' EXIT
docker cp tests/r2 "$fixture:/fixture"
docker start -a "$fixture"
test "$(docker inspect -f '{{.State.ExitCode}}' "$fixture")" = 0
