#!/usr/bin/env python3
"""Inventory an assembled complete distribution after archive creation."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile
import zipfile


def archive_members(path: Path) -> dict[str, bytes]:
    names: dict[str, bytes] = {}
    if path.name.endswith(".tar.gz"):
        with tarfile.open(path, "r:gz") as archive:
            for member in archive:
                name = member.name.removeprefix("./")
                if member.isfile():
                    if name in names:
                        raise ValueError(f"duplicate archive path: {name}")
                    source = archive.extractfile(member)
                    if source is None:
                        raise ValueError(f"archive file cannot be read: {name}")
                    if name.startswith(("share/vix/", "lib/cmake/Vix/", "target-sdks/")) and \
                            (name.endswith(".toml") or name.endswith(".json") or name.endswith(".cmake")):
                        names[name] = source.read()
                    else:
                        names[name] = b""
    elif path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            for member in archive.infolist():
                if member.is_dir():
                    continue
                name = member.filename.removeprefix("./")
                if name in names:
                    raise ValueError(f"duplicate archive path: {name}")
                if name.startswith(("share/vix/", "lib/cmake/Vix/", "target-sdks/")) and \
                        (name.endswith(".toml") or name.endswith(".json") or name.endswith(".cmake")):
                    names[name] = archive.read(member)
                else:
                    names[name] = b""
    else:
        raise ValueError("unsupported host archive format")
    return names


def field(data: bytes, name: str) -> str:
    """Read one required scalar from our own generated metadata files."""
    text = data.decode("utf-8").replace("\r\n", "\n")
    matches = re.findall(r'^' + re.escape(name) + r' = (?:"([^"\n]*)"|([0-9]+))$', text, re.M)
    if len(matches) != 1:
        raise ValueError(f"metadata field is missing or duplicated: {name}")
    return matches[0][0] or matches[0][1]


def inventory(archive: Path, host: str, version: str, source_sha: str,
              executable: str, targets: list[str]) -> dict:
    members = archive_members(archive)
    required = [f"bin/{executable}", "share/vix/native-sdk-usage.json",
                "share/vix/release-build-info.toml", "lib/cmake/Vix/VixConfig.cmake",
                "lib/cmake/Vix/VixConfigVersion.cmake"]
    for target in targets:
        required += [f"target-sdks/{target}/share/vix/target-sdk.toml",
                     f"target-sdks/{target}/lib/cmake/Vix/VixConfig.cmake"]
    missing = set(required) - members.keys()
    if missing:
        raise ValueError(f"complete distribution is missing: {sorted(missing)}")
    build = members["share/vix/release-build-info.toml"]
    if (field(build, "source_sha") != source_sha or field(build, "root") != source_sha or
            field(build, "host") != host or field(build, "cli_version") != version or
            field(build, "sdk") != version):
        raise ValueError("embedded release build identity differs")
    native = json.loads(members["share/vix/native-sdk-usage.json"])
    if native.get("distribution") != source_sha:
        raise ValueError("native SDK source revision differs")
    version_config = members["lib/cmake/Vix/VixConfigVersion.cmake"].decode().replace("\r\n", "\n")
    if not re.search(r'^set\(PACKAGE_VERSION "' + re.escape(version) + r'"\)$',
                     version_config, re.M):
        raise ValueError("native SDK package version differs")
    for target in targets:
        metadata = members[f"target-sdks/{target}/share/vix/target-sdk.toml"]
        if field(metadata, "format") != "1" or field(metadata, "target") != target or field(metadata, "version") != version:
            raise ValueError(f"bundled target SDK identity differs: {target}")
    hash_value = hashlib.sha256()
    with archive.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            hash_value.update(chunk)
    return {"format": 1, "host": host, "version": version, "source_sha": source_sha,
            "target_sdks": targets, "file": archive.name,
            "size": archive.stat().st_size, "sha256": hash_value.hexdigest()}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--definitions", type=Path, required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    definition = json.loads(args.definitions.read_text())
    host = next((item for item in definition["hosts"] if item["host"] == args.host), None)
    if host is None:
        raise ValueError("host is not defined for this release")
    result = inventory(args.archive, args.host, args.version, args.source_sha,
                       host["executable"], definition["target_sdks"])
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
