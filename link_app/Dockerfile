# SPDX-License-Identifier: MIT
FROM ghcr.io/astral-sh/uv:python3.13-trixie-slim

ENV TZ=America/New_York \
    PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    ATTU_LINKS_CONFIG=/app/link_app/links.toml

RUN useradd --create-home --uid 1000 links
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY link_app/pyproject.toml ./link_app/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package attu-links

COPY --chmod=644 link_app/main.py link_app/links.toml ./link_app/
COPY LICENSE.md ./LICENSE.md
USER links

EXPOSE 8000
CMD ["uvicorn", "main:create_app", "--factory", "--app-dir", "link_app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
