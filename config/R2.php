<?php
// SPDX-License-Identifier: MIT

if (!defined('MEDIAWIKI')) {
    exit;
}

foreach (['ENDPOINT', 'BUCKET', 'PUBLIC_DOMAIN', 'REGION', 'ACCESS_KEY_ID', 'SECRET_ACCESS_KEY'] as $field) {
    if (empty($_ENV["ATTU_R2_$field"])) {
        throw new RuntimeException("Missing ATTU_R2_$field");
    }
}

wfLoadExtension('AWS');
$wgAWSCredentials = [
    'key' => $_ENV['ATTU_R2_ACCESS_KEY_ID'],
    'secret' => $_ENV['ATTU_R2_SECRET_ACCESS_KEY'],
];
$wgAWSRegion = $_ENV['ATTU_R2_REGION'];
$wgAWSBucketDomain = $_ENV['ATTU_R2_PUBLIC_DOMAIN'];
$wgAWSRepoHashLevels = 2;
$wgAWSRepoDeletedHashLevels = 3;
$wgFileBackends['s3'] = [
    'endpoint' => $_ENV['ATTU_R2_ENDPOINT'],
    'use_path_style_endpoint' => true,
    'useACL' => false,
];

$mediaUrl = "https://$wgAWSBucketDomain";
$wgLogos['1x'] = "$mediaUrl/assets/attu-olive.svg";
$wgLogos['wordmark']['src'] = "$mediaUrl/assets/attu-wordmark.svg";
$wgFavicon = $wgLogos['icon'] = "$mediaUrl/assets/favicon.ico";

if ($attuDevMode) {
    // leave AWSBucketName unset so Extension:AWS preserves the development repo
    $wgEnableUploads = false;
    $wgAutoloadClasses['AttuDevMediaBackend'] = __DIR__ . '/AttuDevMediaBackend.php';
    $wgFileBackends['s3'] += [
        'domainId' => '',
        'containerPaths' => ['local-public' => $_ENV['ATTU_R2_BUCKET']],
        'readOnly' => 'Development uses production originals',
    ];
    $wgFileBackends[] = [
        'name' => 'dev-media',
        'class' => 'AttuDevMediaBackend',
        'lockManager' => 'fsLockManager',
        'containerPaths' => ['local-thumb' => __DIR__ . '/images/r2-thumb'],
    ];
    $wgLocalFileRepo = [
        'class' => 'LocalRepo',
        'name' => 'local',
        'backend' => 'dev-media',
        'url' => $mediaUrl,
        'thumbUrl' => '/images/r2-thumb',
        'hashLevels' => 2,
        'deletedHashLevels' => 3,
    ];
} else {
    $wgAWSBucketName = $_ENV['ATTU_R2_BUCKET'];
}
