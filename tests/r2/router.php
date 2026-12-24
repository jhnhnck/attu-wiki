<?php
// SPDX-License-Identifier: MIT

if (PHP_SAPI !== 'cli-server') {
    exit(1);
}
$method = $_SERVER['REQUEST_METHOD'];
$key = rawurldecode(substr(parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH), strlen('/fixture/')));
error_log("$method $key");
$file = '/tmp/mock/' . rawurlencode($key);
if ($key === '') {
    header('Content-Type: application/xml');
    echo '<ListBucketResult><IsTruncated>false</IsTruncated>';
    foreach (glob('/tmp/mock/*') as $path) {
        $name = htmlspecialchars(rawurldecode(basename($path)));
        echo '<Contents><Key>' . $name . '</Key><Size>' . filesize($path) .
            '</Size><ETag>"' . md5_file($path) . '"</ETag></Contents>';
    }
    echo '</ListBucketResult>';
    exit;
}
if ($method === 'PUT') {
    if (isset($_SERVER['HTTP_X_AMZ_ACL'])) {
        http_response_code(400);
        exit;
    }
    if (is_file($file) && isset($_SERVER['HTTP_IF_NONE_MATCH'])) {
        http_response_code(412);
        exit;
    }
    file_put_contents($file, file_get_contents('php://input'));
    header('ETag: "' . md5_file($file) . '"');
    exit;
}
if (!is_file($file)) {
    http_response_code(404);
    exit;
}
header('Content-Type: image/png');
header('Content-Length: ' . filesize($file));
header('ETag: "' . md5_file($file) . '"');
header('Last-Modified: Wed, 23 Dec 2026 12:00:00 GMT');
readfile($file);
