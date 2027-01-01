#!/usr/bin/env python3
"""Qualify external consumers of an already published native SDK payload.

CMake is used only for independent consumer fixtures. SDK construction and its
inventory remain owned by Engine and the existing native release preparation.
"""

import argparse
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from native_sdk_payload import MAX_METADATA, PROVENANCE, copy_native_sdk_payload, unique_object
from native_qualification import resource_check


def bounded_json(path):
    with path.open("rb") as stream:
        data = stream.read(MAX_METADATA + 1)
    if len(data) > MAX_METADATA:
        raise ValueError("SDK consumer metadata exceeds its byte budget")
    return json.loads(data, object_pairs_hook=unique_object)


def qualify(prefix: Path, source: Path, cmake: Path, network: bool, configuration: str,
            cmake_arguments: list[str], runner: list[str], output: Path) -> None:
    prefix, source, cmake = (path.resolve(strict=True) for path in (prefix, source, cmake))
    origin = bounded_json(prefix / PROVENANCE)
    if output.exists() or output.is_symlink() or output.resolve().is_relative_to(prefix):
        raise ValueError("SDK consumer evidence requires a new directory outside the input prefix")
    output.mkdir(parents=True)
    installed = output / "installed SDK Ω"
    files = copy_native_sdk_payload(prefix, installed, origin["distribution"], origin["version"])
    usage = bounded_json(installed / "share/vix/native-sdk-usage.json")
    if usage.get("format") != 3 or ("Network" in usage["components"]) != network:
        raise ValueError("SDK consumer expected a different native component inventory")
    architecture = platform.machine().lower()
    architecture = {"amd64": "x86_64", "x64": "x86_64", "arm64": "aarch64", "i386": "i686", "i686": "i686"}.get(architecture, architecture)
    host = usage.get("platform") == platform.system() and usage.get("architecture") == architecture
    if not host and not runner:
        raise ValueError("target SDK runtime qualification requires an explicit compatible host runner")
    required = ["vix::vix_standard", "vix::vix_concurrency", "vix::vix_files", "vix::vix_process"]
    if network:
        required.append("vix::vix_network")
    targets = (installed / "lib/cmake/Vix/VixTargets.cmake").read_text()
    if any(target not in targets for target in required) or (not network and "vix::vix_network" in targets):
        raise ValueError("SDK compatibility targets differ from the expected component set")
    forbidden = ["vix::vix_fs", "vix::vix_db", "vix::vix_orm", "vix::vix_p2p", "vix::vix_websocket",
                 "vix::process", "vix::db", "vix::orm", "vix::p2p", "vix::websocket", "vix::engine", "vix::diagnostics"]
    if any(target in targets for target in forbidden):
        raise ValueError("SDK exposes an unrelated historical or independently packaged target")
    private = ("vix/fs", "vix/db", "vix/orm", "vix/p2p", "vix/websocket", "vix/engine", "vix/diagnostics",
               "vix/process/Command.hpp", "vix/files/detail", "vix/process/detail", "vix/network/detail",
               "vix/tls/OpenSslDriver.hpp", "vix/tls/PrivateChannel.hpp")
    if any((installed / "include" / name).exists() for name in private):
        raise ValueError("SDK exposes implementation-only headers")
    if any(path.name.endswith(("Engine.hpp", "CoroutineTask.hpp")) or re.match(r"phase.*_test\.hpp$", path.name)
           for path in (installed / "include").rglob("*")):
        raise ValueError("SDK exposes private engine or qualification headers")
    for name in ("Args.hpp", "Print.hpp", "Input.hpp") if host else ("Args.hpp",):
        if not (installed / "include/vix" / name).is_file():
            raise ValueError("SDK is missing a required public Standard header: " + name)
    environment = dict(os.environ, CMAKE_BUILD_PARALLEL_LEVEL="1")
    if os.name == "nt":
        # A single-configuration consumer lets CMake apply the ordinary CRT
        # default for that profile. Explicit user generator/runtime choices
        # remain authoritative and the SDK validates their compatibility.
        environment.setdefault("CMAKE_GENERATOR", "NMake Makefiles")
    results = []

    def run(label, arguments, expected=None):
        resource_check(1)
        log = output / (label + ".log")
        with log.open("wb") as stream:
            result = subprocess.run(list(map(str, arguments)), env=environment, stdout=stream,
                                    stderr=subprocess.STDOUT, timeout=180, check=False)
        with log.open("rb") as stream:
            stream.seek(max(0, log.stat().st_size - 1024 * 1024))
            text = stream.read().decode("utf-8", errors="replace")
        if expected is not None:
            if result.returncode == 0 or expected not in text:
                raise ValueError("SDK consumer did not reject the expected incompatibility: " + str(log))
        elif result.returncode != 0:
            raise ValueError("SDK consumer failed: " + str(log) + "\n" + text[-8192:])
        results.append(dict(name=label, status="PASS", expected_rejection=expected))

    def consumer(fixture, label, current, executable=None, extra=None, expected=None):
        build = output / label
        arguments = [cmake, "-S", source / "tests" / fixture, "-B", build,
                     "-DCMAKE_BUILD_TYPE=" + configuration, "-DCMAKE_PREFIX_PATH=" + str(current),
                     *cmake_arguments, *(extra or [])]
        run(label + "-configure", arguments, expected)
        if expected is not None:
            return
        run(label + "-build", [cmake, "--build", build, "--config", configuration, "--parallel", "1"])
        if executable is not None:
            suffix = ".exe" if usage.get("platform") == "Windows" else ""
            candidates = [build / (executable + suffix), build / configuration / (executable + suffix)]
            program = next((path for path in candidates if path.is_file()), None)
            if program is None:
                raise ValueError("SDK consumer executable was not produced: " + label)
            run(label + "-run", [*runner, program])

    if host:
        consumer("sdk_print_consumer", "print-installed", installed, "vix_sdk_print_consumer")
    relocated = output / "relocated SDK Ω"
    installed.rename(relocated)
    for path in (relocated / "lib/cmake").rglob("*.cmake"):
        data = path.read_text()
        if str(installed) in data or str(source) in data:
            raise ValueError("SDK compatibility metadata contains a producer path: " + str(path))
    if host:
        consumer("sdk_print_consumer", "print-relocated", relocated, "vix_sdk_print_consumer")
    consumer("sdk_consumer" if network else "sdk_consumer_no_network", "canonical", relocated,
             "vix_sdk_consumer" if network else "vix_sdk_files_process_consumer",
             ["-DVIX_BUILD_CANONICAL_ARCHITECTURE=OFF", "-DVIX_SDK_PROFILE=all"])
    if not network:
        consumer("sdk_consumer_network_required", "required-network", relocated, expected="Network")
    if "HTTP" in usage["components"]:
        consumer("sdk_http_consumer", "http-only", relocated, "vix_http_installed_consumer",
                 ["-DCMAKE_DISABLE_FIND_PACKAGE_OpenSSL=TRUE"])
    if "TLS" in usage["components"]:
        consumer("sdk_tls_consumer", "tls", relocated, "vix_tls_package_consumer")
        consumer("sdk_tls_disabled_consumer", "unrequested-tls", relocated, "vix_tls_disabled_package_consumer",
                 ["-DCMAKE_DISABLE_FIND_PACKAGE_OpenSSL=TRUE"])
    if "HTTPS" in usage["components"]:
        consumer("sdk_http_tls_consumer", "https", relocated, "vix_https_installed_consumer")
    (output / "results.json").write_text(json.dumps(dict(status="PASS", source_revision=origin["distribution"],
        sdk_version=origin["version"], verified_files=len(files), results=results,
        scope="Actual external SDK consumer builds and executions with native publication evidence; no internal CMake build."), indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True, type=Path)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--cmake", required=True, type=Path)
    parser.add_argument("--network", choices=("present", "absent"), required=True)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    parser.add_argument("--cmake-argument", action="append", default=[])
    parser.add_argument("--runner-json", default="[]")
    parser.add_argument("--output", required=True, type=Path)
    options = parser.parse_args()
    runner = json.loads(options.runner_json)
    if not isinstance(runner, list) or len(runner) > 64 or any(not isinstance(value, str) or "\0" in value for value in runner):
        raise ValueError("SDK consumer runner must be a bounded literal argument array")
    qualify(options.prefix, options.source, options.cmake, options.network == "present", options.configuration,
            options.cmake_argument, runner, options.output)
    print("Native SDK external consumers and relocation PASS")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("native SDK consumer: " + str(error), file=sys.stderr)
        raise SystemExit(1)
