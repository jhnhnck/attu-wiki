<?php
// SPDX-License-Identifier: MIT

if (!defined('MEDIAWIKI')) {
    exit;
}

require __DIR__ . '/LocalSettings.php';

$wgServer = getenv('ATTU_REHEARSAL_SERVER') ?: 'https://dev.attuproject.org';
$wgInternalServer = getenv('ATTU_REHEARSAL_INTERNAL_SERVER') ?: 'http://mediawiki:8080';
$wgForceHTTPS = str_starts_with($wgServer, 'https://');
$wgEnableEmail = false;
$wgEnableUserEmail = false;
$wgSMTP = false;
$wgEnotifUserTalk = false;
$wgEnotifWatchlist = false;
$wgNovaWebhookEndpoints = [];
$wgNovaWebhookPrivateExceptionAlerts = false;
$wgDiscordWebhooks = [];
$wgDiscordPrivateExceptionAlerts = false;
$wgPingback = false;
$wgUseInstantCommons = false;
$wgDebugLogFile = false;
$wgDebugLogGroups['exception'] = 'php://stderr';
