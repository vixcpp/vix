#!/usr/bin/env python3
"""Prepare finite external CMake compatibility trees from Engine source models.

This is not the internal Vix build path or Registry publication. The native
metadata tool owns source/target resolution; this adapter materializes explicit
files, provider names and notices for independent CMake consumers.
The caller authorizes the prepared source tree; observed file hashes establish
copy integrity, not upstream authenticity or permission to publish it.
"""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib

import prepare_native_packages as packages


def declarations(source: Path):
    path = source / "packages/cmake/compatibility.toml"
    if path.stat().st_size > 1024 * 1024:
        raise ValueError("external compatibility bindings exceed their byte budget")
    with path.open("rb") as stream:
        document = tomllib.load(stream)
    if set(document) != {"format", "packages"} or type(document["format"]) is not int or document["format"] != 1 or not isinstance(document["packages"], dict) or not 0 < len(document["packages"]) <= 256:
        raise ValueError("unsupported external compatibility bindings")
    for name, entry in document["packages"].items():
        if not re.fullmatch(r"[a-z][a-z0-9-]*", name) or not isinstance(entry, dict) or not {"name", "version", "exports"} <= set(entry) or set(entry) - {"name", "version", "exports", "providers", "notices"}:
            raise ValueError("invalid external compatibility package boundary")
        if not isinstance(entry["name"], str) or not isinstance(entry["version"], str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", entry["name"]) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", entry["version"]):
            raise ValueError("invalid external compatibility configuration identity")
        if not isinstance(entry["exports"], dict) or not 0 < len(entry["exports"]) <= 256:
            raise ValueError("external compatibility requires explicit bounded exports")
        for source_target, value in entry["exports"].items():
            if not isinstance(source_target, str) or not isinstance(value, dict) or set(value) != {"target", "alias"} or any(not isinstance(item, str) or not item for item in value.values()):
                raise ValueError("invalid external native export binding")
        if not isinstance(entry.get("providers", {}), dict) or len(entry.get("providers", {})) > 256:
            raise ValueError("external provider bindings exceed their type or entry budget")
        for value in entry.get("providers", {}).values():
            if not isinstance(value, dict) or not {"alias", "package", "minimum"} <= set(value) or set(value) - {"alias", "package", "minimum", "optional"} or any(not isinstance(value[key], str) or not value[key] for key in ("alias", "package", "minimum")) or type(value.get("optional", False)) is not bool or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", value["package"]) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value["minimum"]):
                raise ValueError("invalid explicit external provider configuration")
        if not isinstance(entry.get("notices", []), list) or len(entry.get("notices", [])) > 256:
            raise ValueError("invalid external source notice inventory")
        for notice in entry.get("notices", []):
            packages.sources.source_path(notice)
    return document["packages"]


