#!/usr/bin/env python3
"""Check embedded source, CLI pin and canonical update URLs before signing."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import tarfile
import zipfile


def required_field(data: bytes, name: str) -> str:
    matches = re.findall(rb'^' + re.escape(name.encode()) + rb' = "([^"]*)"$',
                         data.replace(b'\r\n', b'\n'), re.M)
    if len(matches) != 1:
        raise ValueError(f"missing or duplicated embedded field: {name}")
    return matches[0].decode('utf-8')


def read_member(archive: Path, member: str) -> bytes:
    if archive.name.endswith('.tar.gz'):
        with tarfile.open(archive, 'r:gz') as source:
            extracted = source.extractfile(member)
            if extracted is None:
                raise ValueError(f"missing {member}: {archive.name}")
            return extracted.read()
    with zipfile.ZipFile(archive) as source:
        return source.read(member)


def verify(definitions: Path, candidates: Path, source_sha: str, cli_sha: str,
           version: str, repository: str) -> None:
    hosts = json.loads(definitions.read_text())['hosts']
    expected = {host['host'] for host in hosts}
    actual = {item.name for item in candidates.iterdir() if item.is_dir()}
    if actual != expected:
        raise ValueError('candidate host set is incomplete or contains unexpected hosts')
    for host in hosts:
        identity = host['host']
        metadata = json.loads((candidates / identity / 'candidate.json').read_text())
        archive = candidates / identity / metadata['file']
        build = read_member(archive, 'share/vix/release-build-info.toml')
        source = read_member(archive, 'share/vix/distribution/source.toml')
        if (required_field(build, 'source_sha') != source_sha or
                required_field(build, 'root') != source_sha or
                required_field(build, 'cli') != cli_sha or
                required_field(build, 'host') != identity or
                required_field(build, 'cli_version') != version or
                required_field(build, 'sdk') != version):
            raise ValueError(f"embedded source or SDK identity differs: {identity}")
        release_base = f'https://github.com/{repository}/releases/latest/download/'
        if (required_field(source, 'manifest') != release_base + 'release-manifest.toml' or
                required_field(source, 'signature') != release_base + 'release-signature.toml'):
            raise ValueError(f"embedded release source is not canonical: {identity}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--definitions', type=Path, required=True)
    parser.add_argument('--candidates', type=Path, required=True)
    parser.add_argument('--source-sha', required=True)
    parser.add_argument('--cli-sha', required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--repository', required=True)
    args = parser.parse_args()
    verify(args.definitions, args.candidates, args.source_sha, args.cli_sha,
           args.version, args.repository)


if __name__ == '__main__':
    main()
