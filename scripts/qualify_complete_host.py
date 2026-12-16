#!/usr/bin/env python3
"""Qualify a complete archive on a fresh native runner after relocation."""

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import tempfile
import zipfile

from build_complete_host import (is_windows_crt_apiset, is_windows_vc_runtime,
                                 linux_runtime, native_host)
from write_complete_candidate import inventory


def extract(archive: Path, destination: Path) -> None:
    destination.mkdir()
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as source:
            members = source.infolist()
            for member in members:
                path = PurePosixPath(member.filename)
                if path.is_absolute() or ".." in path.parts or ":" in member.filename:
                    raise ValueError("unsafe ZIP archive path")
                if ((member.external_attr >> 16) & 0o170000) == 0o120000:
                    raise ValueError("ZIP symbolic links are unsupported")
            source.extractall(destination)
    else:
        with tarfile.open(archive, "r:gz") as source:
            for member in source:
                path = PurePosixPath(member.name)
                if path.is_absolute() or ".." in path.parts or not (member.isfile() or member.isdir()):
                    raise ValueError("unsafe tar archive entry")
            source.extractall(destination)


def execute(arguments: list[str], cwd: Path, environment: dict[str, str],
            expected_status: int = 0) -> str:
    result = subprocess.run(arguments, cwd=cwd, env=environment, text=True,
                            capture_output=True, timeout=180)
    if result.returncode != expected_status:
        raise RuntimeError(f"command status {result.returncode}: {arguments}: {result.stdout} {result.stderr}")
    return result.stdout + result.stderr


def verify_windows_runtime(executable: Path) -> None:
    """Check the archive's PE dependency closure without using runner VC DLLs."""
    packaged = executable.parent
    system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    pending = [executable, *packaged.glob("*.dll")]
    seen = set()
    while pending:
        binary = pending.pop()
        if binary.name.casefold() in seen:
            continue
        seen.add(binary.name.casefold())
        output = subprocess.check_output(["dumpbin", "/dependents", str(binary)], text=True)
        for name in re.findall(r"^\s*([^\s]+\.dll)\s*$", output, re.I | re.M):
            if is_windows_crt_apiset(name):
                continue
            included = packaged / name
            if included.is_file():
                pending.append(included)
            elif is_windows_vc_runtime(name) or name.casefold() == "libz.dll":
                raise ValueError(f"required Windows runtime DLL is absent from the archive: {name}")
            elif not (system / name).is_file():
                raise ValueError(f"Windows runtime dependency is unresolved: {name}")


def verify_macos_runtime(executable: Path, prefix: Path) -> None:
    """Require every non-system Mach-O dependency to resolve in the archive."""
    libraries = prefix / "lib"
    pending = [executable, *libraries.glob("*.dylib")]
    seen = set()
    while pending:
        binary = pending.pop()
        if binary in seen:
            continue
        seen.add(binary)
        output = subprocess.check_output(["otool", "-L", str(binary)], text=True)
        for index, line in enumerate(output.splitlines()[1:]):
            name = line.strip().split(" (", 1)[0]
            # The first otool entry of a dylib is its install name. An SDK
            # compatibility alias can carry the versioned library's ID.
            if binary.suffix == ".dylib" and index == 0:
                continue
            if not name or name.startswith(("/usr/lib/", "/System/Library/")):
                continue
            expected_prefix = ("@executable_path/../lib/" if binary == executable
                               else "@loader_path/")
            if not name.startswith(expected_prefix) or "/" in name[len(expected_prefix):]:
                raise ValueError(f"unrelocated macOS runtime dependency: {name}")
            dependency = libraries / name[len(expected_prefix):]
            if not dependency.is_file():
                raise ValueError(f"macOS runtime dependency is absent from the archive: {name}")
            pending.append(dependency)


