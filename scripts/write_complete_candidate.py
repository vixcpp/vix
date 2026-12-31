#!/usr/bin/env python3
"""Inventory an assembled complete distribution after archive creation."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile
import zipfile

from native_sdk_payload import (MAX_METADATA, MAX_PAYLOAD, PROVENANCE,
                                parse_native_sdk_inventory, unique_object)
from prepare_bootstrap_sources import source_path


def archive_members(path: Path, identities: dict | None = None) -> dict[str, bytes]:
    names: dict[str, bytes] = {}
    total = metadata_bytes = path_bytes = 0

    def consume(name, stream):
        nonlocal total, metadata_bytes, path_bytes
        source_path(name)
        path_bytes += len(name.encode("utf-8"))
        if len(name.encode("utf-8")) > 4096 or path_bytes > 16 * 1024 * 1024 or len(names) >= 100000:
            raise ValueError("distribution archive exceeds its entry/path budget")
        if name in names:
            raise ValueError(f"duplicate archive path: {name}")
        retain = name.startswith(("share/vix/", "lib/cmake/Vix/", "target-sdks/")) and \
            name.endswith((".toml", ".json", ".cmake"))
        digest = hashlib.sha256()
        size = 0
        data = bytearray()
        while block := stream.read(65536):
            size += len(block)
            total += len(block)
            if size > 256 * 1024 * 1024 or total > MAX_PAYLOAD:
                raise ValueError("distribution archive exceeds its native reader payload budget")
            digest.update(block)
            if retain:
                metadata_bytes += len(block)
                if size > MAX_METADATA or metadata_bytes > 4 * MAX_METADATA:
                    raise ValueError("distribution archive exceeds its metadata budget")
                data.extend(block)
        names[name] = bytes(data)
        if identities is not None:
            identities[name] = (size, digest.hexdigest())

    if path.name.endswith(".tar.gz"):
        with tarfile.open(path, "r:gz") as archive:
            for member in archive:
                name = member.name.removeprefix("./")
                if member.isfile():
                    source = archive.extractfile(member)
                    if source is None:
                        raise ValueError(f"archive file cannot be read: {name}")
                    with source:
                        consume(name, source)
    elif path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            for member in archive.infolist():
                if member.is_dir():
                    continue
                name = member.filename.removeprefix("./")
                with archive.open(member) as source:
                    consume(name, source)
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
    identities = {}
    members = archive_members(archive, identities)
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
    native = json.loads(members["share/vix/native-sdk-usage.json"], object_pairs_hook=unique_object)
    if not isinstance(native, dict) or type(native.get("format")) is not int or native["format"] not in (2, 3):
        raise ValueError("unsupported native SDK metadata format in distribution")
    if native.get("distribution") != source_sha:
        raise ValueError("native SDK source revision differs")
    if native.get("format") == 3:
        if PROVENANCE not in members:
            raise ValueError("native SDK publication inventory is missing")
        files = parse_native_sdk_inventory(members[PROVENANCE], source_sha, version)
        for name, record in files.items():
            if identities.get(name) != (record["bytes"], record["sha256"]):
                raise ValueError("archived native SDK differs from its publication inventory: " + name)
        if files["vix.toml"]["sha256"] != native.get("native_project_sha256"):
            raise ValueError("native SDK usage document identity differs")
        artifacts = native.get("artifact_sha256")
        if not isinstance(artifacts, dict):
            raise ValueError("native SDK artifact inventory is missing")
        for name, digest in artifacts.items():
            if name not in files or files[name]["sha256"] != digest:
                raise ValueError("native SDK artifact identity differs: " + name)
    else:
        # Preserve already prepared legacy SDKs. Format-3 discovery/version
        # authority comes exclusively from its native publication inventory.
        version_config = members["lib/cmake/Vix/VixConfigVersion.cmake"].decode().replace("\r\n", "\n")
        if not re.search(r'^set\(PACKAGE_VERSION "' + re.escape(version) + r'"\)$', version_config, re.M):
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