def prepare(source: Path, tool: Path, member: str, output: Path):
    source, tool = source.resolve(strict=True), tool.resolve(strict=True)
    output = output.absolute()
    if output.exists() or output.is_symlink() or output.resolve().is_relative_to(source):
        raise ValueError("external compatibility output must be new and outside the source tree")
    spec = declarations(source).get(member)
    if spec is None:
        raise ValueError("unknown external compatibility package boundary")
    command = [str(tool), "--cmake-workspace", str(source), "--name", spec["name"], "--version", spec["version"]]
    for name, binding in spec["exports"].items():
        command += ["--export", name + "=" + binding["target"], "--cmake-export", binding["target"] + "=" + binding["alias"]]
    for name, binding in spec.get("providers", {}).items():
        command += ["--cmake-optional-boundary" if binding.get("optional", False) else "--cmake-boundary", name + "=" + binding["alias"]]
    identity = packages.sources.digest(tool)
    with tempfile.TemporaryFile() as data:
        subprocess.run(command, stdout=data, check=True, timeout=30)
        data.seek(0)
        raw = data.read(128 * 1024 * 1024 + 1)
    if len(raw) > 128 * 1024 * 1024 or packages.sources.digest(tool) != identity:
        raise ValueError("external source metadata is excessive or its tool changed")
    model = json.loads(raw)
    if model.get("format") != 1 or model.get("purpose") != "external-cmake" or "manifest" in model or "contract" in model:
        raise ValueError("external compatibility requires its distinct non-Registry metadata contract")
    if model["name"] != spec["name"] or model["version"] != spec["version"]:
        raise ValueError("external compatibility identity changed during projection")
    requirements = {}
    for alias in model["external_targets"].values():
        matches = [entry for entry in spec.get("providers", {}).values() if entry["alias"] == alias]
        if len(matches) != 1:
            raise ValueError("selected native external target lacks one explicit provider")
        provider = matches[0]
        previous = requirements.setdefault(provider["package"], provider["minimum"])
        if previous != provider["minimum"]:
            raise ValueError("external provider versions disagree")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".native-cmake-", dir=output.parent) as temporary:
        stage = Path(temporary) / "package"
        stage.mkdir()
        records, copied, notices = [], set(), set()
        total = 0

        def copy(relative):
            nonlocal total
            relative = packages.sources.source_path(relative).as_posix()
            parts = Path(relative).parts
            if parts[0] == "notes" or any(part in (".git", ".vix") or part == ".env" or part.startswith(".env.") for part in parts):
                raise ValueError("external compatibility cannot materialize private tracking, caches or environment configuration")
            if relative in copied:
                return
            original = source.joinpath(*Path(relative).parts)
            if original.is_symlink() or not original.resolve(strict=True).is_relative_to(source) or not original.is_file():
                raise ValueError("external source input is aliased or escapes its prepared source closure")
            size = original.stat().st_size
            total += size
            if len(copied) >= packages.sources.MAX_FILES or size > packages.sources.MAX_FILE_BYTES or total > packages.sources.MAX_SOURCE_BYTES:
                raise ValueError("external source file inventory exceeds its resource budget")
            digest = packages.sources.digest(original, size)
            destination = stage / "sources" / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            # Reuse the common finite-file publisher and byte validation.
            packages.generated(stage, "sources/" + relative, original.read_bytes(), records)
            if packages.sources.digest(original, size) != digest or packages.sources.digest(destination, size) != digest:
                raise ValueError("external source input changed during materialization")
            copied.add(relative)

        def native_file(locator):
            path = packages.sources.source_path(locator)
            if path.parts[0] != "sources" or len(path.parts) < 2:
                raise ValueError("native compatibility file lacks its explicit source-root mapping")
            return Path(*path.parts[1:])

        for locator in model["sources"]:
            copy(native_file(locator).as_posix())
        # Quoted includes also search each translation unit's own directory.
        # Preserve its support files with the same non-translation-unit rule
        # used by prepared Registry source packages; do not invent extra units.
        parents = {native_file(locator).parent for locator in model["sources"]}
        units = {".c", ".cpp", ".cc", ".cxx", ".c++", ".m", ".mm", ".s"}
        for parent in sorted(parents, key=lambda path: (len(path.parts), str(path))):
            if any(parent != other and parent.is_relative_to(other) for other in parents):
                continue
            count = 0
            for root, directories, files in os.walk(source / parent, followlinks=False):
                count += len(directories) + len(files)
                if count > packages.sources.MAX_FILES:
                    raise ValueError("private source support inventory exceeds its entry budget")
                for name in list(directories):
                    path = Path(root) / name
                    if path.is_symlink():
                        raise ValueError("private source support contains an aliased directory")
                    relative = path.relative_to(source)
                    if name in (".git", ".vix") or relative.parts[0] == "notes":
                        directories.remove(name)
                for name in sorted(files):
                    path = Path(root) / name
                    if path.suffix.lower() not in units and name not in (".git", ".env"):
                        copy(path.relative_to(source).as_posix())
        for include in model["include_directories"]:
            relative = native_file(include["path"])
            directory = source / relative
            if directory.is_symlink() or not directory.resolve(strict=True).is_relative_to(source) or not directory.is_dir():
                raise ValueError("native include directory escapes its source closure")
            count = 0
            for root, directories, files in os.walk(directory, followlinks=False):
                count += len(directories) + len(files)
                if count > packages.sources.MAX_FILES:
                    raise ValueError("native include inventory exceeds its entry budget")
                for name in directories:
                    if (Path(root) / name).is_symlink():
                        raise ValueError("native include inventory contains an aliased directory")
                for name in sorted(files):
                    copy((Path(root) / name).relative_to(source).as_posix())
        for owner in model["owners"]:
            root = Path(owner["root"])
            if not root.is_absolute() or not root.resolve(strict=True).is_relative_to(source):
                raise ValueError("native source owner escapes its workspace")
            if packages.sources.digest(root / "vix.toml") != owner["manifest_sha256"]:
                raise ValueError("native owner manifest changed after projection")
            relative = root.relative_to(source)
            copy((relative / "vix.toml").as_posix())
            licenses = [root / name for name in ("LICENSE", "LICENSE.txt", "LICENSE.MIT") if (root / name).is_file()]
            if not licenses:
                raise ValueError("native source owner lacks its upstream license")
            for license in licenses:
                relative = license.relative_to(source).as_posix()
                copy(relative)
                notices.add("sources/" + relative)
        for notice in spec.get("notices", []):
            copy(notice)
            notices.add("sources/" + notice)
        # The existing generic source-package renderer supplies configuration
        # boilerplate; there is no second source/option graph in this adapter.
        compatibility = dict(package=dict(name=model["name"], version=model["version"]), cmake=model["cmake"], dependencies={})
        entrypoint = packages.cmake_entrypoint({}, compatibility, {})
        discovery = "".join("find_package(" + name + " " + version + " REQUIRED)\n" for name, version in sorted(requirements.items()))
        entrypoint = entrypoint.replace("include(NativeSourceTargets.cmake)\n", discovery + "include(NativeSourceTargets.cmake)\n")
        for notice in sorted(notices):
            entrypoint += "set(_vix_source_notice " + packages.quoted(notice) + ")\n"
            entrypoint += 'string(PREPEND _vix_source_notice "${CMAKE_CURRENT_LIST_DIR}/")\n'
            entrypoint += "set(_vix_source_notice_dir " + packages.quoted(str(Path(notice).parent.as_posix())) + ")\n"
            entrypoint += 'string(PREPEND _vix_source_notice_dir "${CMAKE_INSTALL_DATADIR}/licenses/${_VIX_SOURCE_PACKAGE_NAME}/")\n'
            entrypoint += 'install(FILES "${_vix_source_notice}" DESTINATION "${_vix_source_notice_dir}")\n'
        config = "@PACKAGE_INIT@\ninclude(CMakeFindDependencyMacro)\n"
        config += "".join("find_dependency(" + name + " " + version + " REQUIRED)\n" for name, version in sorted(requirements.items()))
        config += model["cmake"]["requirements"] + '\ninclude("${CMAKE_CURRENT_LIST_DIR}/' + model["name"] + 'Targets.cmake")\n'
        config += model["cmake"]["installed_aliases"] + "\ncheck_required_components(" + model["name"] + ")\n"
        for name, content in (("CMakeLists.txt", entrypoint), ("NativeSourceTargets.cmake", model["cmake"]["targets"]),
                              ("cmake/" + model["name"] + "Config.cmake.in", config)):
            packages.generated(stage, name, content.encode("utf-8"), records)
        receipt = dict(format=1, purpose="external-cmake", member=member, name=model["name"], version=model["version"],
                       metadata_tool_sha256=identity, external_packages=requirements, files=records)
        packages.sources.write_json(stage / "native-source-provenance.json", receipt)
        packages.sources.verify_sources(stage, receipt)
        if output.exists() or output.is_symlink():
            raise ValueError("external compatibility destination appeared before publication")
        stage.rename(output)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--tool", required=True, type=Path)
    parser.add_argument("--member", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = prepare(args.source, args.tool, args.member, args.output)
    print(json.dumps(dict(name=result["name"], version=result["version"], external_packages=result["external_packages"])))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("native CMake compatibility preparation: " + str(error), file=sys.stderr)
        raise SystemExit(1)
