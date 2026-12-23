FROM dunglas/frankenphp:1-php8.4 AS php-base

ENV TZ='America/New_York' \
    LANG='en_US.UTF-8'

WORKDIR $APP_HOME/logs
# ^ no reason for this other than to make the directory

ARG MEDIAWIKI_VERSION='1.46.2'
ARG MEDIAWIKI_BRANCH='REL1_46'
ARG MW_CODESNIFFER_VERSION=51.0.2
# BUILD_TYPE triples as: "dev" (local/bind-mounted extensions, see below),
# or the artifact channel to fetch for anything else ("stable"/"latest") -
# no separate channel knob, one field decides both.
ARG BUILD_TYPE=stable
ARG ATTU_ARTIFACT_BASE_URL=https://packages.xffxe4.lol

# stray executables
# required by EasyTimeline extension
COPY ./files/ploticus /usr/bin/ploticus

# container packages
RUN --mount=type=cache,sharing=locked,target=/var/lib/apt \
    --mount=type=cache,sharing=locked,target=/var/cache/apt \
    set -eu; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
        locales \
        git \
        python3-minimal \
        sudo \
        zsh; \
    localedef -i en_US -c -f UTF-8 -A /usr/share/locale/locale.alias en_US.UTF-8;

SHELL [ "/usr/bin/zsh", "-euc" ]

# dev container extras
RUN --mount=type=cache,sharing=locked,target=/var/lib/apt \
    --mount=type=cache,sharing=locked,target=/var/cache/apt \
    if [ "${BUILD_TYPE:-}" = "dev" ]; then \
        apt-get update; \
        apt-get install -y --no-install-recommends \
            iproute2 \
            neovim; \
    fi;

# configure users
ENV APP_HOME='/app' \
    USER_HOME='/doom' \
    XDG_CONFIG_HOME=$APP_HOME/.config \
    XDG_DATA_HOME=$APP_HOME/.local/share

RUN set -eu; \
    usermod \
        --home $APP_HOME \
        --shell /usr/bin/zsh \
        www-data; \
    useradd \
        --home-dir $USER_HOME \
        --create-home \
        --uid 1000 \
        --shell /usr/bin/zsh \
        --groups adm,sudo,www-data \
        doom; \
    sed -i '/%sudo/d' /etc/sudoers; \
    printf '%s\n' \
        "%sudo ALL=(ALL) NOPASSWD: ALL" \
        | tee -a /etc/sudoers.d/doom-group; \
    printf '%s\n' \
        "export LANG=${LANG}" \
        'export TERM=xterm-256color' \
        "export PS1='%F{#c2c2bf}%n@%m%f %F{#fd971f}%B%~%b%f %F{#c2c2bf}%B❯%b%f '" \
        'bindkey "^[[1;5C" forward-word' \
        'bindkey "^[[1;5D" backward-word' \
        'autoload -U compinit && compinit' \
        | tee -a /root/.zshrc $APP_HOME/.zshrc $USER_HOME/.zshrc; \
    chown -Rc www-data:www-data $APP_HOME; \
    chown -Rc doom:doom $USER_HOME; \
    chmod -Rc +220 $APP_HOME $USER_HOME;

# mediawiki apt dependencies
RUN --mount=type=cache,sharing=locked,target=/var/lib/apt \
    --mount=type=cache,sharing=locked,target=/var/cache/apt \
    apt-get update; \
    apt-get install -y --no-install-recommends \
        librsvg2-bin \
        libvips-tools \
        minisign \
        zstd;

# Python packages
# for SyntaxHighlight code highlighting
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
RUN --mount=type=cache,target=/root/.cache/uv \
    uv venv /opt/pygments; \
    VIRTUAL_ENV=/opt/pygments uv pip install Pygments;

ENV PATH="/opt/pygments/bin:$PATH"

# PHP extensions
COPY --from=mlocati/php-extension-installer /usr/bin/install-php-extensions /usr/local/bin/
RUN --mount=type=cache,sharing=locked,target=/var/lib/apt \
    --mount=type=cache,sharing=locked,target=/var/cache/apt \
    install-php-extensions \
        @composer \
        apcu \
        calendar \
        exif \
        intl \
        luasandbox \
        mysqli \
        pcntl \
        redis \
        sockets \
        wikidiff2 \
        zip;

