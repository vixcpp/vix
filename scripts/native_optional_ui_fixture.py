#!/usr/bin/env python3
"""Prepare the real optional upstream UI provider for Core compatibility tests.

UI is outside Vix's internal source closure. Its unchanged upstream CMake
project is an explicitly acquired external fixture, never a bootstrap or native
Vix build fallback. Engine consumes only the completed, hashed local library
and headers through the existing imported-library contract.
"""

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile

import native_qualification as native
import prepare_native_cmake as compatibility


def prepare(directory: Path, archive: Path, cmake: Path, profile: str, jobs: int):
    if platform.system() != "Linux":
        raise ValueError("the historical Core optional-UI fixture declares a Linux host qualification")
    directory = directory.resolve(strict=True)
    source, _ = native.context(directory)
    specification = native.bounded_json(source / "tests/fixtures/providers/ui.json")
    if set(specification) != {"format", "repository", "revision", "version", "archive", "sha256"} or specification["format"] != 1:
        raise ValueError("unsupported optional UI fixture provenance")
    archive, cmake = archive.resolve(strict=True), cmake.resolve(strict=True)
    if archive.stat().st_size > 16 * 1024 * 1024 or native.sources.digest(archive) != specification["sha256"]:
        raise ValueError("optional UI source archive differs from its explicit pinned provenance")
    destination = source / "qualification/providers/ui"
    if destination.exists() or destination.is_symlink():
        raise ValueError("optional UI provider destination already exists")
    tool = native.build(directory, "cli::package-source-tool", "release", jobs)["artifacts"]["cli::package-source-tool"]
    work = Path(tempfile.mkdtemp(prefix="external-ui-provider-", dir=directory / "evidence"))
    upstream = work / "upstream"
    upstream.mkdir()
    prefix_name = "ui-" + specification["revision"]
    with tarfile.open(archive) as stream:
        members = stream.getmembers()
        if len(members) > 10000 or sum(entry.size for entry in members) > 32 * 1024 * 1024:
            raise ValueError("optional UI source archive exceeds its extraction budget")
        for entry in members:
            parts = Path(entry.name).parts
            if not parts or parts[0] != prefix_name:
                raise ValueError("optional UI archive root differs from its pinned revision")
            if len(parts) < 2 or entry.isdir():
                continue
            relative = native.sources.source_path(Path(*parts[1:]).as_posix())
            if relative.parts[0] not in ("src", "include", "cmake") and relative.as_posix() not in ("CMakeLists.txt", "LICENSE"):
                continue
            if not entry.isfile() or entry.size > native.sources.MAX_FILE_BYTES:
                raise ValueError("optional UI source input must be a bounded ordinary file")
            output = upstream / relative
            output.parent.mkdir(parents=True, exist_ok=True)
            with stream.extractfile(entry) as original, output.open("xb") as copied:
                shutil.copyfileobj(original, copied)
    if native.sources.digest(archive) != specification["sha256"] or not (upstream / "LICENSE").is_file():
        raise ValueError("optional UI source archive changed or omitted its upstream license")
    # Template is prepared only for this external provider's CMake consumer
    # contract. The native Core build resolves its ordinary Template target
    # through Engine; it never links a second Template archive from this prefix.
    template = work / "template-source"
    compatibility.prepare(source, Path(tool), "template", template)
    prefix = work / "installed provider"
    for name, tree, extra in (("template", template, []), ("ui", upstream,
        ["-Dtemplate_DIR=" + str(prefix / "lib/cmake/template"), "-DUI_BUILD_TESTS=OFF", "-DUI_BUILD_EXAMPLES=OFF",
         "-DUI_BUILD_BENCHMARKS=OFF", "-DUI_INSTALL=ON", "-DVIX_UI_ENABLE_LINUX_WEBVIEW=OFF"])):
        build = work / ("build-" + name)
        native.execute([cmake, "-S", tree, "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=" + profile.title(),
                        "-DCMAKE_INSTALL_PREFIX=" + str(prefix), "-DCMAKE_INSTALL_LIBDIR=lib",
                        "-DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF", "-DCMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY=OFF", *extra],
                       work, work / (name + "-configure.log"), jobs)
        native.execute([cmake, "--build", build, "--config", profile.title(), "--parallel", native.resource_check(jobs)],
                       work, work / (name + "-build.log"), jobs)
        native.execute([cmake, "--install", build, "--config", profile.title()], work, work / (name + "-install.log"), 1)
    library = prefix / "lib/libui.a"
    if not library.is_file():
        raise ValueError("optional UI fixture did not publish its expected static host library")
    records = []
    with tempfile.TemporaryDirectory(prefix=".native-ui-provider-", dir=directory) as temporary:
        stage = Path(temporary)
        files = [(library, Path("lib/library.a")), (upstream / "LICENSE", Path("LICENSE"))]
        files += [(path, Path("include") / path.relative_to(upstream / "include"))
                  for path in (upstream / "include").rglob("*") if path.is_file()]
        for original, relative in files:
            size = original.stat().st_size
            identity = native.sources.digest(original, size)
            output = stage / relative
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original, output)
            if native.sources.digest(original, size) != identity or native.sources.digest(output, size) != identity:
                raise ValueError("optional UI provider changed during materialization")
            records.append(dict(path=relative.as_posix(), bytes=size, sha256=identity))
        (stage / "vix.toml").write_text('format=2\n[project]\nname="qualified-external-ui-fixture"\ncxx-standard="c++20"\n'
            '[[targets]]\nname="ui"\nkind="static"\nlanguage="c++"\ndefault-build=false\nartifact="lib/library.a"\n'
            'includes={public=["include"]}\n[[targets.local-uses]]\nmember="template"\ntarget="template"\nvisibility="public"\n', encoding="utf-8")
        records.append(dict(path="vix.toml", bytes=(stage / "vix.toml").stat().st_size,
                            sha256=native.sources.digest(stage / "vix.toml")))
        destination.parent.mkdir(parents=True, exist_ok=True)
        stage.rename(destination)
    with (source / "vix.toml").open("a", encoding="utf-8") as stream:
        stream.write('\n[[workspace.members]]\nname="ui"\npath="qualification/providers/ui"\n')
    receipt = dict(format=1, provenance=specification, files=records, prefix=str(prefix),
        scope="Real pinned optional external UI compatibility fixture; not a required Vix/Seed/bootstrap dependency, provider download policy, universal ABI proof or source publication.")
    native.sources.write_json(directory / "evidence/optional-ui-provider.json", receipt)
    return prefix


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--cmake", required=True, type=Path)
    parser.add_argument("--profile", choices=("debug", "release"), default="debug")
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    print(prepare(args.directory, args.archive, args.cmake, args.profile, args.jobs))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("optional UI compatibility fixture: " + str(error), file=sys.stderr)
        raise SystemExit(1)
