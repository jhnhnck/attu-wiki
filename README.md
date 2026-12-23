# Attu Project Wiki

scripts, configs, and other bits that run the [Attu Project](https://attuproject.org) wiki on Docker. image builds target MediaWiki 1.46.2; migration and deployment status live in the [upgrade plan](.claude/plans/mediawiki-1-46/plan.md).

## architecture

the wiki runs as a multi-container Docker Compose application:

| service | description |
|---|---|
| **mediawiki** | FrankenPHP (Caddy + PHP 8.4) application server on port 8080 |
| **database** | MariaDB 12 |
| **redis** | object cache, session store, parser cache, and job queue backend |
| **scheduler** | cron runner (Supercronic) for background jobs, backups, and maintenance |
| **job-update** | init container that runs DB migrations before the wiki starts |
| **link_app** | TOML-configured shortener for `links.attuproject.org`; separate Python container |

web jobs are fully decoupled from page loads (`$wgJobRunRate = 0`); the scheduler drains the Redis-backed job queue every 2 minutes. all containers log to journald.

the shortener reads [link_app/links.toml](link_app/links.toml) and runs independently of the wiki and database. [shortener setup and host Caddy spec](link_app/README.md) cover routing, startup, and recovery. YOURLS is removed from Compose; existing database data and backups remain untouched. an existing YOURLS container must release its listener before the replacement starts; production shutdown is operator-owned.

host migrations now dump only `attu_wiki` to `attu-wiki-only-prod.sql.gz`. the distinct filename prevents reuse of earlier multi-database migration dumps, which remain untouched.

## setup

### environment variables

```env
# wiki secrets
ATTU_SECRET_KEY
ATTU_UPGRADE_KEY

# webhooks
ATTU_WIKI_WEBHOOK
ATTU_WIKI_WEBHOOK_ALT
ATTU_SCRIPTS_WEBHOOK
ATTU_WEBHOOK_ICON

# betterstack
TASKS_HEARTBEAT_KEY

# database
ATTU_DB_PASSWORD

# proton (smtp)
SMTP_USERNAME
SMTP_PASSWORD

# cloudflare turnstile (captcha)
TURNSTILE_SITE_KEY
TURNSTILE_SECRET_KEY
```

### building

```bash
BUILD_TYPE='dev' ln -s docker-compose.${BUILD_TYPE}.yml docker-compose.yml
docker compose up -d --build
```

`BUILD_TYPE` controls which compose file is symlinked and toggles dev-specific behavior in the Dockerfile and `LocalSettings.php`.

### NovaWebhook releases

Each wiki build selects the highest stable NovaWebhook `4.x` release from [GitLab project 17](https://gitlab.xffxe4.lol/pkgs/mediawiki-extensions). The builder needs Tailscale access to `gitlab.auroch-vector.ts.net`. A new minor or patch release is picked up on the next build. Moving to another major requires changing `MAJOR` in [the resolver](build/novawebhook.py).

The build verifies the selected release against [the trusted public key](config/keys/attu-artifacts.pub), checks the archive and requirements, and records the result in `/app/source-revisions.txt` and `/app/NovaWebhook.pin.json`. Missing stable releases or failed checks stop the build. Snapshots and prereleases are excluded. Run `uv run build/test_novawebhook.py` with Minisign and zstd on PATH for offline tests.

Compose disables layer caching for the wiki builds to force fresh discovery. For direct Buildx builds, include `--no-cache-filter novawebhook` to refresh just that stage. Running containers and retained rehearsal images stay unchanged until replaced.

For rollback, save `/app/NovaWebhook.pin.json` from a known good image. Pass its contents for one build, for example `NOVAWEBHOOK_ROLLBACK="$(cat NovaWebhook.pin.json)" docker compose -f docker-compose.dev.yml build`. The build verifies that version, source commit and digest. Omit the override to resume automatic updates.

### 1.46 development rehearsal

the upgraded dev checkout selects `docker-compose.dev.yml:docker-compose.upgrade-dev.yml` through `COMPOSE_FILE` in its local `.env`. the override uses the retained `1.46.2-r2` images, removes build directives, and loads `config/LocalSettings.rehearsal.php` in web, init and scheduler containers. mail, Discord and script notification credentials are disabled. ordinary dev jobs still run; other scheduled tasks retain their usual simulation behavior.

```bash
docker compose -f docker-compose.dev.yml -f docker-compose.upgrade-dev.yml up -d --no-build
```

the override requires the locally retained images listed in the [phase-2 inventory](.claude/plans/mediawiki-1-46/candidate-images-phase2.json). `mediawiki.compat.Dockerfile` derives them from the exact phase-1 candidates and applies only the Drafts hook patch; use `CANDIDATE_IMAGE` and `RUNTIME_USER=doom` for scheduler images. the normal Dockerfile also applies that patch for future builds, whose moving inputs must be verified again. production uses its separate Compose file and has not been upgraded by these commands. snapshot data, credentials, browser sessions and private test output stay under ignored `.local/mediawiki-1-46/`.

### dev vs prod

| | dev | prod |
|---|---|---|
| wiki port | `127.0.1.5:8080` | `127.0.1.3:8080` |
| shortener port | `127.0.1.5:8081` | `127.0.1.4:8080` |
| server url | `dev.attuproject.org` | `attuproject.org` |
| database | ephemeral (loaded from backup SQL) | persistent volume |
| redis | ephemeral | periodic save, persistent volume |
| composer | includes dev dependencies | `--no-dev` |
| NovaWebhook | latest stable 4.x | latest stable 4.x |
| backups | not mounted | `/srv/backups/attu-wiki` |
| scheduled tasks | simulated (printed, not run) | active |

## scheduled tasks

all tasks run via Supercronic in the scheduler container and route through `entry.zsh`, which sends Discord alerts on failure and pings BetterStack on success.

| schedule | task | description |
|---|---|---|
| every 2 min | `task:run-jobs` | drains MediaWiki job queue (3 parallel workers) |
| every 15 min | `task:error-rate-monitor` | reads Caddy access logs from journald, alerts on >1.5% 5xx rate |
| daily 18:00 | `backup:database` | MariaDB dump compressed with bzip2 |
| every 3 days 18:00 | `backup:images` | tar archive of uploaded images (excludes thumbs) |
| 1st of month 20:00 | `chore:bundle-backups` | compacts daily SQL backups into monthly archives |
| daily 00:30 | `chore:clean-upload-stash` | cleans abandoned upload stash files |
| daily 20:00 | `chore:regenerate-sitemap` | regenerates XML sitemap |
| every 3 days 20:00 | `chore:spam-list-refresh` | downloads fresh StopForumSpam IP blocklist |
| every 7 days 20:00 | `chore:templates-refresh` | imports templates from English Wikipedia |

full reference: [notes/features/scheduled-tasks.md](notes/features/scheduled-tasks.md).

## tech

| tool | role |
|---|---|
| FrankenPHP | Caddy-based PHP application server (no separate Nginx/Apache) |
| Supercronic | container-friendly cron daemon, built from source in a Go build stage |
| Redis | object cache, sessions, parser cache, and job queue |
| Citizen | default skin, from StarCitizenTools |
| Cloudflare Turnstile | CAPTCHA for account creation |
| ProtonMail | SMTP provider for wiki notifications |
| discord.sh | formatted Discord webhook alerts for operational events |
| NovaWebhook | signed GitLab package for wiki activity and exception notifications |
| cysystemd + pydantic | used by the error rate monitor to read and parse journald entries |

### custom namespaces

three custom content namespaces: **Story** (100), **Record** (102), and **Dict** (104), each with an associated talk namespace. the default `Talk` namespace is renamed to `Meta`.

### local patches

patches applied at build time to upstream code:

| patch | target |
|---|---|
| `listfiles-pagination-form.patch` | MediaWiki core (Special:ListFiles next-page) |
| `listfiles-pagination-order.patch` | MediaWiki core (Special:ListFiles next-page) |
| `mediawiki-composer-security.patch` | MediaWiki core (updated Guzzle, JWT and Symfony YAML pins) |
| `citizen-viewport.patch` | Citizen skin |
| `drafts-edit-filter.patch` | Drafts (supported edit hook; preserves non-JavaScript drafts) |

Core and TemplateStyles both override the upstream development CodeSniffer pin before Composer resolves dependencies, including in `--no-dev` builds.

the sidebar and invalid-title search fixes are upstream in 1.46.2. each image records resolved source revisions, patch hashes and Composer lock hashes in `/app/source-revisions.txt`; reuse verified images for migration rather than rebuilding floating dependencies at cutover.

## credits

-[StarCitizenTools/sct-docker-images](https://github.com/StarCitizenTools/sct-docker-images) was used as a basis for this project.

## license

code in this repository is available under the MIT license; see [LICENSE.md](LICENSE.md) for details.

## see also

- [notes/agents.md](notes/agents.md) - agent guide; read first when working in this repo
- [notes/.meta.md](notes/.meta.md) - notes-system conventions
- [notes/features/scheduled-tasks.md](notes/features/scheduled-tasks.md) - full scheduled-task reference
- [notes/style/commit_style.md](notes/style/commit_style.md) - commit message conventions
- [notes/to-do.md](notes/to-do.md) - open work items
