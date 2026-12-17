#!/usr/bin/env python3
"""Generate relocatable native SDK usage from the installed CMake exports.

This is a packaging tool. Native consumers read the resulting JSON directly;
they do not run CMake.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shlex
import subprocess
import tempfile


# `integrated` records official SDK Domain membership, not production or
# multiplatform qualification. CMake identifiers retain their legacy spelling.
COMPONENTS = (
    ("Standard", "Standard", "vix::vix_standard", "stable"),
    ("Files", "Files", "vix::vix_files", "stable"),
    ("Process", "Process", "vix::vix_process", "stable"),
    ("Network", "Network", "vix::vix_network", "stable"),
    ("Concurrency", "Concurrency", "vix::vix_concurrency", "stable"),
    ("TLS", "TLSExperimental", "vix::tls_experimental", "integrated"),
    ("HTTP", "HTTPExperimental", "vix::http_experimental", "integrated"),
    ("HTTPS", "HTTPSTLSExperimental", "vix::http_tls_experimental", "integrated"),
)
EXTERNAL = {"Threads::Threads", "OpenSSL::SSL", "OpenSSL::Crypto"}


def classify_link_requirement(token: str, components: dict[str, str],
                              system_name: str) -> tuple[str, str]:
    if token in components:
        return "requires", components[token]
    if token == "Threads::Threads" or (system_name == "Windows" and token in {"ws2_32", "crypt32"}):
        return "system", token
    if token in {"OpenSSL::SSL", "OpenSSL::Crypto"}:
        return "managed", token
    raise ValueError(f"unknown installed SDK link requirement: {token}")


def cache_value(path: Path, name: str) -> str:
    match = re.search(r"^" + re.escape(name) + r":[^=]*=(.*)$", path.read_text(), re.M)
    return match.group(1) if match else ""


def compiler_value(build: Path, name: str) -> str:
    files = sorted((build / "CMakeFiles").glob("*/CMakeCXXCompiler.cmake"))
    if not files:
        raise ValueError("SDK build has no C++ compiler identity")
    match = re.search(r'^set\(' + re.escape(name) + r' "([^"]*)"\)', files[-1].read_text(), re.M)
    return match.group(1) if match else ""


def standard_library_identity(cache: Path, build: Path) -> tuple[str, str]:
    """Record the selected C++ library and its ABI where the latter applies."""
    compiler_id = compiler_value(build, "CMAKE_CXX_COMPILER_ID")
    if compiler_id == "MSVC":
        return "msvc", "not-applicable"
    compiler = cache_value(cache, "CMAKE_CXX_COMPILER")
    build_type = cache_value(cache, "CMAKE_BUILD_TYPE").upper()
    flags = cache_value(cache, "CMAKE_CXX_FLAGS")
    if build_type:
        flags += " " + cache_value(cache, f"CMAKE_CXX_FLAGS_{build_type}")
    if not compiler:
        raise ValueError("SDK build has no C++ compiler command")
    command = [compiler, *shlex.split(cache_value(cache, "CMAKE_CXX_COMPILER_ARG1")),
               *shlex.split(flags), "-dM", "-E", "-x", "c++", "-"]
    probe = subprocess.run(command, input="#include <string>\n", text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env={**os.environ, "LC_ALL": "C"}, check=False)
    if probe.returncode != 0:
        raise ValueError(f"SDK libstdc++ ABI probe failed: {probe.stderr.strip()}")
    if re.search(r"^#define __GLIBCXX__ ", probe.stdout, re.M):
        match = re.search(r"^#define _GLIBCXX_USE_CXX11_ABI ([01])$", probe.stdout, re.M)
        if not match:
            raise ValueError("SDK libstdc++ dual ABI could not be identified")
        return "libstdc++", match.group(1)
    if re.search(r"^#define _LIBCPP_VERSION ", probe.stdout, re.M):
        return "libc++", "not-applicable"
    raise ValueError("native SDK C++ standard library could not be identified")


def relative(prefix: Path, raw: str) -> str:
    path = Path(raw).resolve(strict=True)
    try:
        return path.relative_to(prefix).as_posix()
    except ValueError as error:
        raise ValueError(f"SDK export escaped the selected prefix: {path}") from error


def split_property(raw: str):
    return [item for item in raw.split(";") if item]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prefix", type=Path, required=True)
    parser.add_argument("--sdk-build", type=Path, required=True)
    parser.add_argument("--distribution", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    prefix = args.prefix.resolve(strict=True)
    build = args.sdk_build.resolve(strict=True)
    cache = build / "CMakeCache.txt"
    if not cache.is_file():
        raise ValueError("SDK build cache is missing")
    if not re.fullmatch(r"[0-9a-f]{40}", args.distribution):
        raise ValueError("distribution identity must be the canonical 40-digit revision")
    installed_config = next((candidate for candidate in (
        prefix / "lib/cmake/Vix/VixConfig.cmake",
        prefix / "lib64/cmake/Vix/VixConfig.cmake") if candidate.is_file()), None)
    if installed_config is None:
        raise ValueError("installed Vix CMake export is missing")

    available = []
    for entry in COMPONENTS:
        name = entry[0]
        export = {"TLS": "VixTlsTargets.cmake", "HTTP": "VixHttpTargets.cmake",
                  "HTTPS": "VixHttpTlsTargets.cmake"}.get(name)
        if export is None or (installed_config.parent / export).is_file():
            available.append(entry)
    required = [entry[1] for entry in available]
    targets = [(entry[0], entry[2]) for entry in available]
    if any(entry[0] == "TLS" for entry in available):
        targets += [("@OpenSSLSSL", "OpenSSL::SSL"),
                    ("@OpenSSLCrypto", "OpenSSL::Crypto")]
    targets.append(("@Threads", "Threads::Threads"))
    source = Path(__file__).with_name("native-sdk-probe")
    with tempfile.TemporaryDirectory(prefix="vix-sdk-usage-") as temporary:
        temporary_path = Path(temporary)
        properties = temporary_path / "properties.tsv"
        command = ["cmake", "-S", str(source), "-B", str(temporary_path / "build"),
                   "-DCMAKE_PREFIX_PATH=" + str(prefix),
                   "-DOPENSSL_ROOT_DIR=" + str(prefix),
                   "-DVIX_USAGE_OUTPUT=" + str(properties),
                   "-DVIX_USAGE_COMPONENTS=" + ";".join(required),
                   "-DVIX_USAGE_TARGETS=" + ";".join("|".join(item) for item in targets)]
        subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        rows = {}
        for line in properties.read_text().splitlines():
            parts = line.split("\t")
            if len(parts) != 9 or any("\t" in part for part in parts):
                raise ValueError("malformed SDK export property record")
            rows[parts[0]] = parts

    threads = rows["@Threads"]
    if any(threads[index] for index in (4, 5, 6, 7, 8)):
        raise ValueError("installed Threads::Threads has usage flags that the native SDK format cannot represent")

    names = {entry[2]: entry[0] for entry in available}
    system_name = cache_value(cache, "CMAKE_SYSTEM_NAME") or platform.system()
    components = {}
    for name, cmake_component, target, status in available:
        row = rows[name]
        kind = {"INTERFACE_LIBRARY": "interface", "STATIC_LIBRARY": "static",
                "SHARED_LIBRARY": "shared"}.get(row[2])
        if kind is None:
            raise ValueError(f"unsupported installed SDK target kind: {name}: {row[2]}")
        library = relative(prefix, row[3]) if row[3] else None
        if kind != "interface" and not library:
            raise ValueError(f"installed SDK library is missing: {name}")
        includes = [relative(prefix, path) for path in split_property(row[4])]
        if any("$<" in item for index in (5, 6, 8)
               for item in split_property(row[index])):
            raise ValueError(f"unsupported generator expression in SDK usage: {name}")
        dependencies, system, managed = [], [], []
        for raw in split_property(row[7]):
            token = raw.removeprefix("$<LINK_ONLY:").removesuffix(">") if raw.startswith("$<LINK_ONLY:") else raw
            try:
                category, requirement = classify_link_requirement(token, names, system_name)
            except ValueError as error:
                raise ValueError(f"unknown installed SDK link requirement: {name}: {raw}") from error
            {"requires": dependencies, "system": system, "managed": managed}[category].append(requirement)
        components[name] = {
            "status": status, "cmake_component": cmake_component,
            "cmake_target": target, "kind": kind, "includes": includes,
            "library": library,
            "library_sha256": hashlib.sha256((prefix / library).read_bytes()).hexdigest() if library else None,
            "definitions": split_property(row[5]), "compile_options": split_property(row[6]),
            "requires": dependencies, "system": system, "managed": managed,
            "link_options": split_property(row[8]),
        }
    managed = {}
    for name, _target in (("@OpenSSLSSL", "OpenSSL::SSL"),
                          ("@OpenSSLCrypto", "OpenSSL::Crypto")):
        if name not in rows:
            continue
        location = rows[name][3]
        if not location:
            raise ValueError(f"managed dependency has no artifact: {name}")
        path = relative(prefix, location)
        runtime_identity = None
        if system_name == "Linux" and Path(path).suffix != ".a":
            dynamic = subprocess.run(["readelf", "-d", str(prefix / path)],
                                     text=True, capture_output=True, check=True).stdout
            sonames = re.findall(r"\(SONAME\).*?\[(.*?)\]", dynamic)
            if len(sonames) != 1 or not sonames[0] or Path(sonames[0]).name != sonames[0]:
                raise ValueError(f"managed dependency has no safe ELF SONAME: {name}")
            runtime_identity = sonames[0]
        managed[_target] = {"library": path,
                            "sha256": hashlib.sha256((prefix / path).read_bytes()).hexdigest(),
                            "runtime": path if Path(path).suffix != ".a" else None,
                            "runtime_identity": runtime_identity}
    standard_library, library_abi = standard_library_identity(cache, build)
    architecture = (cache_value(cache, "CMAKE_SYSTEM_PROCESSOR") or platform.machine()).lower()
    architecture = {"amd64": "x86_64", "arm64": "aarch64"}.get(architecture, architecture)
    metadata = {
        "format": 2, "distribution": args.distribution,
        "platform": system_name,
        "architecture": architecture,
        "compiler_id": compiler_value(build, "CMAKE_CXX_COMPILER_ID"),
        "compiler_version": compiler_value(build, "CMAKE_CXX_COMPILER_VERSION"),
        "compiler_target": compiler_value(build, "CMAKE_CXX_COMPILER_TARGET"),
        "binary_abi": compiler_value(build, "CMAKE_CXX_COMPILER_ABI"),
        "library_architecture": compiler_value(build, "CMAKE_CXX_LIBRARY_ARCHITECTURE"),
        "cxx_standard_library": standard_library,
        "libstdcxx_abi": library_abi,
        "components": components, "managed": managed,
    }
    output = args.output.resolve()
    if args.verify:
        if json.loads(output.read_text()) != metadata:
            raise ValueError("native SDK metadata differs from installed CMake exports")
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    temporary.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")
    temporary.replace(output)


if __name__ == "__main__":
    main()
