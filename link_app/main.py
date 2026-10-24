# SPDX-License-Identifier: MIT
"""link_app | configured short link redirects."""

import os
import re
import tomllib
from ipaddress import IPv6Address
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException

DEFAULT_CONFIG = Path(__file__).with_name('links.toml')


def normalize_destination(slug: str, destination: object) -> str:
    """Validate a target without resolving or contacting it."""
    if not isinstance(destination, str) or not destination:
        raise ValueError(f'invalid destination for {slug!r}: expected a nonempty string')
    if destination.startswith('//') or '\\' in destination or any(character.isspace() or ord(character) < 32 or 127 <= ord(character) <= 159 for character in destination):
        raise ValueError(f'invalid destination for {slug!r}: whitespace, controls, backslashes, or protocol-relative URL')

    target = destination if re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*://', destination) else f'https://{destination}'
    try:
        parsed = urlsplit(target)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or '%' in parsed.hostname or parsed.username is not None or parsed.password is not None or parsed.netloc.endswith(':') or parsed.port == 0:
            raise ValueError('invalid HTTP(S) target')
        if ':' in parsed.hostname:
            IPv6Address(parsed.hostname)
        else:
            hostname = parsed.hostname.removesuffix('.').encode('idna').decode('ascii')
            if len(hostname) > 253 or any(not re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?', label) for label in hostname.split('.')):
                raise ValueError('invalid hostname')
    except ValueError:
        raise ValueError(f'invalid destination for {slug!r}: expected HTTP(S) hostname and optional valid port, without credentials') from None
    return target


def load_links(config_path: Path) -> dict[str, str]:
    """Reject invalid mappings before serving any requests."""
    try:
        with config_path.open('rb') as f:
            links = tomllib.load(f)
    except OSError as e:
        raise ValueError(f'cannot read link config {config_path}: {e.strerror}') from e
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise ValueError(f'invalid TOML in {config_path}: {e}') from e

    destinations: dict[str, str] = {}
    for slug, destination in links.items():
        if not slug or slug in ('.', '..') or any(character.isspace() or character in '/\\?#%' or ord(character) < 32 or 127 <= ord(character) <= 159 for character in slug):
            raise ValueError(f'invalid slug {slug!r}: expected a nonempty path segment without URL delimiters, dot segments, whitespace, or controls')
        destinations[slug] = normalize_destination(slug, destination)
    return destinations


def create_app() -> FastAPI:
    """Load the mapping once before accepting requests."""
    config_path = Path(os.environ.get('ATTU_LINKS_CONFIG', str(DEFAULT_CONFIG)))
    if not config_path.is_absolute():
        raise ValueError('ATTU_LINKS_CONFIG must be an absolute path')
    destinations = load_links(config_path)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)

    @app.exception_handler(HTTPException)
    async def not_found(_request: Request, _error: HTTPException) -> Response:
        return PlainTextResponse('not found', status_code=404)

    @app.api_route('/{slug:path}', methods=['GET', 'HEAD'])
    async def redirect(slug: str) -> Response:
        destination = destinations.get(slug)
        if destination is None:
            return PlainTextResponse('not found', status_code=404)
        return RedirectResponse(destination, status_code=302)

    return app
