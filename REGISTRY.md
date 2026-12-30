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

## Standalone server setup

Download **one** file from the successful images job artifacts. Choose [dev](deploy/dev/compose.yml) or [production](deploy/prod/compose.yml) and save it as `compose.yml` beside the host's private `.env`. Use the first standalone release (46.0.2 or newer if released in sequence). The older 46.0.1 images lack the embedded rehearsal settings and link mapping. The server only needs Docker with Compose v2 and access to the registry over Tailscale. No checkout, wrapper or build tools are required.

Remove old `COMPOSE_FILE` and `COMPOSE_PROJECT_NAME` overrides from the environment and shell. Use the [environment variable list](README.md#environment-variables). Keep production credentials off dev. Use separate database and wiki secrets. The image repository defaults to `registry.auroch-vector.ts.net/jhn/attu-project-wiki`. Override `IMAGE_REPOSITORY` if GitLab reports a different CI_REGISTRY_IMAGE. Leave `WIKI_VERSION` unset for 46, use `46.0` for that minor line or a full release number for rollback. Compose selects the environment suffix.

Keep the host's `files/listed_ip_30_all.txt` (StopForumSpam list), `files/dotfiles/` (public verification files) and `sitemap/` alongside the Compose file. The production scheduler needs write access to the list as UID 1000. The links service loads the mapping baked into the image. Publish a new release to update it.

From the deployment directory, log in with a read_registry deploy token if authentication is required. Pull after the publishing job has finished.

```sh
docker compose config -q
docker compose config --images
docker compose pull
for image in $(docker compose config --images | grep -E '/(web|scheduler|links):' | sort -u); do
    docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.version"}} {{index .Config.Labels "org.opencontainers.image.revision"}}' "$image"
done
```

Confirm all three application versions and revisions agree. For an application-only update, use `docker compose pull mediawiki job-update scheduler link_app` to leave MariaDB and Redis unchanged.

## Prepare dev while R2 is copying

Use the read-only R2 credentials, `ATTU_R2_ENABLED=1` and `ATTU_R2_PUBLIC_DOMAIN=bucket.attuproject.org`. Place the matching uncompressed, wiki-only SQL dump in `attu-wiki-backup.sql`. MariaDB needs read access to this file. Keep it private and outside the web root.

**Existing dev database** — Before replacing containers, take a backup and identify the current volume.

```sh
docker inspect attu-dev-database-1 --format '{{range .Mounts}}{{if eq .Destination "/var/lib/mysql"}}{{.Type}} {{.Name}}{{end}}{{end}}'
```

To reuse an anonymous volume, set `ATTU_DEV_DB_VOLUME` in dev's `.env` to the exact volume name printed above. Keep the original database password. An initialized volume skips SQL import. Stop if the existing database uses a bind mount. Plan its migration separately.

**Fresh dev only** — Check for existing resources first. Create missing dev resources on the dev Docker host. Use an empty database volume for a fresh import.

```sh
mkdir -p files/dotfiles sitemap
docker network create attu_dev
docker volume create attu-dev-images
docker volume create attu-dev-database
test -s attu-wiki-backup.sql && test -s files/listed_ip_30_all.txt &&
    docker compose up -d --wait --wait-timeout 1800 database redis
```

Check the database logs for successful import. Leave the wiki, update job and scheduler stopped until R2 verification passes.

## Seed R2 from production

Keep the original production services on local storage with `ATTU_R2_ENABLED=0`. With production read/write credentials, pull only the dev scheduler for the standalone transfer. Confirm the production source volume is populated.

```sh
docker volume inspect attu-prod-images
SCHEDULER_IMAGE=registry.auroch-vector.ts.net/jhn/attu-project-wiki/scheduler:46-dev
docker pull "$SCHEDULER_IMAGE"
```

Follow [the transfer procedure](README.md#production-cutover) through verification only. Pause media changes and workers, back up SQL and media together, migrate and verify. Confirm public originals and logos load and private paths return 403. Reconcile replacements and deletions during the final freeze if writes resume.

## Start the dev wiki

After verification, run the following for a fresh dev instance. Compose waits for healthy database and Redis services, then runs the schema update and module imports before starting the wiki and scheduler.

```sh
docker compose up -d
docker compose ps -a
docker compose logs --tail 80 job-update mediawiki scheduler
```

Require job-update to exit 0. Check Main Page, Special:Version, login, file history, thumbnails, old image URLs, logos and a read-only /api.php query. Originals should come from R2, dev thumbnails stay local, and uploads, email and Discord should be disabled.

## Promote and update existing installations

After dev passes, publish the matching production tag. Use the production Compose file with the existing attu_prod network, attu-prod-database, attu-prod-images and attu-prod-redis-data volumes. Preserve the production host mounts for backups, journals and certificates. Save the previous versions and configuration. Pull and verify the images as above.

Before any schema upgrade close traffic, drain writes, stop workers and take database, media and Redis snapshots. For production cutover repeat the R2 plan, migration and verification while R2 is still off. Resolve differences before enabling R2 with the production key. With database and Redis already healthy, run each command only after the previous one succeeds.

```sh
docker compose stop mediawiki scheduler
docker compose up --no-deps --force-recreate --exit-code-from job-update job-update
docker compose up -d --no-deps --force-recreate --wait mediawiki scheduler link_app
docker compose ps -a
```

Verify cache refresh, upload, replacement, deletion, restoration and local backup restore before reopening. For rollback keep traffic closed and restore the previous Compose file, image versions, environment and matching database, Redis and media snapshots. Reconcile any new writes first.
