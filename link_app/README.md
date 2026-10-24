# link shortener

flat TOML maps exact paths to redirect destinations:

```toml
link = "example.org"
```

`GET /link` and `HEAD /link` return 302 with `Location: https://example.org`. absolute HTTP(S) destinations retain their scheme. other paths and methods return 404; API documentation routes are disabled. incoming query parameters are not forwarded.

the mapping loads at startup from `links.toml` next to `main.py`, or the absolute path in `ATTU_LINKS_CONFIG`. restart the app after editing it. eight supplied destinations are seeded; four truncated destinations still need their full URLs.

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

the container runs as an unprivileged user and mounts `links.toml` read-only. it publishes HTTP on `127.0.1.5:8081` for a host Caddy upstream. the health check expects 404 from `HEAD /`, so it needs no public health endpoint or configured slug. production Compose wiring is pending.

## checks

```sh
uv run --package attu-links python -m unittest discover -s link_app/tests -v
```

the suite uses temporary config files and loopback servers. proxy tests require a host `caddy` executable and skip when it is unavailable. no running wiki stack is needed.
