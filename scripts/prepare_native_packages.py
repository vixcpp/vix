#!/usr/bin/env python3
"""Prepare source package candidates from a pinned local Vix source revision.

This maintainer tool does not build, acquire or publish Registry packages. It
uses the existing pinned-source reader and archive writer, and delegates native
manifest/graph interpretation to vix-package-source. Recipes describe package
boundaries, public file inventories and existing CMake consumption entrypoints,
never a second compilation graph. The resulting tar is transport, not Vix's
canonical package encoding. Qualification/publication still use Vix itself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import signal
import subprocess
import sys
import tempfile

if sys.version_info < (3, 11):
    raise SystemExit("Python 3.11 or newer is required for package preparation")

import tomllib
import prepare_bootstrap_sources as sources


def keys(value: object, allowed: set[str], subject: str) -> dict:
    if not isinstance(value, dict) or set(value) - allowed:
        raise ValueError(f"unsupported fields or type in {subject}")
    return value


def strings(value: object, subject: str) -> dict[str, str]:
    if (not isinstance(value, dict) or len(value) > 256 or
            any(not isinstance(key, str) or not key or not isinstance(item, str) or not item
                for key, item in value.items())):
        raise ValueError(f"invalid string bindings in {subject}")
    return value


def recipe(path: Path) -> dict:
    if path.stat().st_size > 1024 * 1024:
        raise ValueError("source package recipe exceeds its byte limit")
    with path.open("rb") as stream:
        value = keys(tomllib.load(stream), {"format", "contract", "primary-member", "exports",
                                          "external-targets", "headers", "cmake"}, "package recipe")
    if type(value.get("format")) is not int or value["format"] != 1:
        raise ValueError("unsupported source package recipe format")
    sources.source_path(value.get("contract", ""))
    if not strings(value.get("exports"), "exports"):
        raise ValueError("source package recipe requires exported targets")
    strings(value.get("external-targets", {}), "external-targets")
    headers = value.get("headers")
    if not isinstance(headers, dict) or not headers or len(headers) > 256:
        raise ValueError("source package recipe requires explicit owner header inventories")
    for name, directories in headers.items():
        if (not isinstance(name, str) or not name or not isinstance(directories, list) or
                not directories or len(directories) > 64):
            raise ValueError("invalid public header inventory")
        for directory in directories:
            sources.source_path(directory)
    if not isinstance(value.get("primary-member"), str) or value["primary-member"] not in headers:
        raise ValueError("primary source member has no public header inventory")
    cmake = keys(value.get("cmake", {}), {"dependencies", "defaults", "source-variables"}, "CMake consumption")
    for name in strings(cmake.get("dependencies", {}), "CMake dependencies").values():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise ValueError("invalid CMake package configuration name")
    defaults = cmake.get("defaults", {})
    if not isinstance(defaults, dict) or len(defaults) > 64:
        raise ValueError("invalid CMake consumption defaults")
    for name, item in defaults.items():
        if (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or
                type(item) not in (str, bool) or
                (isinstance(item, str) and (len(item) > 4096 or any(ord(c) < 32 or ord(c) == 127 for c in item)))):
            raise ValueError("invalid CMake consumption default")
    for name, member in strings(cmake.get("source-variables", {}), "CMake source variables").items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or member not in headers:
            raise ValueError("CMake source variable requires a selected source member")
    return value


def below(path: str, directory: str) -> bool:
    return directory == "." or path == directory or path.startswith(directory + "/")


def quoted(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$") + '"'


def cmake_entrypoint(spec: dict, model: dict, owners: dict[str, dict]) -> str:
    cmake = spec.get("cmake", {})
    lines = ["cmake_minimum_required(VERSION 3.20)",
             "project(vix_source_package LANGUAGES NONE)"]
    for alias, configuration in sorted(cmake.get("dependencies", {}).items()):
        dependency = model.get("dependencies", {}).get(alias)
        if (not isinstance(dependency, dict) or not dependency.get("exact") or
                not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", dependency.get("version", ""))):
            raise ValueError("CMake consumption requires an explicit stable exact Registry dependency")
        lines.append(f"find_package({configuration} {dependency['version']} EXACT CONFIG REQUIRED)")
    for name, value in sorted(cmake.get("defaults", {}).items()):
        kind, literal = ("BOOL", "ON" if value else "OFF") if isinstance(value, bool) else ("STRING", value)
        lines.append(f"set({name} {quoted(literal)} CACHE {kind} \"Prepared source package default\")")
    for name, member in sorted(cmake.get("source-variables", {}).items()):
        destination = owners[member]["destination"]
        directory = '"${CMAKE_CURRENT_LIST_DIR}/' + quoted(destination)[1:]
        lines.append(f"set({name} {directory} CACHE PATH \"Prepared local source provider\")")
    directory = owners[spec["primary-member"]]["destination"]
    directory = '"${CMAKE_CURRENT_LIST_DIR}/' + quoted(directory)[1:]
    lines.append(f"add_subdirectory({directory} _vix-package)")
    return "\n".join(lines) + "\n"


def generated(root: Path, relative: str, value: bytes, records: list[dict]) -> None:
    if len(value) > sources.MAX_FILE_BYTES:
        raise ValueError("generated source package metadata exceeds its byte limit")
    path = root.joinpath(*sources.source_path(relative).parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(value)
    path.chmod(0o644)
    records.append({"path": relative, "mode": "100644", "bytes": len(value),
                    "sha256": hashlib.sha256(value).hexdigest()})


def prepare_candidate(upstream: Path, inventory: dict, spec: dict, model: dict,
                      output: Path, recipe_identity: str) -> dict:
    if type(model.get("format")) is not int or model["format"] != 1 or not isinstance(model.get("owners"), list):
        raise ValueError("unsupported source metadata tool response")
    owners = {}
    for owner in model["owners"]:
        relative = Path(owner["root"]).relative_to(upstream).as_posix()
        sources.source_path(owner["destination"])
        if owner["destination"] != (PurePosixPath("sources") / relative).as_posix():
            raise ValueError("source metadata owner destination does not match its workspace location")
        if owner["member"] in owners:
            raise ValueError("duplicate projected source owner")
        owners[owner["member"]] = dict(owner, relative=relative)
        if sources.digest(upstream / relative / "vix.toml") != owner["manifest_sha256"]:
            raise ValueError("source manifest changed after its native projection")
    if set(owners) != set(spec["headers"]):
        raise ValueError("projected source owners differ from the recipe's explicit public file inventories")
    package = model.get("package", {})
    prefix = sources.source_path("/".join(package.get(key, "") for key in ("publisher", "name", "version")))
    package_root = output.joinpath(*prefix.parts)
    package_root.mkdir(parents=True, exist_ok=False)
    records: list[dict] = []
    origin = []
    required = {sources.source_path(name).as_posix() for name in model["sources"]}
    parents = {PurePosixPath(name).parent.as_posix() for name in required}
    matched = set()
    aliases = []
    repositories = {}
    for record in inventory["files"]:
        candidates = [owner for owner in owners.values() if below(record["path"], owner["relative"])]
        if not candidates:
            continue
        owner = max(candidates, key=lambda item: len(PurePosixPath(item["relative"]).parts))
        local = PurePosixPath(record["path"]).relative_to(owner["relative"]).as_posix()
        destination = (PurePosixPath(owner["destination"]) / local).as_posix()
        public = any(below(local, directory) for directory in spec["headers"][owner["member"]])
        private = (any(below(destination, directory) for directory in parents) and
                   PurePosixPath(local).suffix.lower() not in {".c", ".cpp", ".cc", ".cxx", ".c++", ".m", ".mm", ".s"})
        license_file = "/" not in local and local.upper().startswith(("LICENSE", "COPYING", "NOTICE"))
        compatibility = owner["member"] == spec["primary-member"] and (local == "CMakeLists.txt" or below(local, "cmake"))
        if not (public or private or license_file or compatibility or local == "vix.toml" or destination in required):
            continue
        selected = sources.source_path(destination)
        target = package_root.joinpath(*selected.parts)
        source = upstream.joinpath(*sources.source_path(record["path"]).parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() or target.is_symlink() or not target.parent.resolve().is_relative_to(package_root.resolve()):
            raise ValueError("source package file collides or escapes its preparation root")
        if record["mode"] == "120000":
            target.symlink_to(os.readlink(source)); aliases.append(target)
        else:
            with source.open("rb") as original, target.open("xb") as copied:
                size = 0
                while chunk := original.read(1024 * 1024):
                    size += len(chunk)
                    if size > record["bytes"]:
                        raise ValueError("source file grew after its verified snapshot")
                    copied.write(chunk)
            target.chmod(0o755 if record["mode"] == "100755" else 0o644)
        records.append(dict(record, path=destination))
        origin.append({"path": destination, "source": record["path"], "git_object": record["git_object"],
                       "mode": record["mode"], "sha256": record["sha256"]})
        if destination in required:
            matched.add(destination)
        repository = max((item for item in inventory["repositories"] if below(record["path"], item["path"])),
                         key=lambda item: len(PurePosixPath(item["path"]).parts))
        repositories[repository["path"]] = repository["revision"]
    if matched != required:
        raise ValueError("source package has missing declared compilation inputs")
    for alias in aliases:
        if not alias.resolve(strict=True).is_relative_to(package_root.resolve()):
            raise ValueError("source package symlink escapes its prepared source closure")
    sources.verify_sources(package_root, {"files": records})
    primary = owners[spec["primary-member"]]
    licenses = [item for item in records if PurePosixPath(item["path"]).parent.as_posix() == primary["destination"] and
                PurePosixPath(item["path"]).name.upper().startswith(("LICENSE", "COPYING"))]
    if not licenses:
        raise ValueError("source package primary owner has no preserved license")
    root_license = package_root / licenses[0]["path"]
    generated(package_root, "LICENSE", root_license.read_bytes(), records)
    if not (package_root / primary["destination"] / "CMakeLists.txt").is_file():
        raise ValueError("source package has no declared existing CMake consumption entrypoint")
    generated(package_root, "CMakeLists.txt", cmake_entrypoint(spec, model, owners).encode("utf-8"), records)
    generated(package_root, "vix.toml", model["manifest"].encode("utf-8"), records)
    generated(package_root, "vix.package.toml", model["contract"].encode("utf-8"), records)
    provenance = {"format": 1, "package": package, "recipe_sha256": recipe_identity,
                  "workspace_manifest_sha256": model["workspace_manifest_sha256"],
                  "repositories": [{"path": path, "revision": revision} for path, revision in sorted(repositories.items())],
                  "files": origin}
    generated(package_root, "source-provenance.json", (json.dumps(provenance, indent=2, sort_keys=True) + "\n").encode("utf-8"), records)
    sources.verify_sources(package_root, {"files": records})
    for directory in model["include_directories"]:
        if not package_root.joinpath(*sources.source_path(directory).parts).is_dir():
            raise ValueError("source package header inventory omitted a declared include directory")
    return {"path": prefix.as_posix(), "package": package,
            "files": [dict(item, path=(prefix / item["path"]).as_posix()) for item in records]}


def prepare(repository: Path, revision: str, tool: Path, recipes: list[str], output: Path) -> dict:
    if not recipes or len(recipes) > 256:
        raise ValueError("package preparation requires a bounded nonempty recipe selection")
    if output.is_symlink():
        raise ValueError("package bundle destination cannot be a symlink")
    repository, tool, output = repository.resolve(strict=True), tool.resolve(strict=True), output.resolve()
    if output.exists() or output.is_symlink() or output.is_relative_to(repository):
        raise ValueError("package bundle destination must be absent and outside its source repository")
    output.parent.mkdir(parents=True, exist_ok=True)
    tool_identity = sources.digest(tool)
    with tempfile.TemporaryDirectory(prefix=".vix-package-sources-", dir=output.parent) as temporary:
        staging = Path(temporary); upstream = staging / "upstream"
        inventory = sources.snapshot(repository, revision, upstream)
        bundle = staging / "bundle"; content = bundle / "sources"; content.mkdir(parents=True)
        packages = []
        for name in recipes:
            recipe_file = upstream.joinpath(*sources.source_path(name).parts)
            spec = recipe(recipe_file)
            contract = upstream.joinpath(*sources.source_path(spec["contract"]).parts)
            command = [str(tool), str(upstream), str(contract)]
            for source, target in sorted(spec["exports"].items()):
                command += ["--export", source + "=" + target]
            for source, target in sorted(spec.get("external-targets", {}).items()):
                command += ["--external", source + "=" + target]
            response = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False)
            if response.returncode:
                raise ValueError("native source projection failed: " + response.stderr[:8192].decode("utf-8", errors="replace"))
            if len(response.stdout) > 64 * 1024 * 1024:
                raise ValueError("native source projection exceeds its metadata byte limit")
            model = json.loads(response.stdout)
            if sources.digest(tool) != tool_identity:
                raise ValueError("source metadata tool changed during preparation")
            sources.verify_sources(upstream, inventory)
            packages.append(prepare_candidate(upstream, inventory, spec, model, content, sources.digest(recipe_file)))
        files = [item for package in packages for item in package["files"]]
        if len(files) > sources.MAX_FILES or sum(item["bytes"] for item in files) > sources.MAX_SOURCE_BYTES:
            raise ValueError("prepared source packages exceed their file or byte budget")
        derived = {"format": 1, "revision": inventory["revision"], "files": files}
        sources.verify_sources(content, derived)
        summary = {"format": 1, "revision": inventory["revision"],
                   "packages": [{"path": "sources/" + item["path"], "package": item["package"]} for item in packages],
                   "files": [{"path": "sources/" + item["path"], "sha256": item["sha256"], "mode": item["mode"]} for item in files]}
        sources.write_json(bundle / "packages.json", summary)
        archive = staging / "native-packages.tar"
        sources.write_archive(bundle, derived, ["sources/" + item["path"] for item in files] + ["packages.json"], archive)
        sources.verify_sources(upstream, inventory)
        result = {"revision": inventory["revision"], "packages": len(packages), "sha256": sources.digest(archive),
                  "bytes": archive.stat().st_size, "tool_sha256": tool_identity}
        os.link(archive, output)
        return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--tool", type=Path, required=True)
    parser.add_argument("--recipe", action="append", required=True, help="recipe path in the pinned workspace")
    parser.add_argument("--output", type=Path, required=True, help="new source candidate transport tar")
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.repository, args.revision, args.tool, args.recipe, args.output), sort_keys=True))
        return 0
    except KeyboardInterrupt:
        print("package preparation interrupted; no incomplete bundle published", file=sys.stderr)
        return 130
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("package preparation failed: " + str(error), file=sys.stderr)
        return 1


def interrupted(_signal, _frame) -> None:
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    raise SystemExit(main())
