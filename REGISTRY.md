# MediaWiki 1.46 rollout through GitLab

## Rolling releases

Enable the project container registry and protect Git tag patterns `*-dev` and `*-prod`. Restrict production tags to release maintainers. Use a Docker-in-Docker runner tagged `docker` on the servers' architecture with access to the GitLab package API and upstream dependencies. Keep host credentials and database dumps off the runner.

The wiki release number tracks the MediaWiki branch (46 for REL1_46) with its own minor and patch numbers. For example, the first deployment of MediaWiki 1.46.2 can be wiki release 46.0.0.

| Protected Git tag | Exact image tag | Latest patch | Latest minor and patch |
|---|---|---|---|
| `46.0.0-dev` | `46.0.0-dev` | `46.0-dev` | `46-dev` |
| `46.0.0-prod` | `46.0.0-prod` | `46.0-prod` | `46-prod` |

1. Push a new dev tag on the reviewed commit. The [images job](.gitlab-ci.yml) builds web, scheduler and links, resolves the latest stable NovaWebhook 4.x and runs the offline R2 tests. Wait for the entire job to pass before pulling. Registry updates across images are sequential.
2. Rehearse on dev. Check the version and revision of the images you actually ran before promotion.
3. Push the corresponding production tag on the **same commit**. CI pulls the exact dev version, checks its revision, reruns tests and publishes the production tags. Keep the dev images until promotion completes. Use a new patch number for a fresh build.

Only protected version-tag push and web pipelines publish. Branches and merge requests run the build and checks. Older releases can update their minor line without moving a newer major alias backward. GitLab retains source-revisions.txt for inspection.

## Prepare the hosts

Use Compose v2 with `!reset` support and the matching host configuration. Save the previous image versions and configuration for rollback. The wrapper selects the environment suffix. The default repository is `registry.auroch-vector.ts.net/jhn/attu-project-wiki`. Set `IMAGE_REPOSITORY` in the host's `.env` if GitLab reports a different CI_REGISTRY_IMAGE. Set `WIKI_VERSION=46.0` to follow just that minor line or `WIKI_VERSION=46.0.0` to select one release. Leave it unset for the rolling 46 series. Authenticate with a read_registry deploy token if needed.

```sh
docker login registry.auroch-vector.ts.net
wiki_release() { sh build/release-compose.sh dev "$@"; }
wiki_release config --images
wiki_release pull mediawiki job-update scheduler link_app
for image in $(wiki_release config --images | grep -E '/(web|scheduler|links):' | sort -u); do
    docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.version"}} {{index .Config.Labels "org.opencontainers.image.revision"}}' "$image"
done
```

Confirm all three versions and revisions agree. Repeat the pull after a successful pipeline if they differ. Always pull before updating. Compose uses the local copies during startup so the migration and web service use the images just reviewed. The wrapper preserves the dev rehearsal overrides. MariaDB and Redis keep their separate images and volumes.

## Seed R2 before starting dev

On the production host, use the production read/write key and keep `ATTU_R2_ENABLED=0`. Leave the existing wiki on its local volume. Pull only the new scheduler for the transfer. Confirm the volume exists and contains the expected media before mounting it.

```sh
docker volume inspect attu-prod-images
SCHEDULER_IMAGE=$(sh build/release-compose.sh dev config --images | grep '/scheduler:' | sort -u)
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

Wait for the matching production tag pipeline to pass and confirm the production checkout has the reviewed configuration. Define `wiki_release() { sh build/release-compose.sh prod "$@"; }` and repeat the image listing and pull. Close traffic, drain writes, stop workers and take fresh database, media and Redis snapshots. With R2 still off, repeat plan, migrate and verify. Resolve all differences before switching. Set `ATTU_R2_ENABLED=1` with the production key and repeat the update and startup commands above. Check production health, cache refresh, upload, replacement, deletion, restoration and a local backup restore before reopening.

If the upgrade fails, keep traffic closed. Restore the previous checkout, exact image tags, environment, matching database, Redis and media snapshots before restarting. After new writes, reconcile them first. An image downgrade alone cannot undo schema or storage changes.
