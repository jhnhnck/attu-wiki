# SPDX-License-Identifier: MIT
"""link_app | configured short link redirects."""

import os
import tomllib
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException

DEFAULT_CONFIG = Path(__file__).with_name('links.toml')


def create_app() -> FastAPI:
    """Load the mapping once before accepting requests."""
    config_path = Path(os.environ.get('ATTU_LINKS_CONFIG', str(DEFAULT_CONFIG)))
    with config_path.open('rb') as f:
        links = tomllib.load(f)

    destinations: dict[str, str] = {}
    for slug, destination in links.items():
        if not isinstance(destination, str) or not destination:
            raise ValueError(f'invalid destination for {slug!r}: expected a nonempty string')
        destinations[slug] = destination if '://' in destination else f'https://{destination}'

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
