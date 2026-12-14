#!/usr/bin/env python3
"""Validate native candidates and prepare one unsigned release signing spec.

Production signing remains in the protected publication environment. This
tool never reads or writes a private key and never publishes assets.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def load_hosts(path: Path) -> dict:
    definition = json.loads(path.read_text())
    if definition.get("format") != 1:
        raise ValueError("unsupported host definition format")
    hosts = definition.get("hosts")
    if not isinstance(hosts, list) or len(hosts) != 5:
        raise ValueError("five native host definitions are required")
    identities = [host["host"] for host in hosts]
    if len(set(identities)) != len(identities):
        raise ValueError("native host identities are duplicated")
    if not isinstance(definition.get("target_sdks"), list) or not definition["target_sdks"]:
        raise ValueError("target SDK definitions are missing")
    return definition


def prepare(definition: dict, candidates: Path, version: str, source: str,
            release_tag: str, repository: str, sequence: int) -> str:
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("invalid stable version")
    if not re.fullmatch(r"[0-9a-f]{40}", source):
        raise ValueError("invalid source revision")
    if release_tag != f"v{version}" or sequence < 0:
        raise ValueError("release identity is inconsistent")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("invalid repository identity")
    expected = {host["host"] for host in definition["hosts"]}
    actual = {path.name for path in candidates.iterdir() if path.is_dir()}
    if actual != expected:
        raise ValueError(f"host candidate set differs: missing={sorted(expected-actual)}, unexpected={sorted(actual-expected)}")
    spec = [f'version = "{version}"', 'channel = "stable"',
            f'sequence = {sequence}', '']
    for host in definition["hosts"]:
        identity = host["host"]
        directory = candidates / identity
        metadata = json.loads((directory / "candidate.json").read_text())
        archive_name = metadata.get("file")
        expected_name = f"vix-{identity}-{version}-distribution-{source[:12]}.{host['archive']}"
        if (metadata.get("format") != 1 or metadata.get("host") != identity or
                metadata.get("version") != version or metadata.get("source_sha") != source or
                archive_name != expected_name or
                metadata.get("target_sdks") != definition["target_sdks"]):
            raise ValueError(f"candidate identity or bundled SDK set differs: {identity}")
        archive = directory / expected_name
        if not archive.is_file() or archive.stat().st_size != metadata.get("size") or \
                digest(archive) != metadata.get("sha256"):
            raise ValueError(f"candidate bytes differ from their inventory: {identity}")
        location = f"https://github.com/{repository}/releases/download/{release_tag}/{expected_name}"
        spec += ["[[artifact]]", f'id = "host-{identity}"',
                 f'host = "{identity}"', f'location = "{location}"',
                 f'archive = "{host["archive"]}"', f'file = "{identity}/{expected_name}"', '']
    return "\n".join(spec)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--definitions", type=Path, required=True)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--release-tag", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--sequence", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = prepare(load_hosts(args.definitions), args.candidates, args.version,
                   args.source_sha, args.release_tag, args.repository, args.sequence)
    args.output.write_text(spec)


if __name__ == "__main__":
    main()
