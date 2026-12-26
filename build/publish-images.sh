#!/bin/sh
# SPDX-License-Identifier: MIT
set -eu

build_images() {
    docker buildx bake -f docker-bake.hcl --load
}

if ! { test "${CI_COMMIT_REF_PROTECTED:-}" = true &&
    { test "${CI_PIPELINE_SOURCE:-}" = push || test "${CI_PIPELINE_SOURCE:-}" = web; } &&
    printf '%s\n' "${CI_COMMIT_TAG:-}" | grep -Eq '^(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*)){2}-(dev|prod)$'; }; then
    build_images
    exec sh build/check-images.sh
fi

export WIKI_VERSION=${CI_COMMIT_TAG%-*}
channel=${CI_COMMIT_TAG##*-}
images="web scheduler links"
repository=${CI_REGISTRY_IMAGE:?}
revision=${CI_COMMIT_SHA:?}
printf '%s' "${CI_REGISTRY_PASSWORD:?}" | docker login --username "${CI_REGISTRY_USER:?}" --password-stdin "${CI_REGISTRY:?}"

pull_existing() {
    if output=$(docker pull "$1" 2>&1); then return 0; fi
    case "$output" in
        *"manifest unknown"*|*"manifest for "*" not found"*|*": not found") return 1 ;;
        *) echo "$output" >&2; exit 1 ;;
    esac
}

version() {
    docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.version"}}' "$1"
}

check_release() {
    test "$(version "$1")" = "$WIKI_VERSION" &&
        test "$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$1")" = "$revision" ||
        { echo "conflicting release image $1" >&2; exit 1; }
}

# Reuse published candidates on retries. Production always uses the rehearsed build.
missing=''
for name in $images; do
    candidate="$repository/$name:$WIKI_VERSION-dev"
    if pull_existing "$candidate"; then
        check_release "$candidate"
    else
        test "$channel" = dev || { echo "missing $candidate" >&2; exit 1; }
        missing="$missing $name"
    fi
done
if test -n "$missing"; then build_images; fi
for name in $images; do
    case " $missing " in
        *" $name "*) ;;
        *) docker tag "$repository/$name:$WIKI_VERSION-dev" "attu-ci-$name:$revision" ;;
    esac
    check_release "attu-ci-$name:$revision"
done
sh build/check-images.sh

publish_set() {
    tag=$1
    pending=''
    for name in $images; do
        target="$repository/$name:$tag"
        if pull_existing "$target"; then
            current=$(version "$target")
            printf '%s\n' "$current" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$'
            if test "$current" = "$WIKI_VERSION"; then
                check_release "$target"
                test "$(docker image inspect --format '{{.Id}}' "$target")" = "$(docker image inspect --format '{{.Id}}' "attu-ci-$name:$revision")"
                continue
            fi
            test "$tag" != "$CI_COMMIT_TAG" || exit 1
            if test "$(printf '%s\n' "$current" "$WIKI_VERSION" | sort -V | tail -1)" = "$current"; then
                echo "keeping $tag at newer release $current"
                return
            fi
        fi
        pending="$pending $name"
    done
    for name in $pending; do
        target="$repository/$name:$tag"
        source="attu-ci-$name:$revision"
        docker tag "$source" "$target"
        docker push "$target"
        docker pull "$target"
        test "$(docker image inspect --format '{{.Id}}' "$target")" = "$(docker image inspect --format '{{.Id}}' "$source")"
    done
}

publish_set "$CI_COMMIT_TAG"
publish_set "${WIKI_VERSION%.*}-$channel"
publish_set "${WIKI_VERSION%%.*}-$channel"
