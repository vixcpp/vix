#!/usr/bin/env python3
"""Exercise release payload identity checks without a production signing key."""

from __future__ import annotations

import io
import json
from pathlib import Path
import re
import sys
import tarfile
import tempfile
import tomllib
import zipfile


def fixture(path: Path, host: str, source: str, cli: str, canonical: bool) -> None:
    prefix = 'https://github.com/vixcpp/vix/releases/latest/download/'
    suffix = '' if canonical else '-complete'
    files = {
        'share/vix/release-build-info.toml': (
            f'source_sha = "{source}"\nroot = "{source}"\ncli = "{cli}"\n'
            f'host = "{host}"\ncli_version = "3.0.0"\nsdk = "3.0.0"\n').encode(),
        'share/vix/distribution/source.toml': (
            f'manifest = "{prefix}release-manifest{suffix}.toml"\n'
            f'signature = "{prefix}release-signature{suffix}.toml"\n').encode(),
    }
    if path.suffix == '.zip':
        with zipfile.ZipFile(path, 'w') as output:
            for name, content in files.items():
                output.writestr(name, content)
    else:
        with tarfile.open(path, 'w:gz') as output:
            for name, content in files.items():
                entry = tarfile.TarInfo(name)
                entry.size = len(content)
                output.addfile(entry, io.BytesIO(content))


def main() -> None:
    root = Path(sys.argv[1]).resolve()
    version = (root / 'VERSION').read_text(encoding='ascii').strip()
    assert re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version), 'release version is absent or invalid'
    with (root / 'modules/cli/vix.toml').open('rb') as stream:
        cli_manifest = tomllib.load(stream)
    versions = [header['values']['VIX_CLI_VERSION']
                for target in cli_manifest['targets']
                for header in target.get('configured-headers', [])
                if 'VIX_CLI_VERSION' in header.get('values', {})]
    assert versions == [version], 'native CLI source version differs from the release authority'
    notes = root / '.github/release-notes' / f'v{version}.md'
    assert notes.is_file(), f'release notes are absent: {notes}'
    publication = (root / 'scripts/publish_complete_release.sh').read_text()
    assert 'git show "$VIX_SOURCE_SHA:VERSION"' in publication, (
        'release publication must verify the exact candidate version authority')
    assert '_VIX_VERSION_FALLBACK' not in publication, (
        'release publication must not depend on an internal CMake description')
    assert publication.count('".github/release-notes/$VIX_RELEASE_TAG.md"') == 2, (
        'release publication must preflight and publish the versioned notes')
    sys.path.insert(0, str(root / 'scripts'))
    from verify_release_payloads import verify

    source, cli = 'a' * 40, 'b' * 40
    definitions = json.loads((root / 'cmake/ReleaseHosts.json').read_text())
    with tempfile.TemporaryDirectory(prefix='vix-release-payload-') as temporary:
        candidates = Path(temporary) / 'candidates'
        candidates.mkdir()
        for host in definitions['hosts']:
            directory = candidates / host['host']
            directory.mkdir()
            name = f"vix-{host['host']}-3.0.0-distribution-{source[:12]}.{host['archive']}"
            fixture(directory / name, host['host'], source, cli, True)
            (directory / 'candidate.json').write_text(json.dumps({'file': name}))
        verify(root / 'cmake/ReleaseHosts.json', candidates, source, cli, '3.0.0', 'vixcpp/vix')
        windows = next(host for host in definitions['hosts'] if host['archive'] == 'zip')
        archive = next((candidates / windows['host']).glob('*.zip'))
        fixture(archive, windows['host'], source, cli, False)
        try:
            verify(root / 'cmake/ReleaseHosts.json', candidates, source, cli, '3.0.0', 'vixcpp/vix')
        except ValueError as error:
            assert 'not canonical' in str(error)
        else:
            raise AssertionError('noncanonical embedded release source was accepted')
        fixture(archive, windows['host'], source, 'c' * 40, True)
        try:
            verify(root / 'cmake/ReleaseHosts.json', candidates, source, cli, '3.0.0', 'vixcpp/vix')
        except ValueError as error:
            assert 'identity differs' in str(error)
        else:
            raise AssertionError('wrong pinned CLI revision was accepted')


if __name__ == '__main__':
    main()
