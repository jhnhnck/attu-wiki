# MediaWiki 1.46 rollout through GitLab

## Build once

Enable the project container registry and protect `dev`. Use a Docker-in-Docker runner tagged `docker` on the servers' architecture. Its build containers need access to the GitLab package API for signed NovaWebhook 4.x releases and to upstream dependencies. Keep server credentials and database dumps off the runner.

Push the reviewed commit to protected `dev` or run its pipeline in GitLab. The [images job](.gitlab-ci.yml) builds web, scheduler and links together, checks the images and exercises R2 against a disposable mock. Only push and web pipelines on protected `dev` or protected numeric tags such as `1.2.3` publish. Other builds only test. Each build resolves the current stable NovaWebhook 4.x.

Download the successful job's `release.env` and `source-revisions.txt`. Retain them with the release and keep its registry tags available for rollback. Reuse that exact artifact for production. A new tag pipeline builds another candidate that needs its own rehearsal.

## Prepare the hosts

Work from the server checkout matching `RELEASE_SHA` in the artifact. Save the previous release file and image IDs first. Put `release.env` beside the host's private `.env`. Use Compose v2 with `!reset` support. Authenticate with a read_registry deploy token if pulls require login. Use the registry host from WEB_IMAGE.

```sh
git rev-parse HEAD
grep '^RELEASE_SHA=' release.env
docker login registry.auroch-vector.ts.net
wiki_release() { sh build/release-compose.sh dev "$@"; }
wiki_release config --images
wiki_release pull mediawiki job-update scheduler link_app
```

Use the wrapper for subsequent releases too. It selects the host files explicitly, keeps rehearsal settings on dev, and applies [the registry overlay](docker-compose.release.yml) last. Plain Compose may select older local images. MariaDB and Redis keep their separate images and volumes.

## Seed R2 before starting dev

On the production host, use the production read/write key and keep `ATTU_R2_ENABLED=0`. Leave the existing wiki on its local volume. Pull only the new scheduler for the transfer. Confirm the volume exists and contains the expected media before mounting it.

```sh
docker volume inspect attu-prod-images
SCHEDULER_IMAGE=$(sed -n 's/^SCHEDULER_IMAGE=//p' release.env)
docker pull "$SCHEDULER_IMAGE"
```

In that shell follow [the transfer procedure](README.md#production-cutover) through verification only. Review the plan, pause media changes and workers, take a matching SQL and media backup, then migrate and verify. Check public originals and branding through bucket.attuproject.org and confirm private paths return 403. Keep media changes paused through rehearsal if possible. If resumed, reconcile replacements and deletions during the final freeze. Migration only adds missing objects.

## Rehearse on dev

Use an isolated dev database restored from the matching backup, the dev read-only R2 key and `ATTU_R2_ENABLED=1`. Check the external network attu_dev, writable attu-dev-images volume, sitemap directory, files/listed_ip_30_all.txt and files/dotfiles. The dev database imports attu-wiki-backup.sql only on first initialization. Preserve the existing database volume and avoid Compose down. For a fresh dev stack run `wiki_release up -d --wait database redis` after preparing the SQL file.

Confirm database and redis are healthy. Stop traffic and background writes before changing schema. Run each command only if the preceding one succeeds.

```sh
wiki_release ps
wiki_release stop mediawiki scheduler
wiki_release up --no-build --no-deps --force-recreate --exit-code-from job-update job-update
wiki_release up -d --no-build --no-deps --force-recreate --wait mediawiki scheduler link_app
wiki_release ps -a
wiki_release logs --tail 80 job-update mediawiki scheduler
```

Check the update and module imports, Main Page, Special:Version, login, file history, a new thumbnail, old image URLs and logos. Verify originals come from R2, new dev thumbnails stay local and uploads are disabled. Check /api.php with a read-only query like doom-bot's wiki client. Keep mail and notifications disabled. Stop on any failure.

## Promote after dev passes

Use the same release file and checkout on production. Define `wiki_release() { sh build/release-compose.sh prod "$@"; }` and repeat the image listing and pull. Close traffic, drain writes, stop workers and take fresh database, media and Redis snapshots. With R2 still off, repeat plan, migrate and verify. Resolve all differences before switching. Set `ATTU_R2_ENABLED=1` with the production key and repeat the update and startup commands above. Check production health, cache refresh, upload, replacement, deletion, restoration and a local backup restore before reopening.

If the upgrade fails, keep traffic closed. Restore the previous checkout, images, environment, matching database, Redis and media snapshots before restarting. After new writes, reconcile them first. An image downgrade alone cannot undo schema or storage changes.
