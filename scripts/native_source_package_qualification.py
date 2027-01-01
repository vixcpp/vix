#!/usr/bin/env python3
"""Qualify generated external CMake packages, independently of internal builds.

Package boundaries are read from the existing preparation recipes/contracts.
Engine remains the source/target authority. CMake is used exclusively by the
external source-package and installed-consumer compatibility checks below.
"""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib

import native_qualification as native
import prepare_native_packages as packages


def qualify(directory: Path, repository: Path, member: str, cmake: Path, profile: str, jobs: int):
    directory = directory.resolve(strict=True)
    source, _ = native.context(directory)
    metadata = native.bounded_json(directory / "qualification.json")
    cmake = cmake.resolve(strict=True)
    recipes = ["packages/" + name + "/prepare.toml" for name in ("error", "path", "env", "json")]
    recipes += ["modules/engine/packages/" + name + "/prepare.toml" for name in ("diagnostics", "engine")]
    if member not in ("error", "path", "env", "json", "engine", "diagnostics"):
        raise ValueError("source package qualification requires a declared package recipe")
    tool = native.build(directory, "cli::package-source-tool", "release", jobs)["artifacts"]["cli::package-source-tool"]
    work = Path(tempfile.mkdtemp(prefix="external-source-packages-", dir=directory / "evidence"))
    archive = work / "packages.tar"
    prepared = packages.prepare(repository, metadata["revision"], Path(tool), recipes, archive)
    extracted = work / "sources"
    with tarfile.open(archive) as stream:
        members = stream.getmembers()
        if len(members) > packages.sources.MAX_FILES or sum(entry.size for entry in members) > packages.sources.MAX_SOURCE_BYTES:
            raise ValueError("source package transport exceeds its resource budget")
        for entry in members:
            target = extracted.joinpath(*packages.sources.source_path(entry.name).parts)
            if entry.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif entry.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                with stream.extractfile(entry) as data, target.open("xb") as output:
                    shutil.copyfileobj(data, output)
                target.chmod(0o755 if entry.mode & 0o111 else 0o644)
            else:
                raise ValueError("source package transport contains an unsupported entry")
    summary = native.bounded_json(extracted / "packages.json")
    if native.sources.digest(archive) != prepared["sha256"]:
        raise ValueError("source package transport changed during extraction")
    native.sources.verify_sources(extracted, summary)
    roots = {record["package"]["name"]: extracted / record["path"] for record in summary["packages"]}
    order, visiting = [], set()

    def dependency(name):
        if name in visiting:
            raise ValueError("external package dependency cycle")
        if name in order:
            return
        if name not in roots:
            raise ValueError("external package dependency lacks its declared source candidate")
        visiting.add(name)
        with (roots[name] / "vix.package.toml").open("rb") as stream:
            contract = tomllib.load(stream)
        for requirement in contract.get("packages", []):
            dependency(requirement["name"])
        visiting.remove(name)
        order.append(name)

    dependency(member)
    prefix = work / "installed prefix"
    for name in order:
        build = work / ("build-" + name)
        native.execute([cmake, "-S", roots[name], "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=" + profile.title(),
                        "-DCMAKE_INSTALL_PREFIX=" + str(prefix), "-DCMAKE_PREFIX_PATH=" + str(prefix)], work,
                       work / (name + "-configure.log"), jobs)
        native.execute([cmake, "--build", build, "--config", profile.title(), "--parallel", native.resource_check(jobs)],
                       work, work / (name + "-build.log"), jobs)
        native.execute([cmake, "--install", build, "--config", profile.title()], work,
                       work / (name + "-install.log"), 1)
    relocated = work / "relocated prefix"
    prefix.rename(relocated)
    extracted.rename(work / "retired source")
    for path in relocated.rglob("*.cmake"):
        text = path.read_text(encoding="utf-8")
        if str(prefix) in text or str(extracted) in text:
            raise ValueError("installed CMake package retains its original source or installation prefix")
    consumer = work / "consumer"
    consumer.mkdir()
    if member in ("engine", "diagnostics"):
        # Keep the real independent consumer; it builds and runs a native
        # mixed-language project and checks warm reuse and ABA invalidation.
        implementation = "EngineConsumer.cpp" if member == "engine" else "DiagnosticsConsumerTests.cpp"
        fixture = source / "modules/engine/tests" / ("consumers/" + implementation if member == "engine" else implementation)
        shutil.copyfile(fixture, consumer / implementation)
    else:
        header = dict(error="vix/error/Result.hpp", path="vix/path/Path.hpp", env="vix/env/Env.hpp", json="vix/json/json.hpp")[member]
        implementation = "main.cpp"
        (consumer / implementation).write_text("#include <" + header + ">\nint main(){return 0;}\n", encoding="utf-8")
    (consumer / "CMakeLists.txt").write_text("cmake_minimum_required(VERSION 3.20)\n"
        "project(NativePackageConsumer LANGUAGES C CXX)\nfind_package(vix_" + member + " CONFIG REQUIRED)\n"
        "find_package(Threads REQUIRED)\nadd_executable(consumer " + implementation + ")\n"
        "target_compile_features(consumer PRIVATE cxx_std_20)\n"
        "target_link_libraries(consumer PRIVATE vix::" + member + " Threads::Threads)\n"
        "if(MINGW)\n target_link_options(consumer PRIVATE -municode)\nendif()\n", encoding="utf-8")
    build = work / "consumer-build"
    native.execute([cmake, "-S", consumer, "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=" + profile.title(),
                    "-DCMAKE_PREFIX_PATH=" + str(relocated)], work, work / "consumer-configure.log", jobs)
    native.execute([cmake, "--build", build, "--config", profile.title(), "--parallel", native.resource_check(jobs)],
                   work, work / "consumer-build.log", jobs)
    executable = build / ("consumer.exe" if os.name == "nt" else "consumer")
    arguments = [executable]
    if member == "engine":
        cache = (build / "CMakeCache.txt").read_text(encoding="utf-8")
        import re
        def compiler(name):
            match = re.search(r"^CMAKE_" + name + r"_COMPILER:FILEPATH=(.+)$", cache, re.M)
            if match is None:
                raise ValueError("external Engine consumer lacks observed compiler evidence")
            return match[1].strip()
        arguments += [work / "native-fixtures", compiler("CXX"), compiler("C")]
    native.execute(arguments, work, work / "consumer-run.log", 1)
    native.sources.write_json(work / "results.json", dict(status="PASS", member=member, profile=profile,
        source_revision=metadata["revision"], package_order=order, archive_sha256=native.sources.digest(archive),
        scope="Actual generated source-package build/install and relocated independent CMake consumer; no internal CMake build or public publication."))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--repository", required=True, type=Path)
    parser.add_argument("--member", required=True)
    parser.add_argument("--cmake", required=True, type=Path)
    parser.add_argument("--profile", choices=("debug", "release"), default="release")
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    options = parser.parse_args()
    qualify(options.directory, options.repository, options.member, options.cmake, options.profile, options.jobs)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("native source package qualification: " + str(error), file=sys.stderr)
        raise SystemExit(1)
