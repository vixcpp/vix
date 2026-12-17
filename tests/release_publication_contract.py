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
    version_source = (root / 'CMakeLists.txt').read_text()
    version_match = re.search(r'^set\(_VIX_VERSION_FALLBACK "([^"]+)"\)',
                              version_source, re.MULTILINE)
    assert version_match is not None, 'release version is absent'
    notes = root / '.github/release-notes' / f'v{version_match.group(1)}.md'
    assert notes.is_file(), f'release notes are absent: {notes}'
    publication = (root / 'scripts/publish_complete_release.sh').read_text()
    assert publication.count('".github/release-notes/$VIX_RELEASE_TAG.md"') == 2, (
        'release publication must preflight and publish the versioned notes')
    assert '--source-repo' not in publication, 'removed GitHub CLI attestation flag returned'
    assert '--signer-repo "$GITHUB_REPOSITORY"' in publication
    assert '--source-ref "refs/tags/$VIX_RELEASE_TAG"' in publication
    assert '--source-digest "$VIX_SOURCE_SHA"' in publication
    assert 'VIX_REPLACE_INITIAL' not in publication
    assert 'VIX_TAGGED_RELEASE_RECOVERY' not in publication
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
