#!/usr/bin/env python3
"""Qualify generated external CMake packages, independently of internal builds.

Package boundaries are read from the existing preparation recipes/contracts.
Engine remains the source/target authority. CMake is used exclusively by the
external source-package and installed-consumer compatibility checks below.
"""

import argparse
import hashlib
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

PACKAGE_RECIPES = tuple("packages/" + name + "/prepare.toml" for name in ("error", "path", "env", "json")) + \
    tuple("modules/engine/packages/" + name + "/prepare.toml" for name in ("diagnostics", "engine"))


def extract_candidates(archive: Path, expected_sha256: str, output: Path, expected_revision=None):
    """Validate one prepared transport before exposing its external consumers."""
    import re
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("source package transport requires its explicit SHA-256")
    archive = archive.resolve(strict=True)
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("source candidate extraction requires a new output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".source-consumer-", dir=output.parent) as temporary:
        stage = Path(temporary)
        snapshot = stage / "verified.tar"
        identity, total = hashlib.sha256(), 0
        with archive.open("rb") as stream, snapshot.open("xb") as copied:
            while data := stream.read(65536):
                total += len(data)
                if total > packages.sources.MAX_SOURCE_BYTES + 64 * 1024 * 1024:
                    raise ValueError("source package transport exceeds its byte budget")
                identity.update(data)
                copied.write(data)
        if identity.hexdigest() != expected_sha256:
            raise ValueError("source package transport SHA-256 differs")
        extracted = stage / "sources"
        extracted.mkdir()
        try:
            archive_stream = tarfile.open(snapshot, "r:")
        except tarfile.TarError as error:
            raise ValueError("source package transport is not a valid tar archive") from error
        with archive_stream as stream:
            count, payload = 0, 0
            for entry in stream:
                count += 1
                payload += entry.size
                if count > packages.sources.MAX_FILES or entry.size < 0 or entry.size > packages.sources.MAX_FILE_BYTES or payload > packages.sources.MAX_SOURCE_BYTES:
                    raise ValueError("source package transport exceeds its resource budget")
                target = extracted.joinpath(*packages.sources.source_path(entry.name).parts)
                if entry.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                elif entry.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with stream.extractfile(entry) as data, target.open("xb") as destination:
                        shutil.copyfileobj(data, destination)
                    target.chmod(0o755 if entry.mode & 0o111 else 0o644)
                else:
                    raise ValueError("source package transport contains an unsupported entry")
        summary = native.bounded_json(extracted / "packages.json")
        if (set(summary) != {"format", "revision", "packages", "files"} or
                type(summary["format"]) is not int or summary["format"] != 1 or
                not isinstance(summary["revision"], str) or not re.fullmatch(r"[0-9a-f]{40}", summary["revision"]) or
                expected_revision is not None and summary["revision"] != expected_revision or
                not isinstance(summary["packages"], list) or not 0 < len(summary["packages"]) <= 256):
            raise ValueError("source package transport has an incompatible source inventory")
        native.sources.verify_sources(extracted, summary)
        roots = {}
        for record in summary["packages"]:
            if not isinstance(record, dict) or set(record) != {"path", "package"} or not isinstance(record["package"], dict):
                raise ValueError("source candidate has an invalid package record")
            name = record["package"]["name"]
            relative = packages.sources.source_path(record["path"])
            if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", name) or name in roots:
                raise ValueError("source candidates contain invalid or duplicate package identities")
            root = extracted.joinpath(*relative.parts)
            if not root.is_dir():
                raise ValueError("source candidate root is missing")
            roots[name] = Path(*relative.parts)
        if not roots or len(roots) > 256:
            raise ValueError("source candidate package count exceeds its contract")
        if output.exists() or output.is_symlink():
            raise ValueError("source extraction destination appeared before publication")
        extracted.rename(output)
    return summary, {name: output / relative for name, relative in roots.items()}


def dependency_order(roots: dict, member: str):
    """Order installation of already resolved CMake consumer packages."""
    order, visiting = [], set()

    def visit(name):
        if name in visiting:
            raise ValueError("external package dependency cycle")
        if name in order:
            return
        if name not in roots:
            raise ValueError("external package dependency lacks its declared source candidate")
        visiting.add(name)
        path = roots[name] / "vix.package.toml"
        if path.stat().st_size > 1024 * 1024:
            raise ValueError("external package contract exceeds its byte budget")
        with path.open("rb") as stream:
            contract = tomllib.load(stream)
        requirements = contract.get("packages", [])
        if not isinstance(requirements, list) or len(requirements) > 256:
            raise ValueError("external package requirements exceed their contract")
        for requirement in requirements:
            if not isinstance(requirement, dict) or not isinstance(requirement.get("name"), str):
                raise ValueError("external package requirement has no package identity")
            visit(requirement["name"])
        visiting.remove(name)
        order.append(name)

    visit(member)
    return order


def install_candidates(roots: dict, member: str, prefix: Path, cmake: Path,
                       work: Path, profile: str, jobs: int):
    order = dependency_order(roots, member)
    for name in order:
        build = work / ("build-" + name)
        native.execute([cmake, "-S", roots[name], "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=" + profile.title(),
                        "-DCMAKE_INSTALL_PREFIX=" + str(prefix), "-DCMAKE_PREFIX_PATH=" + str(prefix)], work,
                       work / (name + "-configure.log"), jobs)
        native.execute([cmake, "--build", build, "--config", profile.title(), "--parallel", native.resource_check(jobs)],
                       work, work / (name + "-build.log"), jobs)
        native.execute([cmake, "--install", build, "--config", profile.title()], work,
                       work / (name + "-install.log"), 1)
    return order


def qualify(directory: Path, repository: Path, member: str, cmake: Path, profile: str, jobs: int):
    directory = directory.resolve(strict=True)
    source, _ = native.context(directory)
    metadata = native.bounded_json(directory / "qualification.json")
    cmake = cmake.resolve(strict=True)
    if member not in ("error", "path", "env", "json", "engine", "diagnostics"):
        raise ValueError("source package qualification requires a declared package recipe")
    tool = native.build(directory, "cli::package-source-tool", "release", jobs)["artifacts"]["cli::package-source-tool"]
    work = Path(tempfile.mkdtemp(prefix="external-source-packages-", dir=directory / "evidence"))
    archive = work / "packages.tar"
    prepared = packages.prepare(repository, metadata["revision"], Path(tool), list(PACKAGE_RECIPES), archive)
    extracted = work / "sources"
    _, roots = extract_candidates(archive, prepared["sha256"], extracted, metadata["revision"])
    prefix = work / "installed prefix"
    order = install_candidates(roots, member, prefix, cmake, work, profile, jobs)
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
