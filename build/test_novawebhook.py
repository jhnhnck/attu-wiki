# SPDX-License-Identifier: MIT
"""test_novawebhook | exercise package discovery and signed installation offline."""

import hashlib
import io
import json
import tarfile
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import novawebhook as nova

VERSION = '4.0.0'


class PackageTests(unittest.TestCase):
    def test_discovery(self) -> None:
        entries = [dict(name='novawebhook', version=v) for v in ('4.0.9', '4.0.10', '4.1.0', '4.0.11-rc1', 'snapshot-1-g123')]
        with patch.object(nova, 'fetch', return_value=json.dumps(entries).encode()):
            self.assertEqual(nova.latest(), '4.0.10')

    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def package(self, *, filename: str = 'NovaWebhook/extension.json') -> None:
        key = self.directory / 'key.pub'
        secret = self.directory / 'secret'
        nova.run('minisign', '-G', '-W', '-p', key, '-s', secret)
        self.enterContext(patch.object(nova, 'KEY', key))
        raw = self.directory / 'runtime.tar'
        manifest = dict(name='NovaWebhook', version=VERSION, requires={'MediaWiki': '>= 1.46.0'})
        with tarfile.open(raw, 'w') as stream:
            for name, content in [(filename, manifest), ('NovaWebhook/composer.json', {'require': {'php': '>=8.3.0'}})]:
                member = tarfile.TarInfo(name)
                data = json.dumps(content).encode()
                member.size = len(data)
                stream.addfile(member, io.BytesIO(data))
        archive = self.directory / nova.ARCHIVE
        nova.run('zstd', '-q', raw, '-o', archive)
        metadata = dict(
            contract_version=1,
            extension='NovaWebhook',
            extension_version=VERSION,
            package_name='novawebhook',
            package_version=VERSION,
            kind='release',
            source=dict(repository=nova.REPOSITORY, commit='a' * 40, ref='v4.0.0'),
            requirements=dict(mediawiki='>= 1.46.0', php='>=8.3.0'),
            archive=dict(file=nova.ARCHIVE, root='NovaWebhook/', sha256=hashlib.sha256(archive.read_bytes()).hexdigest()),
            pipeline=dict(id=1, url='https://example.org/pipelines/1'),
        )
        package = self.directory / 'package.json'
        package.write_text(json.dumps(metadata))
        for path in (package, archive):
            nova.run('minisign', '-S', '-s', secret, '-m', path)
        self.enterContext(patch.object(nova, 'fetch', side_effect=lambda url: (self.directory / url.split('/')[-1]).read_bytes()))

    def test_signed_install(self) -> None:
        self.package()
        pin = nova.verify(VERSION, '1.46.2', '8.4.0')
        output = self.directory / 'installed'
        nova.verify(VERSION, '1.46.2', '8.4.0', locked=pin, output=output)
        self.assertTrue((output / 'extensions/NovaWebhook/extension.json').exists())
        with self.assertRaisesRegex(ValueError, 'differs from lock'):
            nova.verify(VERSION, '1.46.2', '8.4.0', locked=pin | {'commit': 'b' * 40})
        with self.assertRaisesRegex(ValueError, 'does not satisfy'):
            nova.verify(VERSION, '1.44.0', '8.4.0')

    def test_lock_and_failed_refresh(self) -> None:
        self.package()
        lock = self.directory / 'lock.json'
        with patch.object(nova, 'LOCK', lock), patch('sys.argv', ['novawebhook', 'lock', '--version', VERSION]):
            nova.main()
            original = lock.read_bytes()
            self.assertEqual(json.loads(original)['version'], VERSION)
            (self.directory / 'package.json.minisig').unlink()
            with self.assertRaises(FileNotFoundError):
                nova.main()
            self.assertEqual(lock.read_bytes(), original)

    def test_tampering(self) -> None:
        self.package()
        for filename in (nova.ARCHIVE, 'package.json'):
            path = self.directory / filename
            original = path.read_bytes()
            path.write_bytes(original + b'!')
            with self.assertRaises(nova.subprocess.CalledProcessError):
                nova.verify(VERSION, '1.46.2', '8.4.0')
            path.write_bytes(original)

    def test_traversal(self) -> None:
        self.package(filename='NovaWebhook/../extension.json')
        with self.assertRaisesRegex(ValueError, 'Unsafe archive path'):
            nova.verify(VERSION, '1.46.2', '8.4.0')


if __name__ == '__main__':
    unittest.main()
