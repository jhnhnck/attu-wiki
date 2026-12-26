#!/bin/sh
# SPDX-License-Identifier: MIT
set -eu

case "${CI_PIPELINE_SOURCE:-}" in
    push|web) ;;
    *) exit 0 ;;
esac
test "${CI_COMMIT_REF_PROTECTED:-}" = true || exit 0
if test "${CI_COMMIT_BRANCH:-}" = dev; then
    version=dev
elif printf '%s\n' "${CI_COMMIT_TAG:-}" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$'; then
    version=$CI_COMMIT_TAG
else
    exit 0
fi

# unique per job, including retries of partially published builds
tag="$version-${CI_JOB_ID:?}"
printf '%s' "${CI_REGISTRY_PASSWORD:?}" | docker login --username "${CI_REGISTRY_USER:?}" --password-stdin "${CI_REGISTRY:?}"
printf 'RELEASE_TAG=%s\nRELEASE_SHA=%s\n' "$tag" "${CI_COMMIT_SHA:?}" > release.env.tmp
publish() {
    repository="${CI_REGISTRY_IMAGE:?}/$1"
    image="$repository:$tag"
    local_image="attu-ci-$1:$CI_COMMIT_SHA"
    tested=$(docker image inspect --format '{{.Id}}' "$local_image")
    docker tag "$local_image" "$image"
    docker push "$image"
    docker pull "$image"
    test "$(docker image inspect --format '{{.Id}}' "$image")" = "$tested"
    digest=$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$image" |
        awk -F@ -v repo="$repository" '$1 == repo {print $2; exit}')
    printf '%s\n' "$digest" | grep -Eq '^sha256:[a-f0-9]{64}$'
    printf '%s=%s@%s\n' "$2" "$repository" "$digest" >> release.env.tmp
}
publish web WEB_IMAGE
publish scheduler SCHEDULER_IMAGE
publish links LINKS_IMAGE
mv release.env.tmp release.env
