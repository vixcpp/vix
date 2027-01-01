#!/usr/bin/env python3
"""Qualify legacy public module aliases from generated native source exports."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import native_qualification as native
import prepare_native_cmake as compatibility


def qualify(directory: Path, member: str, cmake: Path, profile: str, jobs: int, additional=()):
    members = (member, *additional)
    if len(set(members)) != len(members) or any(name not in ("async", "core", "crypto", "io", "log", "requests", "template") for name in members):
        raise ValueError("select a declared external module consumer fixture")
    directory = directory.resolve(strict=True)
    source, _ = native.context(directory)
    cmake = cmake.resolve(strict=True)
    specifications = compatibility.declarations(source)
    by_name = {entry["name"]: key for key, entry in specifications.items()}
    if len(by_name) != len(specifications) or member not in specifications:
        raise ValueError("external compatibility package names must be unique and the member declared")
    tool = native.build(directory, "cli::package-source-tool", "release", jobs)["artifacts"]["cli::package-source-tool"]
    work = Path(tempfile.mkdtemp(prefix="external-module-cmake-", dir=directory / "evidence"))
    prefix = work / "installed prefix"
    external_prefixes = []
    ui_receipt = directory / "evidence/optional-ui-provider.json"
    if ui_receipt.is_file():
        ui = native.bounded_json(ui_receipt)
        provider = Path(ui["prefix"]).resolve(strict=True)
        if ui.get("format") != 1 or not provider.is_relative_to((directory / "evidence").resolve(strict=True)):
            raise ValueError("optional external UI fixture prefix escapes this qualification operation")
        external_prefixes.append(provider)
    selected, visiting, receipts = [], set(), {}

    def install(name):
        if name in selected:
            return
        if name in visiting:
            raise ValueError("external package provider cycle")
        visiting.add(name)
        tree = work / "sources" / name
        receipt = compatibility.prepare(source, Path(tool), name, tree)
        receipts[name] = receipt
        for configuration in receipt["external_packages"]:
            if configuration in by_name:
                install(by_name[configuration])
        build = work / "builds" / name
        native.execute([cmake, "-S", tree, "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=" + profile.title(),
                        "-DCMAKE_INSTALL_PREFIX=" + str(prefix),
                        "-DCMAKE_PREFIX_PATH=" + ";".join(map(str, [prefix, *external_prefixes]))],
                       work, work / (name + "-configure.log"), jobs)
        native.execute([cmake, "--build", build, "--config", profile.title(), "--parallel", native.resource_check(jobs)],
                       work, work / (name + "-build.log"), jobs)
        native.execute([cmake, "--install", build, "--config", profile.title()], work,
                       work / (name + "-install.log"), 1)
        visiting.remove(name)
        selected.append(name)

    for selected_member in members:
        install(selected_member)
    relocated = work / "relocated prefix"
    prefix.rename(relocated)
    (work / "sources").rename(work / "retired source packages")
    # Copy the genuine external fixture before retiring any source preparation
    # location. No source-owner CMake project participates in these builds.
    consumer = work / "independent consumer"
    shutil.copytree(source / "tests/module_cmake_consumer", consumer)
    for selected_member in members:
        spec = specifications[selected_member]
        build = work / ("consumer-build-" + selected_member)
        native.execute([cmake, "-S", consumer, "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=" + profile.title(),
                        "-DVIX_CONSUMER_KIND=" + selected_member, "-DVIX_CONSUMER_PACKAGE=" + spec["name"],
                        "-DVIX_CONSUMER_VERSION=" + spec["version"],
                        "-DCMAKE_PREFIX_PATH=" + ";".join(map(str, [relocated, *external_prefixes]))],
                       work, work / (selected_member + "-consumer-configure.log"), jobs)
        native.execute([cmake, "--build", build, "--config", profile.title(), "--parallel", native.resource_check(jobs)],
                       work, work / (selected_member + "-consumer-build.log"), jobs)
        native.execute([build / ("consumer.exe" if os.name == "nt" else "consumer")], work,
                       work / (selected_member + "-consumer-run.log"), 1)
    for path in relocated.rglob("*.cmake"):
        content = path.read_text(encoding="utf-8")
        if str(prefix) in content or str(work / "sources") in content:
            raise ValueError("external installed metadata retains its source or original prefix")
    native.sources.write_json(work / "results.json", dict(status="PASS", members=members, profile=profile,
        packages=selected, source_revision=native.bounded_json(directory / "qualification.json")["revision"],
        content_inventories={name: receipt["files"] for name, receipt in receipts.items()},
        scope="Actual native-model-generated external CMake source packages, public aliases, transitive providers, upstream notices, installation, relocation and runtime API consumer; no internal CMake build or public publication."))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--member", required=True, action="append")
    parser.add_argument("--cmake", required=True, type=Path)
    parser.add_argument("--profile", choices=("debug", "release"), default="release")
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    options = parser.parse_args()
    qualify(options.directory, options.member[0], options.cmake, options.profile, options.jobs, options.member[1:])


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("native external module qualification: " + str(error), file=sys.stderr)
        raise SystemExit(1)
