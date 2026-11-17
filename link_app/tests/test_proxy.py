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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

CADDY = shutil.which('caddy')


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


def request(port: int, method: str, path: str) -> tuple[int, str | None, bytes]:
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
    try:
        connection.request(method, path, headers={'Accept': 'text/html'})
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
    branded = False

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
        if cls.branded:
            cls.error_requests: list[tuple[str, str, str | None, str | None]] = []

            class ErrorPages(BaseHTTPRequestHandler):
                def do_GET(self) -> None:
                    cls.error_requests.append((self.command, self.path, self.headers.get('X-Code'), self.headers.get('X-Original-URI')))
                    code = int(self.headers.get('X-Code', '500'))
                    body = f'<html><title>branded {code}</title></html>'.encode()
                    self.send_response(code)
                    self.send_header('Content-Type', 'text/html')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    if self.command != 'HEAD':
                        self.wfile.write(body)

                do_HEAD = do_GET
                do_POST = do_GET
                do_PUT = do_GET
                do_PATCH = do_GET
                do_DELETE = do_GET
                do_OPTIONS = do_GET
                do_TRACE = do_GET
                do_CONNECT = do_GET
                do_CUSTOM = do_GET

                def log_message(self, *_args: object, **_kwargs: object) -> None:
                    pass

            errors = ThreadingHTTPServer(('127.0.0.1', 0), ErrorPages)
            cls.addClassCleanup(errors.server_close)
            cls.addClassCleanup(errors.shutdown)
            thread = Thread(target=errors.serve_forever, daemon=True)
            thread.start()
            site = (app_directory / 'Caddyfile.host').read_text()
            site = site.replace('links.attuproject.org:443, attu.link:443', f'http://127.0.0.1:{cls.proxy_port}')
            site = site.replace('127.0.1.4:8080', f'127.0.0.1:{cls.app_port}')
            site = '\n'.join(line for line in site.splitlines() if not any(line.strip() == f'import {name}' for name in ('mozilla-ssl-modern', 'security-headers', 'tls-attu-project', 'logging')))
            snippets = f"""(upstream-unavailable) {{
}}
(error-pages) {{
    @errors status 4xx 5xx
    handle_response @errors {{
        reverse_proxy 127.0.0.1:{errors.server_port} {{
            header_up Host "{{host}}"
            header_up X-Code "{{http.reverse_proxy.status_code}}"
            header_up X-Original-URI "{{uri}}"
            rewrite "/{{http.reverse_proxy.status_code}}"
        }}
    }}
}}
"""
            caddyfile.write_text('{\n admin off\n auto_https off\n}\n' + snippets + site)
        else:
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
                    self.assertEqual(direct[:2], proxied[:2])
                    if self.branded and expected == 404 and method == 'GET':
                        self.assertIn(b'<title>branded 404</title>', proxied[2])
                    else:
                        self.assertEqual(direct[2], proxied[2])
                    self.assertEqual(proxied[0], expected)
                    self.assertEqual(proxied[1], 'https://example.org/path?fixed=yes#part' if expected == 302 else None)

    def test_unsupported_methods(self) -> None:
        for method in ('POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'TRACE', 'CONNECT', 'CUSTOM'):
            with self.subTest(method=method):
                response = request(self.proxy_port, method, '/link')
                self.assertEqual(response[0:2], (404, None))
                if self.branded:
                    self.assertIn(b'<title>branded 404</title>', response[2])


class BrandedProxyTests(ProxyTests):
    branded = True

    def test_original_uri_and_status_reach_error_page(self) -> None:
        response = request(self.proxy_port, 'POST', '/missing?source=branding')
        self.assertEqual(response[0], 404)
        self.assertEqual(self.error_requests[-1], ('POST', '/404?source=branding', '404', '/missing?source=branding'))

    def test_redirect_does_not_use_error_page(self) -> None:
        previous_count = len(self.error_requests)
        self.assertEqual(request(self.proxy_port, 'GET', '/link')[:2], (302, 'https://example.org/path?fixed=yes#part'))
        self.assertEqual(len(self.error_requests), previous_count)
