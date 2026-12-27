<?php
// SPDX-License-Identifier: MIT

use Aws\S3\S3Client;
use GuzzleHttp\Psr7\MimeType;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
require __DIR__ . '/mediawiki/vendor/autoload.php';

function mediaKeys(S3Client $client, string $bucket): Generator {
    foreach ($client->getPaginator('ListObjectsV2', ['Bucket' => $bucket]) as $page) {
        foreach ($page['Contents'] ?? [] as $object) {
            $key = $object['Key'];
            if (str_ends_with($key, '/') || basename($key) === '.htsecure') {
                continue;
            }
            if (array_intersect(['', '.', '..'], explode('/', $key)) || str_contains($key, '\\')) {
                throw new RuntimeException('Invalid bucket path');
            }
            yield $key => $object;
        }
    }
}

function localFiles(string $root): Generator {
    $images = "$root/images";
    $iterator = new RecursiveDirectoryIterator($images, FilesystemIterator::SKIP_DOTS);
    foreach (new RecursiveIteratorIterator($iterator) as $file) {
        $key = substr($file->getPathname(), strlen($images) + 1);
        if ($file->isLink() || !$file->isFile()) {
            throw new RuntimeException("Unexpected file type: $key");
        }
        if (preg_match('~(^|/)\.|^(temp|lockdir|r2-thumb|folk-vending-cucumber)/~', $key)
            || preg_match('~^upload/[0-9]+\.png\z~', $key)
            || in_array($key, ['README', 'load_modules.sha256'], true) || basename($key) === 'index.html') {
            continue;
        }
        if (!preg_match('~^(?:[a-f0-9]/[a-f0-9]{2}/|(?:thumb|archive|deleted|transcoded)/|timeline/[a-z0-9]{31}\.(?:png|svg|map)\z)~', $key)) {
            throw new RuntimeException("Review unrecognized image path before migration: $key");
        }
        yield $key => $file->getPathname();
    }
    foreach (['attu-olive.svg', 'attu-wordmark.svg', 'favicon.ico'] as $asset) {
        yield "assets/$asset" => "$root/resources/assets/$asset";
    }
}

function migrate(S3Client $client, string $bucket, string $action): void {
    $existing = iterator_to_array(mediaKeys($client, $bucket));
    $count = $missing = $bytes = 0;
    foreach (localFiles(__DIR__ . '/mediawiki') as $key => $file) {
        if (!is_readable($file)) {
            throw new RuntimeException("Unreadable: $key");
        }
        ++$count;
        $bytes += filesize($file);
        $request = ['Bucket' => $bucket, 'Key' => $key];
        if (!isset($existing[$key])) {
            ++$missing;
            if ($action !== 'migrate') {
                continue;
            }
            $client->putObject($request + [
                'IfNoneMatch' => '*',
                'SourceFile' => $file,
                'ContentType' => MimeType::fromFilename($key) ?? 'application/octet-stream',
                'Metadata' => ['sha1base36' => Wikimedia\base_convert(sha1_file($file), 16, 36, 31, true, 'auto')],
            ]);
        }
        unset($existing[$key]);
        $remote = $client->getObject($request + ['@http' => ['stream' => true]]);
        $hash = hash_init('sha256');
        hash_update_stream($hash, $remote['Body']->detach());
        if (hash_final($hash) !== hash_file('sha256', $file)) {
            throw new RuntimeException("Content conflict: $key");
        }
    }
    printf("%s: %d files, %d bytes, %d %s, %d extra objects\n",
        $action, $count, $bytes, $missing, $action === 'migrate' ? 'uploaded' : 'missing', count($existing));
    if ($existing || ($action === 'verify' && $missing)) {
        throw new RuntimeException('Inventory mismatch. No objects were deleted.');
    }
}

function backup(S3Client $client, string $bucket, string $destination): void {
    if (!mkdir($destination, 0700)) {
        throw new RuntimeException('Backup needs a new destination');
    }
    $count = 0;
    foreach (mediaKeys($client, $bucket) as $key => $object) {
        if (preg_match('~^(thumb|temp)/~', $key)) {
            continue;
        }
        $path = "$destination/$key";
        if (!is_dir(dirname($path)) && !mkdir(dirname($path), 0700, true)) {
            throw new RuntimeException("Cannot create directory for $key");
        }
        $client->getObject([
            'Bucket' => $bucket, 'Key' => $key,
            'IfMatch' => $object['ETag'], 'SaveAs' => $path,
        ]);
        if (!is_file($path) || filesize($path) !== (int)$object['Size']) {
            throw new RuntimeException("Incomplete backup: $key");
        }
        ++$count;
    }
    if (!$count) {
        throw new RuntimeException('Refusing empty R2 backup');
    }
    echo "Downloaded $count objects\n";
}

try {
    $action = $argv[1] ?? 'plan';
    if (!in_array($action, ['plan', 'migrate', 'verify', 'backup'], true)) {
        throw new RuntimeException('Expected plan, migrate, verify or backup');
    }
    if ($action === 'migrate' && (getenv('BUILD_TYPE') === 'dev' || getenv('ATTU_R2_ENABLED') === '1')) {
        throw new RuntimeException('Migration requires the production source before cutover');
    }
    foreach (['ENDPOINT', 'BUCKET', 'REGION', 'ACCESS_KEY_ID', 'SECRET_ACCESS_KEY'] as $field) {
        if (!getenv("ATTU_R2_$field")) {
            throw new RuntimeException("Missing ATTU_R2_$field");
        }
    }
    $client = new S3Client([
        'version' => '2006-03-01',
        'endpoint' => getenv('ATTU_R2_ENDPOINT'),
        'region' => getenv('ATTU_R2_REGION'),
        'use_path_style_endpoint' => true,
        'credentials' => ['key' => getenv('ATTU_R2_ACCESS_KEY_ID'), 'secret' => getenv('ATTU_R2_SECRET_ACCESS_KEY')],
    ]);
    if ($action === 'backup') {
        backup($client, getenv('ATTU_R2_BUCKET'), $argv[2] ?? throw new RuntimeException('Missing backup destination'));
    } else {
        migrate($client, getenv('ATTU_R2_BUCKET'), $action);
    }
} catch (Aws\Exception\AwsException $e) {
    fprintf(STDERR, "R2 %s failed: %s (HTTP %s)\n", $e->getCommand()->getName(), $e->getAwsErrorCode(), $e->getStatusCode());
    exit(1);
} catch (Throwable $e) {
    fwrite(STDERR, $e->getMessage() . "\n");
    exit(1);
}