def qualify(prefix: Path, host: dict, version: str, source_root: Path) -> None:
    executable = prefix / "bin" / host["executable"]
    if not executable.is_file():
        raise ValueError("the packaged CLI is missing")
    if host["host"].endswith("-linux-gnu"):
        for library in linux_runtime(executable):
            if not library.resolve().is_relative_to((prefix / "lib").resolve()):
                raise ValueError(f"runtime library escaped the complete archive: {library}")
    elif host["host"].endswith("-macos"):
        verify_macos_runtime(executable, prefix)
    elif host["host"].endswith("-windows-msvc"):
        verify_windows_runtime(executable)
    with tempfile.TemporaryDirectory(prefix="vix-complete-workflow-") as temporary:
        # macOS exposes /var through a /private/var symlink. Project creation
        # deliberately rejects linked ancestor directories, so use the real
        # temporary path when exercising the packaged CLI.
        work = Path(temporary).resolve()
        environment = dict(os.environ)
        environment["HOME"] = str(work / "home")
        environment["XDG_DATA_HOME"] = str(work / "data")
        environment.pop("VIX_INSTALL_RECEIPT", None)
        environment.pop("VIX_SELECTED_SDK_PREFIX", None)
        environment.pop("LD_LIBRARY_PATH", None)
        environment.pop("DYLD_LIBRARY_PATH", None)
        if os.name == "nt":
            environment["PATH"] = str(prefix / "bin") + os.pathsep + environment.get("PATH", "")
        if execute([str(executable), "--version"], work, environment).strip() != "vix " + version:
            raise ValueError("packaged CLI version differs")
        help_text = execute([str(executable), "help"], work, environment)
        for command in ("new", "init", "build", "run", "test", "fmt", "dev", "add",
                        "remove", "update", "install", "publish", "plugin", "upgrade"):
            if command not in help_text:
                raise ValueError(f"packaged CLI command is missing: {command}")
        if "Upgrade Vix (experimental)" not in help_text:
            raise ValueError("experimental upgrade maturity is not visible")
        upgrade = execute([str(executable), "upgrade"], work, environment, expected_status=1)
        if "experimental" not in upgrade or "not managed" not in upgrade:
            raise ValueError("manual distribution upgrade did not reject safely")
        source = work / "main.cpp"
        source.write_text('#include <vix/Print.hpp>\nint main() { vix::print("Vix archive consumer"); }\n')
        output = execute([str(executable), "run", str(source)], work, environment)
        if "Vix archive consumer" not in output:
            raise ValueError("standalone archive consumer did not execute")
        project = work / "native-project"
        execute([str(executable), "new", str(project)], work, environment)
        execute([str(executable), "build"], project, environment)
        execute([str(executable), "run"], project, environment)
        execute([str(executable), "test", "--list"], project, environment)
        initialized = work / "initialized-project"
        initialized.mkdir()
        execute([str(executable), "init"], initialized, environment)
        if not (initialized / "vix.toml").is_file():
            raise ValueError("archive-based project initialization did not create a manifest")
        cmake_build = work / "cmake build"
        execute(["cmake", "-S", str(source_root / "tests/distribution_archive_consumer"),
                 "-B", str(cmake_build), "-G", "Ninja",
                 "-DCMAKE_BUILD_TYPE=Release",
                 "-DCMAKE_PREFIX_PATH=" + str(prefix), "-DOPENSSL_ROOT_DIR=" + str(prefix)],
                work, environment)
        execute(["cmake", "--build", str(cmake_build), "--parallel", "2"], work, environment)
        consumer = cmake_build / ("vix_distribution_archive_consumer.exe" if os.name == "nt"
                                   else "vix_distribution_archive_consumer")
        consumer_environment = dict(environment)
        consumer_environment["PATH"] = str(prefix / "bin") + os.pathsep + environment.get("PATH", "")
        execute([str(consumer)], work, consumer_environment)
        for fixture, binary in (("sdk_http_consumer", "vix_http_installed_consumer"),
                                ("sdk_tls_consumer", "vix_tls_package_consumer"),
                                ("sdk_http_tls_consumer", "vix_https_installed_consumer")):
            build = work / (fixture + " build")
            execute(["cmake", "-S", str(source_root / "tests" / fixture),
                     "-B", str(build), "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
                     "-DCMAKE_PREFIX_PATH=" + str(prefix),
                     "-DOPENSSL_ROOT_DIR=" + str(prefix)], work, environment)
            execute(["cmake", "--build", str(build), "--parallel", "2"], work, environment)
            program = build / (binary + (".exe" if os.name == "nt" else ""))
            execute([str(program)], work, consumer_environment)
        if host["host"].endswith("-linux-gnu"):
            # Exercise the packaged CLI and SDK together. The CMake consumers
            # above do not publish the CLI-managed OpenSSL runtime directory.
            subprocess.run(
                ["python3", str(source_root / "modules/cli/tests/NativeStandaloneSdkWorkflowTest.py"),
                 "--cli", str(executable), "--sdk", str(prefix),
                 "--artifacts", str(work / "standalone-sdk-qualification")],
                cwd=work, env=environment, timeout=1200, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--definitions", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    args = parser.parse_args()
    definitions = json.loads(args.definitions.read_text())
    metadata = json.loads((args.candidate / "candidate.json").read_text())
    host = next((entry for entry in definitions["hosts"] if entry["host"] == metadata["host"]), None)
    if host is None or native_host() != host["host"]:
        raise ValueError("candidate does not match the native qualification runner")
    archive = args.candidate / metadata["file"]
    measured = inventory(archive, host["host"], metadata["version"],
                         metadata["source_sha"], host["executable"], definitions["target_sdks"])
    if measured != metadata:
        raise ValueError("candidate inventory differs from the exact archive bytes")
    with tempfile.TemporaryDirectory(prefix="vix-complete-extracted-") as temporary:
        first = Path(temporary) / "extracted"
        relocated = Path(temporary) / "relocated Vix with spaces"
        extract(archive, first)
        source_root = args.source_root.resolve()
        qualify(first, host, metadata["version"], source_root)
        shutil.move(first, relocated)
        qualify(relocated, host, metadata["version"], source_root)


if __name__ == "__main__":
    main()
