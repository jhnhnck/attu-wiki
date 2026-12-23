# SPDX-License-Identifier: MIT
"""novawebhook | resolve and install signed NovaWebhook 4.x releases."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

PROJECT = 'https://gitlab.auroch-vector.ts.net/api/v4/projects/17/packages'
REPOSITORY = 'https://gitlab.xffxe4.lol/jhn/mediawiki-nova-webook'
ROOT = 'NovaWebhook'
ARCHIVE = f'{ROOT}.tar.zst'
MAJOR = 4
RELEASE = re.compile(rf'{MAJOR}\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)')
KEY = Path('config/keys/attu-artifacts.pub')


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def run(*args: str | Path) -> bytes:
    return subprocess.check_output(args)  # noqa: S603 - fixed tools invoked without a shell


def fetch(url: str) -> bytes:
    return run('curl', '-q', '-fsS', '--max-redirs', '0', '-L', '--proto', '=https', '--max-time', '120', url)


def latest() -> str:
    versions = set()
    page = 1
    while True:
        entries = json.loads(fetch(f'{PROJECT}?package_type=generic&package_name=novawebhook&per_page=100&page={page}'))
        for entry in entries:
            version = entry['version']
            if entry['name'] == 'novawebhook' and entry['package_type'] == 'generic' and entry['status'] == 'default' and RELEASE.fullmatch(version or ''):
                versions.add(version)
        if len(entries) < 100:
            break
        page += 1
    require(bool(versions), f'No stable NovaWebhook {MAJOR}.x release found')
    return max(versions, key=lambda version: tuple(map(int, version.split('.'))))


def signed(directory: Path, version: str, name: str) -> Path:
    base = f'{PROJECT}/generic/novawebhook/{version}'
    path = directory / name
    path.write_bytes(fetch(f'{base}/{name}'))
    (directory / f'{name}.minisig').write_bytes(fetch(f'{base}/{name}.minisig'))
    run('minisign', '-V', '-H', '-p', KEY, '-m', path)
    return path


def compatible(target: str, requirement: str) -> None:
    match = re.fullmatch(r'>=\s*([0-9]+\.[0-9]+\.[0-9]+)', requirement)
    require(match is not None and tuple(map(int, target.split('.'))) >= tuple(map(int, match[1].split('.'))), f'{target} does not satisfy {requirement}')


def reference(metadata: dict, version: str, mediawiki: str, php: str) -> dict:
    source = metadata['source']
    archive = metadata['archive']
    pipeline = metadata['pipeline']
    require(type(metadata['contract_version']) is int and metadata['contract_version'] == 1, 'Unsupported contract')
    require(metadata['extension'] == ROOT and metadata['package_name'] == 'novawebhook', 'Wrong package')
    require(metadata['kind'] == 'release' and metadata['extension_version'] == metadata['package_version'] == version, 'Wrong release')
    require(source['repository'] == REPOSITORY and source['ref'] == f'v{version}', 'Wrong source')
    require(bool(re.fullmatch('[0-9a-f]{40}', source['commit'])), 'Invalid commit')
    require(archive['file'] == ARCHIVE and archive['root'] == f'{ROOT}/', 'Wrong archive')
    require(bool(re.fullmatch('[0-9a-f]{64}', archive['sha256'])), 'Invalid digest')
    require(type(pipeline['id']) is int and pipeline['id'] > 0 and bool(re.fullmatch(r'https://\S+', pipeline['url'])), 'Invalid pipeline')
    compatible(mediawiki, metadata['requirements']['mediawiki'])
    compatible(php, metadata['requirements']['php'])
    return dict(version=version, commit=source['commit'], sha256=archive['sha256'], pipeline=pipeline['url'], requirements=metadata['requirements'])


def unpack(archive: Path, pin: dict) -> Path:
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == pin['sha256'], 'Archive digest mismatch')
    tree = archive.parent / 'tree'
    raw = archive.parent / 'runtime.tar'
    run('zstd', '-qd', archive, '-o', raw)
    with tarfile.open(raw, 'r:') as stream:
        seen = set()
        for member in stream.getmembers():
            parts = member.name.split('/')
            require(parts[0] == ROOT and not {'', '.', '..'}.intersection(parts) and member.name not in seen, 'Unsafe archive path')
            require(member.isdir() or member.isfile(), 'Unsupported archive member')
            seen.add(member.name)
        stream.extractall(tree, filter='data')
    extension = tree / ROOT
    manifest = json.loads((extension / 'extension.json').read_bytes())
    composer = json.loads((extension / 'composer.json').read_bytes())
    require(manifest['name'] == ROOT and manifest['version'] == pin['version'], 'Wrong extension manifest')
    require(manifest['requires']['MediaWiki'] == pin['requirements']['mediawiki'], 'MediaWiki requirement mismatch')
    require(composer['require']['php'] == pin['requirements']['php'], 'PHP requirement mismatch')
    return extension


def verify(version: str, mediawiki: str, php: str, *, rollback: dict | None = None, output: Path | None = None) -> dict:
    require(bool(RELEASE.fullmatch(version)), f'Expected a {MAJOR}.x release')
    with TemporaryDirectory() as temporary:
        directory = Path(temporary)
        metadata = json.loads(signed(directory, version, 'package.json').read_bytes())
        pin = reference(metadata, version, mediawiki, php)
        if rollback is not None:
            require(all(pin[field] == rollback[field] for field in ('version', 'commit', 'sha256')), 'Signed metadata differs from rollback reference')
        extension = unpack(signed(directory, version, ARCHIVE), pin)
        if output is not None:
            shutil.copytree(extension, output / 'extensions' / ROOT)
            (output / 'NovaWebhook.pin.json').write_text(json.dumps(pin, indent=2) + '\n')
            (output / 'revision').write_text(f'NovaWebhook {version} {pin["commit"]} {pin["sha256"]} {pin["pipeline"]}\n')
        return pin


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rollback', help='previously verified NovaWebhook.pin.json contents')
    parser.add_argument('--mediawiki', required=True)
    parser.add_argument('--php', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    rollback = json.loads(args.rollback) if args.rollback else None
    version = rollback['version'] if args.rollback else latest()
    verify(version, args.mediawiki, args.php, rollback=rollback, output=args.output)


if __name__ == '__main__':
    main()
