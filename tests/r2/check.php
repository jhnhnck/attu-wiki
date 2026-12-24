<?php
// SPDX-License-Identifier: MIT

use MediaWiki\FileRepo\File\File;
use MediaWiki\FileRepo\File\UnregisteredLocalFile;
use MediaWiki\MediaWikiServices;
use MediaWiki\Title\Title;

if (!defined('MEDIAWIKI')) {
    exit(1);
}

$repo = MediaWikiServices::getInstance()->getRepoGroup()->getLocalRepo();
$backend = $repo->getBackend();
$dev = getenv('BUILD_TYPE') === 'dev';
$source = $repo->getZonePath('public') . '/7/70/Example.png';
$expectedThumb = $dev ? '/images/r2-thumb' : 'https://images.example.org/thumb';
if ($repo->getZoneUrl('public') !== 'https://images.example.org' || $repo->getZoneUrl('thumb') !== $expectedThumb) {
    throw new RuntimeException('Unexpected URLs');
}
if ($dev && $GLOBALS['wgEnableUploads']) {
    throw new RuntimeException('Uploads enabled in dev');
}
if ($backend->getFileStat(['src' => $source])['size'] < 1 ||
    !getimagesize($backend->getLocalReference(['src' => $source])->getPath())) {
    throw new RuntimeException('Original not readable');
}
$file = UnregisteredLocalFile::newFromTitle(Title::makeTitle(NS_FILE, 'Example.png'), $repo);
$thumb = $file->transform(['width' => 100], File::RENDER_NOW);
if (!$thumb || $thumb->isError()) {
    throw new RuntimeException('Thumbnail generation failed');
}
echo $thumb->getUrl(), "\nmedia check passed\n";
