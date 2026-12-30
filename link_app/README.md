# link shortener

flat TOML maps exact paths to redirect destinations:

```toml
link = "example.org"
```

`GET /link` and `HEAD /link` return 302 with `Location: https://example.org`. absolute HTTP(S) destinations retain their scheme. other paths and methods return 404; API documentation routes are disabled. incoming query parameters are not forwarded.

the mapping loads at startup from `links.toml` next to `main.py`, or the absolute path in `ATTU_LINKS_CONFIG`. local source builds mount the mapping and need a restart after changes. Standalone registry deployments bake it into the image and need a new release. all 12 supplied destinations are seeded.

## configuration rules

slugs are case-sensitive, nonempty single path segments. whitespace, controls, `/`, `\`, `?`, `#`, `%`, and the dot segments `.` and `..` are rejected. destinations must be nonempty HTTP(S) URLs with a valid hostname and optional port, or bare hostnames with optional paths, ports, queries, and fragments. credentials, protocol-relative URLs, backslashes, whitespace, and control characters are rejected. targets are validated without DNS lookup or an outbound request.

missing or unreadable files, invalid TOML, tables, non-string values, and invalid mappings stop startup with a config error. an empty mapping is allowed and returns 404 for every request. destination errors identify the slug without echoing the destination value.

lookup uses the decoded request path: `/%6cink` resolves like `/link`. raw HTTP checks through Caddy confirm encoded extra slashes and dot-segment paths return 404. clients can normalize dot segments before sending a request, so this is not a guarantee of raw-byte URL matching. target query strings and fragments are preserved; incoming query parameters are ignored.

## local run

from the repository root:

```sh
uv run --package attu-links uvicorn main:create_app --factory --app-dir link_app --host 127.0.0.1 --port 8000
```

## development container

```sh
docker compose -f docker-compose.dev.yml up -d --build --no-deps link_app
```

the container runs as an unprivileged user and mounts `links.toml` read-only. the health check expects 404 from `HEAD /`, so it needs no public health endpoint or configured slug. the app has no wiki, database, Redis, scheduler, or credential dependency.

| environment | host listener | container listener |
|---|---|---|
| development | `127.0.1.5:8081` | `8000` |
| production | `127.0.1.4:8080` | `8000` |

## host Caddy spec

the host routing spec is [Caddyfile.host](Caddyfile.host), matching `/srv/services/caddy/Caddyfile.d/links.attuproject-org.caddyfile`. it preserves both `links.attuproject.org` and `attu.link`. the main host Caddyfile glob-imports that directory; shared snippets are in `_snippets.caddyfile`. the existing live route already has the required upstream and error-page imports, so it does not need replacement when deploying the app.

preserve the TLS/security snippets, JSON access logging, and the `upstream-unavailable`/`error-pages` imports inside the proxy block. configured links pass through as 302 redirects with their Location headers. on an app 404, the existing handler fetches `/404` from the branded error-page service at `127.0.0.4:8080`, forwarding the status as `X-Code` and the original URI as `X-Original-URI`. browser requests accepting HTML receive the branded page with HTTP 404; HEAD returns the same status without a body. unsupported request methods also remain 404. the error-page service selects its response format using the request's Accept header.

the branded page requires the error-page service to be available; the app's direct loopback response stays plain `not found`. do not apply the older plain-proxy spec that removed these imports. no extra public port or wiki Caddy change is needed.

## operator startup and verification

these commands are operator steps; repository implementation does not deploy the app or reload Caddy. run them after the desired commit is present in the production checkout and the host Caddy spec is installed. an old YOURLS container must be stopped/removed before its former `127.0.1.4:8080` listener can be reused; removing the service from Compose alone does not stop it. retain the existing database volume and backups.

from `/srv/services/attu-wiki-prod`:

```sh
docker compose -f docker-compose.prod.yml up -d --build --no-deps --wait --wait-timeout 60 link_app
docker compose -f docker-compose.prod.yml ps link_app
curl --head --max-time 5 http://127.0.1.4:8080/guide
curl --head --max-time 5 http://127.0.1.4:8080/not-a-configured-link
```

expect a healthy container, 302 with `Location: https://attuproject.org/wiki/Attu_Project:Guide` for `/guide`, and 404 without Location for the unknown path. `HEAD /` also returns 404 by design. the production migration override inherits this service unchanged; it must not restore YOURLS or change the shortener port.

from `/srv/services/caddy`, validate the complete host configuration before reloading:

```sh
docker compose -f docker-compose.yml exec caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
docker compose -f docker-compose.yml exec caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
curl --head --max-time 10 https://links.attuproject.org/guide
curl --head --max-time 10 https://links.attuproject.org/not-a-configured-link
```

the public checks must retain the same 302 Location and 404 results. use `curl --header 'Accept: text/html' https://links.attuproject.org/not-a-configured-link` to inspect the branded HTML, and check `attu.link` as well. if the host files were already correct, no Caddy reload is needed. TLS is terminated by host Caddy; the app serves HTTP only. local tests with fixture certificates do not establish the deployed certificate, DNS/tunnel route, or public endpoint state.

## config updates and recovery

For local source deployments, edit `link_app/links.toml` and restart only this service to load the new mapping:

```sh
docker compose -f docker-compose.prod.yml restart link_app
docker compose -f docker-compose.prod.yml logs --tail 50 link_app
```

if startup validation fails, fix the mapping or restore its previous known-good contents, then restart `link_app`. if the image fails, restore a known-good shortener revision/image or stop `link_app` while repairing it. do not re-enable YOURLS. the main wiki services and stored database data do not need to change.

## checks

```sh
uv run --package attu-links python -m unittest discover -s link_app/tests -v
```

the suite uses temporary config files and loopback servers. proxy tests require a host `caddy` executable and skip when it is unavailable. no running wiki stack is needed.
