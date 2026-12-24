<?php
// SPDX-License-Identifier: MIT

use MediaWiki\MediaWikiServices;
use Shellbox\Command\BoxedCommand;
use Wikimedia\FileBackend\FSFileBackend;

if (!defined('MEDIAWIKI')) {
    exit;
}

// only local-thumb has a writable filesystem mapping
final class AttuDevMediaBackend extends FSFileBackend {
    private function originals(): AmazonS3FileBackend {
        return MediaWikiServices::getInstance()->getFileBackendGroup()->get('AmazonS3');
    }

    private function originalPath(string $path): ?string {
        [$backend, $container, $key] = self::splitStoragePath($path);
        if ($backend !== $this->getName() || $container !== 'local-public') {
            return null;
        }
        return 'mwstore://AmazonS3/local-public/' . $key;
    }

    protected function doGetFileStat(array $params) {
        $source = $this->originalPath($params['src']);
        if ($source === null) {
            return parent::doGetFileStat($params);
        }
        $params['src'] = $source;
        return $this->originals()->getFileStat($params);
    }

    protected function doGetLocalReferenceMulti(array $params) {
        return $this->doGetLocalCopyMulti($params);
    }

    protected function doGetLocalCopyMulti(array $params) {
        $files = [];
        foreach ($params['srcs'] as $index => $path) {
            $source = $this->originalPath($path);
            if ($source !== null) {
                $files[$path] = $this->originals()->getLocalCopy(['src' => $source]);
                unset($params['srcs'][$index]);
            }
        }
        return $files + parent::doGetLocalCopyMulti($params);
    }

    public function addShellboxInputFile(BoxedCommand $command, string $boxedName, array $params) {
        $source = $this->originalPath($params['src']);
        if ($source === null) {
            return parent::addShellboxInputFile($command, $boxedName, $params);
        }
        $params['src'] = $source;
        return $this->originals()->addShellboxInputFile($command, $boxedName, $params);
    }
}