# php-fpm configuration tweaks
RUN set -eu; \
    printf '%s\n' \
        'error_reporting = E_ALL' \
        'log_errors = On' \
        | tee -a /usr/local/etc/php/conf.d/zz-mediawiki.ini; \
    \
    if [ "${BUILD_TYPE:-}" != "dev" ]; then \
        printf '%s\n' \
            'display_errors = On' \
            | tee -a /usr/local/etc/php/conf.d/zz-mediawiki.ini; \
    fi;

USER www-data
WORKDIR $APP_HOME/mediawiki

# Code patches (as needed)
COPY --chown=www-data:www-data ./patches $APP_HOME/patches

# MediaWiki core and "included" extensions
RUN set -eu; \
    git clone --no-recurse-submodules --depth=1 --branch "$MEDIAWIKI_VERSION" https://gerrit.wikimedia.org/r/mediawiki/core.git .; \
    git submodule update --init --recursive -- \
        skins/ \
        extensions/CategoryTree \
        extensions/Cite \
        extensions/CodeEditor \
        extensions/ConfirmEdit \
        extensions/Echo \
        extensions/InputBox \
        extensions/Linter \
        extensions/Math \
        extensions/PageImages \
        extensions/ParserFunctions \
        extensions/Scribunto \
        extensions/SyntaxHighlight_GeSHi \
        extensions/TemplateData \
        extensions/TemplateStyles \
        extensions/TextExtracts \
        extensions/TitleBlacklist \
        extensions/VisualEditor \
        extensions/WikiEditor; \
    git apply $APP_HOME/patches/listfiles-pagination-form.patch; \
    git apply $APP_HOME/patches/listfiles-pagination-order.patch; \
    git apply $APP_HOME/patches/mediawiki-composer-security.patch; \
    composer config --unset audit.block-insecure; \
    composer require --no-update --dev "mediawiki/mediawiki-codesniffer:$MW_CODESNIFFER_VERSION"; \
    printf 'MediaWiki %s\n' "$(git rev-parse HEAD)" > $APP_HOME/source-revisions.txt; \
    git submodule status --recursive >> $APP_HOME/source-revisions.txt; \
    sha256sum $APP_HOME/patches/*.patch >> $APP_HOME/source-revisions.txt; \
    mkdir ./trash; \
    if [ "${BUILD_TYPE:-}" != "dev" ]; then \
        composer update --no-dev; \
        rm -r ./.git; \
    else \
        composer update; \
        rm -rf ./.git/objects ./.git/modules; \
    fi; \
    composer check-platform-reqs; \
    composer audit --no-dev; \
    sha256sum composer.lock >> $APP_HOME/source-revisions.txt;

# --- skins ---
WORKDIR $APP_HOME/mediawiki/skins

RUN set -eu; \
    git clone --depth=1 https://github.com/StarCitizenTools/mediawiki-skins-Citizen.git Citizen; \
    printf 'Citizen %s\n' "$(git -C Citizen rev-parse HEAD)" >> $APP_HOME/source-revisions.txt; \
    git -C Citizen apply $APP_HOME/patches/citizen-viewport.patch;

# --- extensions ---
WORKDIR $APP_HOME/mediawiki/extensions

COPY --chown=www-data:www-data ./config/keys/attu-artifacts.pub $APP_HOME/config/keys/attu-artifacts.pub

# https://www.mediawiki.org/wiki/Extension:TemplateStyles
RUN set -eu; \
    cd TemplateStyles; \
    composer config --unset audit.block-insecure; \
    composer require --no-update --dev "mediawiki/mediawiki-codesniffer:$MW_CODESNIFFER_VERSION"; \
    composer update --no-dev; \
    composer check-platform-reqs --no-dev; \
    composer audit --no-dev; \
    sha256sum composer.lock >> $APP_HOME/source-revisions.txt;

# https://www.mediawiki.org/wiki/Extension:Drafts
# https://www.mediawiki.org/wiki/Extension:CreatePageUw
# https://www.mediawiki.org/wiki/Extension:EasyTimeline
# https://www.mediawiki.org/wiki/Extension:OpenGraphMeta
# https://www.mediawiki.org/wiki/Extension:ShortDescription
# https://www.mediawiki.org/wiki/Extension:StopForumSpam
# https://www.mediawiki.org/wiki/Extension:TemplateStylesExtender
# https://www.mediawiki.org/wiki/Extension:Thumbro
RUN set -eu; \
    git clone --depth=1 --branch "$MEDIAWIKI_BRANCH" https://github.com/wikimedia/mediawiki-extensions-Drafts.git Drafts; \
    \
    git clone --depth=1 --branch "$MEDIAWIKI_BRANCH" https://gerrit.wikimedia.org/r/mediawiki/extensions/CreatePageUw CreatePageUw; \
    \
    git clone --depth=1 --branch "$MEDIAWIKI_BRANCH" https://gerrit.wikimedia.org/r/mediawiki/extensions/timeline.git EasyTimeline; \
    \
    git clone --depth=1 --branch "$MEDIAWIKI_BRANCH" https://gerrit.wikimedia.org/r/mediawiki/extensions/OpenGraphMeta OpenGraphMeta; \
    \
    git clone --depth=1 https://github.com/StarCitizenTools/mediawiki-extensions-ShortDescription.git ShortDescription; \
    \
    git clone --depth=1 --branch "$MEDIAWIKI_BRANCH" https://gerrit.wikimedia.org/r/mediawiki/extensions/StopForumSpam StopForumSpam; \
    \
    git clone --depth=1 https://github.com/octfx/mediawiki-extensions-TemplateStylesExtender TemplateStylesExtender; \
    \
    git clone --depth=1 https://github.com/StarCitizenTools/mediawiki-extensions-Thumbro.git Thumbro; \
    git -C Drafts apply $APP_HOME/patches/drafts-edit-filter.patch; \
    for extension in Drafts CreatePageUw EasyTimeline OpenGraphMeta StopForumSpam ShortDescription TemplateStylesExtender Thumbro; do \
        printf '%s %s\n' "$extension" "$(git -C "$extension" rev-parse HEAD)" >> $APP_HOME/source-revisions.txt; \
    done;

# https://github.com/jhnhnck/mediawiki-extensions-Discord
# always fetched, minisign-verified, and extracted from the signed artifact
# server - no local/bind-mounted delivery path, dev included. channel is
# "latest" for BUILD_TYPE=dev, "stable" otherwise - BUILD_TYPE itself keeps
# its other meaning elsewhere in this file (dev tooling, composer --no-dev,
# display_errors, Caddyfile.trees), this is just how it maps to a channel
# for NovaDiscord specifically.
RUN set -eu; \
    if [ "${BUILD_TYPE:-}" = "dev" ]; then channel=latest; else channel="${BUILD_TYPE:-stable}"; fi; \
    curl -fsSL -o /tmp/NovaDiscord.tar.zst "$ATTU_ARTIFACT_BASE_URL/NovaDiscord/NovaDiscord-${channel}.tar.zst"; \
    curl -fsSL -o /tmp/NovaDiscord.tar.zst.minisig "$ATTU_ARTIFACT_BASE_URL/NovaDiscord/NovaDiscord-${channel}.tar.zst.minisig"; \
    minisign -V -p $APP_HOME/config/keys/attu-artifacts.pub -m /tmp/NovaDiscord.tar.zst; \
    printf 'NovaDiscord channel %s\n' "$channel" >> $APP_HOME/source-revisions.txt; \
    sha256sum /tmp/NovaDiscord.tar.zst >> $APP_HOME/source-revisions.txt; \
    mkdir -p NovaDiscord; \
    tar --extract --zstd --file /tmp/NovaDiscord.tar.zst --directory NovaDiscord --strip-components=1; \
    rm -f /tmp/NovaDiscord.tar.zst /tmp/NovaDiscord.tar.zst.minisig;

# AttuEditor disabled until its build output is ready
# RUN set -eu; \
#     if [ "${BUILD_TYPE:-}" = "dev" ]; then channel=latest; else channel="${BUILD_TYPE:-stable}"; fi; \
#     curl -fsSL -o /tmp/AttuEditor.tar.zst "$ATTU_ARTIFACT_BASE_URL/AttuEditor/AttuEditor-${channel}.tar.zst"; \
#     curl -fsSL -o /tmp/AttuEditor.tar.zst.minisig "$ATTU_ARTIFACT_BASE_URL/AttuEditor/AttuEditor-${channel}.tar.zst.minisig"; \
#     minisign -V -p $APP_HOME/config/keys/attu-artifacts.pub -m /tmp/AttuEditor.tar.zst; \
#     mkdir -p AttuEditor; \
#     tar --extract --zstd --file /tmp/AttuEditor.tar.zst --directory AttuEditor --strip-components=1; \
#     rm -f /tmp/AttuEditor.tar.zst /tmp/AttuEditor.tar.zst.minisig;

# mediawiki assets and config
COPY --chown=www-data:www-data ./files/assets/ $APP_HOME/mediawiki/resources/assets
COPY --chown=www-data:www-data ./config/LocalSettings.php $APP_HOME/mediawiki/LocalSettings.php

# Dotfiles (mostly search engine stuff)
COPY --chown=www-data:www-data ./files/dotfiles/ $APP_HOME/mediawiki
COPY --chown=www-data:www-data ./config/robots.txt $APP_HOME/mediawiki

# Main image
FROM php-base AS mediawiki

USER root
WORKDIR $APP_HOME/mediawiki

# add and validate caddy config
COPY ./config/Caddyfile /etc/frankenphp/Caddyfile
COPY ./config/Caddyfile.trees /tmp/Caddyfile.trees
RUN if [ "${BUILD_TYPE:-}" = "dev" ]; then \
        cp /tmp/Caddyfile.trees /etc/frankenphp/Caddyfile.trees; \
    fi; \
    rm -f /tmp/Caddyfile.trees; \
    frankenphp validate --config /etc/frankenphp/Caddyfile; \
    ln -svf $APP_HOME/mediawiki/sitemap/sitemap-attuproject.org-NS_0-0.xml $APP_HOME/mediawiki/sitemap.xml;

# supercronic builder
FROM golang:latest AS gobuilder
RUN go install github.com/aptible/supercronic@latest

# Scheduler
FROM php-base AS scheduler

USER doom
WORKDIR $USER_HOME

ENV XDG_CONFIG_HOME=$USER_HOME/.config \
    XDG_DATA_HOME=$USER_HOME/.local/share

RUN --mount=type=cache,sharing=locked,target=/var/lib/apt \
    --mount=type=cache,sharing=locked,target=/var/cache/apt \
    sudo apt-get update; \
    sudo apt-get install -y --no-install-recommends \
        bzip2 \
        jq \
        mariadb-client; \
    sudo curl -sSL -o /usr/local/bin/discord.sh https://github.com/fieu/discord.sh/releases/download/v2.0.1/discord.sh; \
    echo '01619fc6b89dd88fef7386d14f3b1db9aaaf9b5a8501d263f24228924fe0d528  /usr/local/bin/discord.sh' | sha256sum -c; \
    sudo chmod a+x /usr/local/bin/discord.sh; \
    sudo curl -sSL -o /usr/local/bin/acme.sh https://raw.githubusercontent.com/acmesh-official/acme.sh/3.1.3/acme.sh; \
    echo '66171c3113f2e36569572edb1656962d63c72862a57e03cbd2a066adaad5e588  /usr/local/bin/acme.sh' | sha256sum -c; \
    sudo chmod a+x /usr/local/bin/acme.sh; \
    sudo mkdir -p /usr/local/bin/dnsapi; \
    sudo curl -sSL -o /usr/local/bin/dnsapi/dns_cf.sh https://raw.githubusercontent.com/acmesh-official/acme.sh/3.1.3/dnsapi/dns_cf.sh; \
    echo '9628ee8238cb3f9cfa1b1a985c0e9593436a3e4f8a9d65a6f775b981be9e76c8  /usr/local/bin/dnsapi/dns_cf.sh' | sha256sum -c;

COPY --from=gobuilder /go/bin/supercronic /usr/bin/supercronic
COPY --chown=doom:doom ./pyproject.toml ./uv.lock $USER_HOME/
COPY --chown=doom:doom ./link_app/pyproject.toml $USER_HOME/link_app/pyproject.toml
COPY --chown=doom:doom --chmod=770 ./scripts $USER_HOME/
COPY --chown=doom:doom ./config/wiki.crontab $USER_HOME/wiki.crontab
COPY --chown=doom:doom ./wiki $USER_HOME/wiki
RUN find $USER_HOME/wiki -type f | sort | xargs sha256sum \
    > $USER_HOME/wiki/.checksums

RUN --mount=type=cache,uid=1000,gid=1000,target=$USER_HOME/.cache/uv \
    uv sync --no-dev --frozen;

ENV PATH="$USER_HOME/.venv/bin:$PATH"

# cp /etc/zshrc $APP_HOME/.zshrc;
CMD zsh ./entry.zsh "task:${RUNNER_TYPE}"
