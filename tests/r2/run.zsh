#!/usr/bin/env zsh
# SPDX-License-Identifier: MIT
set -eu
set -o pipefail

# run only inside an isolated, disposable scheduler image
cd /app/mediawiki
[[ -f /fixture/router.php && ! -e /tmp/mock && -f /app/r2-media.php ]]
mkdir /tmp/mock /tmp/fixture
chown www-data /tmp/fixture
mv LocalSettings.php /tmp/original.php
run_maintenance() {
    sudo --preserve-env -u www-data -- php maintenance/run.php "$@"
}
run_maintenance install --dbtype sqlite --dbpath /tmp/fixture --dbname fixture \
    --server http://localhost --scriptpath '' --pass "$(php -r 'echo bin2hex(random_bytes(16));')" TestWiki WikiAdmin
cat >> LocalSettings.php <<'PHP'
$attuDevMode = getenv('BUILD_TYPE') === 'dev';
require __DIR__ . '/R2.php';
PHP
export ATTU_R2_ENDPOINT=http://127.0.0.1:8787 ATTU_R2_BUCKET=fixture \
    ATTU_R2_ACCESS_KEY_ID=fixture ATTU_R2_SECRET_ACCESS_KEY=fixture \
    ATTU_R2_REGION=auto ATTU_R2_PUBLIC_DOMAIN=images.example.org
convert -size 800x600 xc:olive png:/tmp/mock/7%2F70%2FExample.png
php -S 127.0.0.1:8787 /fixture/router.php >/tmp/requests 2>&1 &
trap 'cat /tmp/requests' EXIT

export BUILD_TYPE=dev
run_maintenance eval <<< 'require "/fixture/check.php";' > /tmp/result
cat /tmp/result
grep -q 'media check passed' /tmp/result
identify images/r2-thumb/7/70/Example.png/*.png
if grep -E ' (PUT|POST|DELETE) ' /tmp/requests; then exit 1; fi
if php /app/r2-media.php migrate; then exit 1; fi

export BUILD_TYPE=prod
run_maintenance eval <<< 'require "/fixture/check.php";' > /tmp/result
cat /tmp/result
grep -q 'media check passed' /tmp/result
identify /tmp/mock/thumb%2F7%2F70%2FExample.png%2F*.png
mkdir -p images/{7/70,archive/7/70,deleted/a/b/c,temp,timeline,upload,thumb/7/70/Example.png}
cp /tmp/mock/7%2F70%2FExample.png images/7/70/Example.png
print -rn old >images/archive/7/70/Old.png
print -rn deleted >images/deleted/a/b/c/File
print -rn private >images/temp/Stash
print -rn checksums >images/load_modules.sha256
print -rn staging >images/upload/24.png
for suffix in png svg map; do
    print -rn "$suffix" >"images/timeline/028ft0nxhvbka0pc7od61lfmoqbemy2.$suffix"
done
thumbnail=(/tmp/mock/thumb%2F7%2F70%2FExample.png%2F*.png)
cp "$thumbnail[1]" "images/thumb/7/70/Example.png/${thumbnail[1]##*%2F}"
php /app/r2-media.php plan
[[ ! -e /tmp/mock/archive%2F7%2F70%2FOld.png ]]
php /app/r2-media.php migrate
php /app/r2-media.php verify
php /app/r2-media.php migrate | grep '0 uploaded'
cp images/7/70/Example.png /tmp/original.png
print -rn conflict >images/7/70/Example.png
if php /app/r2-media.php migrate; then exit 1; fi
cmp /tmp/mock/7%2F70%2FExample.png /tmp/original.png
[[ ! -e /tmp/mock/temp%2FStash ]]
[[ ! -e /tmp/mock/load_modules.sha256 ]]
[[ ! -e /tmp/mock/upload%2F24.png ]]

export ATTU_R2_ENABLED=1
sudo --preserve-env -u doom -- zsh /doom/backups/wiki_images_backup.zsh
mkdir /tmp/restored
tar -xjf /app/backups/attu-images-backup_*.tar.bz2 -C /tmp/restored
diff -r images/timeline /tmp/restored/images/timeline
diff -r images/archive /tmp/restored/images/archive
diff -r images/deleted /tmp/restored/images/deleted
[[ ! -e /tmp/restored/images/thumb && ! -e /tmp/restored/images/temp ]]
trap - EXIT
print 'R2 integration checks passed'
