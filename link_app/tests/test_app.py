# SPDX-License-Identifier: MIT
"""test_app | redirect and startup configuration contracts."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from link_app.main import create_app

SEED_CONFIG = Path(__file__).resolve().parents[1] / 'links.toml'


class LinkAppTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix='attu-links-test-')
        self.addCleanup(temporary.cleanup)
        self.config = Path(temporary.name) / 'links.toml'
        environment = patch.dict(os.environ, {'ATTU_LINKS_CONFIG': str(self.config)})
        environment.start()
        self.addCleanup(environment.stop)

    def write_config(self, mapping: dict[str, object]) -> None:
        self.config.write_text('\n'.join(f'{json.dumps(key)} = {json.dumps(value)}' for key, value in mapping.items()))

    def test_redirect_destinations(self) -> None:
        cases = {
            'example.org': 'https://example.org',
            'example.org:8443/path?value=1#part': 'https://example.org:8443/path?value=1#part',
            'example.org/path?next=https://other.org/': 'https://example.org/path?next=https://other.org/',
            'http://example.org/path?q=1#part': 'http://example.org/path?q=1#part',
            'https://example.org/path?q=1#part': 'https://example.org/path?q=1#part',
            'https://[::1]:8443/path': 'https://[::1]:8443/path',
            'https://example.org./path': 'https://example.org./path',
        }
        for target, expected in cases.items():
            with self.subTest(target=target):
                self.write_config({'link': target})
                with TestClient(create_app()) as client:
                    for method in ('GET', 'HEAD'):
                        response = client.request(method, '/link?ignored=yes', follow_redirects=False)
                        self.assertEqual(response.status_code, 302)
                        self.assertEqual(response.headers['location'], expected)
                        self.assertEqual(response.content, b'')

    def test_unmatched_paths(self) -> None:
        self.write_config({'link': 'example.org', 'Link': 'other.org'})
        with TestClient(create_app()) as client:
            for path in ('/', '/missing', '/LINK', '/link/', '/link/nested', '/docs', '/redoc', '/openapi.json', '/favicon.ico'):
                for method in ('GET', 'HEAD'):
                    with self.subTest(path=path, method=method):
                        response = client.request(method, path, follow_redirects=False)
                        self.assertEqual(response.status_code, 404)
                        self.assertNotIn('location', response.headers)
            self.assertEqual(client.get('/Link', follow_redirects=False).headers['location'], 'https://other.org')

    def test_other_methods_are_not_found(self) -> None:
        self.write_config({'link': 'example.org'})
        with TestClient(create_app()) as client:
            for method in ('POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'TRACE', 'CONNECT', 'CUSTOM'):
                with self.subTest(method=method):
                    response = client.request(method, '/link', follow_redirects=False)
                    self.assertEqual(response.status_code, 404)
                    self.assertNotIn('location', response.headers)

    def test_config_is_loaded_once(self) -> None:
        self.write_config({'link': 'first.org'})
        with TestClient(create_app()) as client:
            self.write_config({'link': 'second.org'})
            self.assertEqual(client.get('/link', follow_redirects=False).headers['location'], 'https://first.org')
        with TestClient(create_app()) as client:
            self.assertEqual(client.get('/link', follow_redirects=False).headers['location'], 'https://second.org')

    def test_empty_mapping(self) -> None:
        self.write_config({})
        with TestClient(create_app()) as client:
            self.assertEqual(client.get('/').status_code, 404)
            self.assertEqual(client.get('/link').status_code, 404)

    def test_invalid_slugs(self) -> None:
        for slug in ('', '.', '..', 'two/segments', 'back\\slash', 'has space', 'line\nbreak', 'a?b', 'a#b', 'percent%2F', 'null\x00', 'delete\x7f'):
            with self.subTest(slug=slug):
                self.write_config({slug: 'example.org'})
                with self.assertRaisesRegex(ValueError, 'invalid slug'):
                    create_app()

    def test_invalid_destinations(self) -> None:
        cases = (
            '',
            True,
            123,
            ['example.org'],
            '//example.org',
            '/relative',
            'ftp://example.org',
            'javascript:alert(1)',
            'file:/etc/passwd',
            'https:///missing-host',
            'https://example.org:',
            'https://example.org:nope',
            'https://example.org:65536',
            'https://example.org:0',
            'https://user:secret@example.org',
            'https://@example.org',
            'https://bad%host.org',
            'https://bad|host.org',
            'https://-bad.org',
            'https://bad..org',
            'https://example.org/' + '\u0080',
            ' https://example.org',
            'https://example.org/space here',
            'https://example.org/\r\nheader',
            'https://example.org/\x00',
            'https://example.org/\x7f',
            'https://example.org\\other',
        )
        for target in cases:
            with self.subTest(target=target):
                self.write_config({'link': target})
                with self.assertRaisesRegex(ValueError, 'invalid destination') as caught:
                    create_app()
                self.assertNotIn('secret', str(caught.exception))

    def test_missing_or_directory_config(self) -> None:
        with self.assertRaisesRegex(ValueError, 'cannot read link config'):
            create_app()
        self.config.mkdir()
        with self.assertRaisesRegex(ValueError, 'cannot read link config'):
            create_app()

    def test_unreadable_config(self) -> None:
        if os.geteuid() == 0:
            self.skipTest('root bypasses file readability permissions')
        self.write_config({'link': 'example.org'})
        self.config.chmod(0)
        self.addCleanup(self.config.chmod, 0o600)
        with self.assertRaisesRegex(ValueError, 'cannot read link config'):
            create_app()

    def test_invalid_toml(self) -> None:
        for content in (b'not valid toml', b'link = "one.org"\nlink = "two.org"', b'\xff'):
            with self.subTest(content=content):
                self.config.write_bytes(content)
                with self.assertRaisesRegex(ValueError, 'invalid TOML'):
                    create_app()

    def test_relative_config_path_rejected(self) -> None:
        with patch.dict(os.environ, {'ATTU_LINKS_CONFIG': 'links.toml'}), self.assertRaisesRegex(ValueError, 'must be an absolute path'):
            create_app()

    def test_table_values_rejected(self) -> None:
        self.config.write_text('[links]\nlink = "example.org"\n')
        with self.assertRaisesRegex(ValueError, 'invalid destination'):
            create_app()

    def test_supplied_seeds_are_valid(self) -> None:
        with patch.dict(os.environ, {'ATTU_LINKS_CONFIG': str(SEED_CONFIG)}), TestClient(create_app()) as client:
            self.assertEqual(client.get('/guide', follow_redirects=False).headers['location'], 'https://attuproject.org/wiki/Attu_Project:Guide')
