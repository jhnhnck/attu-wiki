# link shortener

flat TOML maps exact paths to redirect destinations:

```toml
link = "example.org"
```

`GET /link` and `HEAD /link` return 302 with `Location: https://example.org`. absolute HTTP(S) destinations retain their scheme. other paths and methods return 404; API documentation routes are disabled. incoming query parameters are not forwarded.

the mapping loads at startup from `links.toml` next to `main.py`, or the absolute path in `ATTU_LINKS_CONFIG`. restart the app after editing it. eight supplied destinations are seeded; four truncated destinations still need their full URLs.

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
