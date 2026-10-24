# SPDX-License-Identifier: MIT
"""test_proxy | raw HTTP behavior through an isolated Caddy proxy."""

import http.client
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

CADDY = shutil.which('caddy')


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


def request(port: int, method: str, path: str) -> tuple[int, str | None, bytes]:
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
    try:
        connection.request(method, path)
        response = connection.getresponse()
        return response.status, response.getheader('Location'), response.read()
    finally:
        connection.close()


def stop_process(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


@unittest.skipUnless(CADDY, 'Caddy executable required for isolated proxy tests')
class ProxyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        temporary = tempfile.TemporaryDirectory(prefix='attu-links-proxy-')
        cls.addClassCleanup(temporary.cleanup)
        root = Path(temporary.name)
        config = root / 'links.toml'
        config.write_text('link = "example.org/path?fixed=yes#part"\n')
        cls.app_port = free_port()
        cls.proxy_port = free_port()
        while cls.proxy_port == cls.app_port:
            cls.proxy_port = free_port()
        app_directory = Path(__file__).resolve().parents[1]
        environment = {**os.environ, 'ATTU_LINKS_CONFIG': str(config)}
        commands = [
            [sys.executable, '-m', 'uvicorn', 'main:create_app', '--factory', '--app-dir', str(app_directory), '--host', '127.0.0.1', '--port', str(cls.app_port)],
        ]
        caddyfile = root / 'Caddyfile'
        caddyfile.write_text(f'{{\n admin off\n auto_https off\n}}\nhttp://127.0.0.1:{cls.proxy_port} {{\n reverse_proxy 127.0.0.1:{cls.app_port}\n}}\n')
        if CADDY is None:
            raise RuntimeError('Caddy executable required')
        subprocess.run([CADDY, 'validate', '--config', str(caddyfile), '--adapter', 'caddyfile'], check=True, capture_output=True, text=True)  # noqa: S603 - trusted executable and test-owned config
        commands.append([CADDY, 'run', '--config', str(caddyfile), '--adapter', 'caddyfile'])
        for port, command in zip((cls.app_port, cls.proxy_port), commands, strict=True):
            log_path = root / f'{port}.log'
            output = log_path.open('w')
            cls.addClassCleanup(output.close)
            process = subprocess.Popen(command, cwd=root, env=environment, stdout=output, stderr=output, text=True)  # noqa: S603 - commands use trusted executables and test-owned arguments
            cls.addClassCleanup(stop_process, process)
            for _ in range(100):
                try:
                    if request(port, 'GET', '/missing')[0] == 404:
                        break
                except OSError:
                    pass
                if process.poll() is not None:
                    raise RuntimeError(log_path.read_text())
                time.sleep(0.05)
            else:
                raise RuntimeError(f'server did not become ready: {log_path.read_text()}')

    def test_raw_paths_match_direct_app(self) -> None:
        cases = {
            '/link': 302,
            '/link?ignored=yes': 302,
            '/%6cink': 302,
            '/': 404,
            '/LINK': 404,
            '/link/': 404,
            '/missing': 404,
            '/docs': 404,
            '/redoc': 404,
            '/openapi.json': 404,
            '/favicon.ico': 404,
            '/link%2Fextra': 404,
            '/%2e/link': 404,
            '/missing/../link': 404,
            '/missing%2F..%2Flink': 404,
            '/link%3Fextra': 404,
        }
        for path, expected in cases.items():
            for method in ('GET', 'HEAD'):
                with self.subTest(path=path, method=method):
                    direct = request(self.app_port, method, path)
                    proxied = request(self.proxy_port, method, path)
                    self.assertEqual(direct, proxied)
                    self.assertEqual(proxied[0], expected)
                    self.assertEqual(proxied[1], 'https://example.org/path?fixed=yes#part' if expected == 302 else None)

    def test_unsupported_methods(self) -> None:
        for method in ('POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'TRACE', 'CONNECT', 'CUSTOM'):
            with self.subTest(method=method):
                self.assertEqual(request(self.proxy_port, method, '/link')[0:2], (404, None))
