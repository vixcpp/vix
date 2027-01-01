"""Finite native SDK publication inventory used by release preparation.

This reads publication evidence, never native manifests or generated CMake code.
It verifies consistency; source authorization and release signing remain the
caller's responsibility. The outer release authenticates the provenance itself.
"""

import hashlib
import json
from pathlib import Path
import re
import shutil
import stat

from prepare_bootstrap_sources import source_path

PROVENANCE = "share/vix/native-sdk-build.json"
MAX_METADATA = 32 * 1024 * 1024
MAX_PAYLOAD = 512 * 1024 * 1024


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate native SDK inventory field")
        value[key] = item
    return value


def validate_official_sdk_api_path(name: str) -> None:
    parts = name.lower().split("/")
    if parts[0] == "include" and any(parts[index] == "vix" and parts[index + 1] in ("engine", "diagnostics")
                                    for index in range(1, len(parts) - 1)):
        raise ValueError("independent Engine or Diagnostics APIs cannot enter the official SDK")


def parse_native_sdk_inventory(data: bytes, distribution: str, version: str) -> dict:
    if len(data) > MAX_METADATA:
        raise ValueError("native SDK inventory exceeds its metadata limit")
    value = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object)
    fields = {"format", "distribution", "version", "configuration", "toolchain_identity_sha256", "manifests", "files"}
    if not isinstance(value, dict) or set(value) != fields or type(value["format"]) is not int or value["format"] != 1:
        raise ValueError("native SDK preparation requires a versioned finite publication inventory")
    if (not re.fullmatch(r"[0-9a-f]{40}", distribution) or value["distribution"] != distribution or
            not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9.-]{1,256}", version) or value["version"] != version):
        raise ValueError("native SDK source revision or version differs from the distribution")
    if (not isinstance(value["configuration"], str) or not value["configuration"] or len(value["configuration"]) > 4096 or
            not isinstance(value["toolchain_identity_sha256"], str) or
            not re.fullmatch(r"[0-9a-f]{64}", value["toolchain_identity_sha256"])):
        raise ValueError("native SDK build evidence is invalid")
    manifests = value["manifests"]
    if (not isinstance(manifests, dict) or not manifests or len(manifests) > 4096 or
            any(not key or len(key) > 4096 or not isinstance(digest, str) or
                not re.fullmatch(r"[0-9a-f]{64}", digest) for key, digest in manifests.items())):
        raise ValueError("native SDK source manifest evidence is invalid")
    files = value["files"]
    if not isinstance(files, dict) or not files or len(files) > 100008:
        raise ValueError("native SDK payload inventory is empty or exceeds its file limit")
    required = {"vix.toml", "share/vix/native-sdk-usage.json", "lib/cmake/Vix/VixConfig.cmake",
                "lib/cmake/Vix/VixTargets.cmake", "lib/cmake/Vix/VixConfigVersion.cmake"}
    if not required <= files.keys() or PROVENANCE in files:
        raise ValueError("native SDK inventory is incomplete or contains a self-digest cycle")
    total = names = 0
    folded = set()
    ascii_case = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
    for name, record in files.items():
        path = source_path(name)
        if (len(name.encode("utf-8")) > 4096 or ".vix" in (part.lower() for part in path.parts) or
                not (path.parts[0] in ("include", "lib") or name in ("vix.toml", "share/vix/native-sdk-usage.json"))):
            raise ValueError("native SDK file is outside the public library payload")
        validate_official_sdk_api_path(name)
        key = name.translate(ascii_case)
        if key in folded:
            raise ValueError("native SDK payload paths collide")
        folded.add(key)
        names += len(name.encode("utf-8"))
        if (not isinstance(record, dict) or set(record) != {"bytes", "sha256"} or
                type(record["bytes"]) is not int or not 0 <= record["bytes"] <= 256 * 1024 * 1024 or
                not isinstance(record["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])):
            raise ValueError("native SDK file has invalid size or SHA-256 evidence")
        total += record["bytes"]
    if total > MAX_PAYLOAD or names > 16 * 1024 * 1024 + 32768:
        raise ValueError("native SDK inventory exceeds its payload budget")
    for name in files:
        if any(parent.as_posix().translate(ascii_case) in folded for parent in source_path(name).parents if parent.parts):
            raise ValueError("native SDK payload has a file/directory collision")
    return files


def file_digest(path: Path, expected_bytes: int) -> str:
    observed = path.lstat()
    if (not stat.S_ISREG(observed.st_mode) or observed.st_size != expected_bytes or
            getattr(observed, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        raise ValueError("native SDK payload file is missing, nonregular or has changed size")
    result = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while block := stream.read(65536):
            size += len(block)
            if size > expected_bytes:
                raise ValueError("native SDK payload grew during verification")
            result.update(block)
    if size != expected_bytes:
        raise ValueError("native SDK payload was truncated during verification")
    return result.hexdigest()


def copy_native_sdk_payload(source: Path, destination: Path, distribution: str, version: str) -> dict:
    source = source.resolve(strict=True)
    if destination.resolve(strict=False).is_relative_to(source):
        raise ValueError("native SDK output must remain outside its immutable source prefix")
    provenance = source / PROVENANCE
    if not provenance.resolve(strict=True).is_relative_to(source):
        raise ValueError("native SDK provenance resolves outside its source prefix")
    size = provenance.lstat().st_size
    if size > MAX_METADATA:
        raise ValueError("native SDK provenance exceeds its metadata limit")
    provenance_digest = file_digest(provenance, size)
    with provenance.open("rb") as stream:
        data = stream.read(MAX_METADATA + 1)
    if hashlib.sha256(data).hexdigest() != provenance_digest:
        raise ValueError("native SDK provenance changed during admission")
    files = dict(parse_native_sdk_inventory(data, distribution, version))
    files[PROVENANCE] = {"bytes": size, "sha256": provenance_digest}
    # Admit all input paths and bytes before creating the new caller-owned tree.
    for name, record in files.items():
        path = source.joinpath(*source_path(name).parts)
        if not path.resolve(strict=True).is_relative_to(source) or file_digest(path, record["bytes"]) != record["sha256"]:
            raise ValueError("native SDK payload differs from its publication inventory: " + name)
    destination.mkdir(parents=False, exist_ok=False)
    for name, record in files.items():
        path = source.joinpath(*source_path(name).parts)
        output = destination.joinpath(*source_path(name).parts)
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, output)
        output.chmod(0o644)
        if file_digest(output, record["bytes"]) != record["sha256"]:
            raise ValueError("native SDK payload changed while being copied: " + name)
    return files
