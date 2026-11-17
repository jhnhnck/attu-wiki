# SPDX-License-Identifier: MIT
ARG CANDIDATE_IMAGE=attu-mw46-stable-web:1.46.2
FROM ${CANDIDATE_IMAGE}

ARG RUNTIME_USER=root
USER root
COPY ./patches/drafts-edit-filter.patch /app/patches/drafts-edit-filter.patch
RUN git -C /app/mediawiki/extensions/Drafts apply /app/patches/drafts-edit-filter.patch; \
    php -l /app/mediawiki/extensions/Drafts/includes/DraftHooks.php; \
    sha256sum /app/patches/drafts-edit-filter.patch >> /app/source-revisions.txt
USER ${RUNTIME_USER}
