#!/usr/bin/env python3
"""Assemble one native Vix candidate from installed, qualified components.

Run on the native host. The script does not sign or publish an archive.
"""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import tomllib
import zipfile

from native_sdk_payload import (copy_native_sdk_payload, file_digest,
                                MAX_METADATA, MAX_PAYLOAD, unique_object,
                                validate_official_sdk_api_path)
from prepare_bootstrap_sources import source_path
from write_complete_candidate import archive_members, inventory


def run(*arguments: str) -> str:
    return subprocess.check_output(arguments, text=True, stderr=subprocess.STDOUT)


def native_host() -> str:
    architecture = platform.machine().lower()
    architecture = {"amd64": "x86_64", "arm64": "aarch64"}.get(architecture, architecture)
    system = platform.system()
    if system == "Linux":
        if not hasattr(os, "confstr") or not os.confstr("CS_GNU_LIBC_VERSION"):
            raise ValueError("native release host is not GNU/glibc Linux")
        return f"{architecture}-linux-gnu"
    if system == "Windows":
        return f"{architecture}-windows-msvc"
    if system == "Darwin":
        return f"{architecture}-macos"
    raise ValueError(f"unsupported native release host: {system} {architecture}")


def read_sdk_usage(prefix: Path) -> dict:
    with (prefix / "share/vix/native-sdk-usage.json").open("rb") as stream:
        data = stream.read(MAX_METADATA + 1)
    if len(data) > MAX_METADATA:
        raise ValueError("SDK usage metadata exceeds its preparation budget")
    usage = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object)
    if not isinstance(usage, dict) or type(usage.get("format")) is not int or usage["format"] not in (2, 3):
        raise ValueError("unsupported installed native SDK metadata format")
    return usage


def validate_host_sdk(usage: dict, host: str) -> None:
    for suffix, platform_name, abi in (("-linux-gnu", "Linux", "ELF"),
                                       ("-windows-msvc", "Windows", "MSVC"),
                                       ("-macos", "Darwin", "Mach-O")):
        if host.endswith(suffix):
            if (usage.get("platform") != platform_name or usage.get("binary_abi") != abi or
                    usage.get("architecture") != host.removesuffix(suffix)):
                raise ValueError("observed SDK target facts differ from the distribution host")
            return
    raise ValueError("unsupported native distribution host identity")


def linux_runtime(cli: Path) -> list[Path]:
    system = re.compile(r"^(?:libc|libm|libpthread|libdl|librt|libresolv|ld-linux|linux-vdso)\b")
    dependencies = []
    for line in run("ldd", str(cli)).splitlines():
        if "not found" in line:
            raise ValueError(f"unresolved CLI runtime dependency: {line.strip()}")
        match = re.match(r"\s*(\S+)\s+=>\s+(/.+?)\s+\(0x[0-9a-fA-F]+\)", line)
        if match and not system.match(match[1]):
            dependencies.append(Path(match[2]))
    return sorted(set(dependencies))


def mac_dependencies(binary: Path, sdk: Path, fmt_prefix: Path | None) -> dict[str, Path]:
    dependencies = {}
    for index, line in enumerate(run("otool", "-L", str(binary)).splitlines()[1:]):
        name = line.strip().split(" (", 1)[0]
        # A dylib's first otool entry is its install name. A compatibility
        # alias can have a different filename from the versioned install name.
        if binary.suffix == ".dylib" and index == 0:
            continue
        if not name or name.startswith(("/usr/lib/", "/System/Library/")):
            continue
        if name.startswith(("@rpath/", "@loader_path/", "@executable_path/")):
            candidate = sdk / "lib" / Path(name).name
        else:
            candidate = Path(name)
        approved_sdk = candidate.resolve().is_relative_to(sdk.resolve()) if candidate.is_file() else False
        approved_fmt = (fmt_prefix is not None and candidate.is_file() and
                        candidate.resolve().is_relative_to(fmt_prefix.resolve()) and
                        re.fullmatch(r"libfmt(?:\.\d+)*\.dylib", candidate.name) is not None)
        if not (approved_sdk or approved_fmt):
            raise ValueError(f"unapproved macOS runtime dependency: {name}")
        dependencies[name] = candidate
    return dependencies


def is_windows_crt_apiset(name: str) -> bool:
    return re.fullmatch(r"api-ms-win-crt-[a-z0-9-]+-l\d+-\d+-\d+\.dll", name, re.I) is not None


def is_windows_vc_runtime(name: str) -> bool:
    return re.fullmatch(r"(?:msvcp|vcruntime|concrt|vcomp)\d+(?:_\d+)?\.dll", name, re.I) is not None


def windows_runtime_layout(sdk: Path) -> tuple[str, str]:
    usage = read_sdk_usage(sdk)
    if usage.get("platform") != "Windows" or usage.get("binary_abi") != "MSVC":
        raise ValueError("Windows runtime inputs require an observed Windows/MSVC SDK")
    layouts = {"x86_64": ("x64", "x64-windows"),
               "aarch64": ("arm64", "arm64-windows")}
    architecture = usage.get("architecture")
    layout = layouts.get(architecture) if isinstance(architecture, str) else None
    if layout is None:
        raise ValueError("unsupported Windows distribution runtime architecture")
    return layout


def msvc_redist_file(name: str, architecture: str) -> Path:
    if architecture not in ("x64", "arm64"):
        raise ValueError("unsupported MSVC redistributable architecture")
    root = os.environ.get("VCToolsRedistDir")
    if not root:
        raise ValueError("MSVC redistributable directory is unavailable")
    matches = [file for directory in (Path(root) / architecture).glob("Microsoft.VC*.CRT")
               for file in directory.iterdir() if file.name.casefold() == name.casefold()]
    if len(matches) != 1:
        raise ValueError(f"MSVC redistributable file is missing or ambiguous: {name}")
    return matches[0]


def windows_runtime(cli: Path, sdk: Path) -> list[Path]:
    architecture, triplet = windows_runtime_layout(sdk)
    dependencies = []
    system = os.environ.get("SystemRoot")
    if not system:
        raise ValueError("Windows system directory is unavailable in the preparation environment")
    system_root = Path(system) / "System32"
    search = [cli.parent, sdk / "bin"]
    vcpkg = os.environ.get("VCPKG_ROOT")
    if vcpkg:
        search += [Path(vcpkg) / "installed" / triplet / "bin"]
    pending = [cli]
    seen = set()
    while pending:
        binary = pending.pop()
        if binary.resolve() in seen:
            continue
        seen.add(binary.resolve())
        output = run("dumpbin", "/dependents", str(binary))
        for name in re.findall(r"^\s*([^\s]+\.dll)\s*$", output, re.I | re.M):
            # UCRT API-set names are loader contracts on Windows 10+, not
            # physical System32 files. Keep this exception CRT-specific.
            if is_windows_crt_apiset(name):
                continue
            if is_windows_vc_runtime(name):
                match = msvc_redist_file(name, architecture)
            elif (system_root / name).is_file():
                continue
            else:
                match = next((directory / name for directory in search if (directory / name).is_file()), None)
                if match is None:
                    raise ValueError(f"unresolved Windows CLI runtime dependency: {name}")
            dependencies.append(match)
            pending.append(match)
    return sorted(set(dependencies))


def runtime_licenses(libraries: list[Path], openssl_license: Path, sdk: Path) -> list[Path]:
    if not openssl_license.is_file():
        raise ValueError("the bundled OpenSSL license is missing")
    notices = [openssl_license]
    if platform.system() == "Linux":
        for library in libraries:
            resolved = library.resolve()
            if resolved.is_relative_to(sdk):
                continue
            try:
                owner = run("dpkg-query", "-S", str(resolved)).splitlines()[0].split(": ", 1)[0]
            except (subprocess.CalledProcessError, IndexError) as error:
                raise ValueError(f"cannot identify runtime license owner: {library}") from error
            package = owner.split(":", 1)[0]
            notice = Path("/usr/share/doc") / package / "copyright"
            if not notice.is_file():
                raise ValueError(f"runtime license notice is missing: {package}")
            notices.append(notice)
    elif platform.system() == "Windows":
        architecture, triplet = windows_runtime_layout(sdk)
        vcpkg = os.environ.get("VCPKG_ROOT")
        for library in libraries:
            if is_windows_vc_runtime(library.name):
                if library != msvc_redist_file(library.name, architecture):
                    raise ValueError(f"MSVC runtime is not from the redistributable directory: {library}")
                notices.append(Path(__file__).resolve().parent.parent /
                               "cmake/licenses/msvc-runtime-redistribution.txt")
            elif library.name.casefold() == "libz.dll" and vcpkg:
                original = Path(vcpkg) / "installed" / triplet / "bin/libz.dll"
                if not original.is_file() or library.read_bytes() != original.read_bytes():
                    raise ValueError("Windows zlib runtime differs from the qualified vcpkg binary")
                notice = Path(vcpkg) / "installed" / triplet / "share/zlib/copyright"
                if not notice.is_file():
                    raise ValueError("zlib runtime license is missing")
                notices.append(notice)
            else:
                raise ValueError(f"Windows runtime library has no approved license source: {library}")
    return sorted(set(notices))


def openssl_libraries(sdk: Path) -> list[Path]:
    if platform.system() == "Linux":
        names = ("libssl.so", "libcrypto.so")
    elif platform.system() == "Darwin":
        names = ("libssl.dylib", "libssl.3.dylib", "libcrypto.dylib", "libcrypto.3.dylib")
    else:
        names = ("libssl.lib", "libcrypto.lib")
    return [sdk / "lib" / name for name in names if (sdk / "lib" / name).is_file()]


def tree_digest(root: Path) -> str:
    result = hashlib.sha256()
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            result.update(b"link\0" + relative.encode() + b"\0" + os.readlink(path).encode() + b"\0")
        elif path.is_file():
            result.update(b"file\0" + relative.encode() + b"\0")
            with path.open("rb") as source:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    result.update(chunk)
    return result.hexdigest()


def relocate_linux(tree: Path, dependencies: list[Path], executable: str = "vix") -> None:
    run("patchelf", "--set-rpath", "$ORIGIN/../lib", str(tree / "bin" / executable))
    for dependency in dependencies:
        target = tree / "lib" / dependency.name
        if target.is_file():
            with target.open("rb") as source:
                is_elf = source.read(4) == b"\x7fELF"
        else:
            is_elf = False
        if is_elf:
            run("patchelf", "--set-rpath", "$ORIGIN", str(target))


def relocate_macos(tree: Path, cli: Path, sdk: Path, fmt_prefix: Path | None,
                   executable: str = "vix", include_sdk_libraries: bool = True) -> None:
    pending = [(cli, tree / "bin" / executable, "@executable_path/../lib/")]
    for source in (sdk / "lib").glob("*.dylib"):
        staged = tree / "lib" / source.name
        if include_sdk_libraries and staged.is_file():
            pending.append((source, staged, "@loader_path/"))
    seen = set()
    while pending:
        source, target, prefix = pending.pop()
        if target in seen:
            continue
        seen.add(target)
        for old, dependency in mac_dependencies(source, sdk, fmt_prefix).items():
            staged = tree / "lib" / dependency.name
            if not staged.is_file():
                shutil.copy2(dependency, staged)
            run("install_name_tool", "-change", old, prefix + dependency.name, str(target))
            pending.append((dependency, staged, "@loader_path/"))
        if target.suffix == ".dylib":
            run("install_name_tool", "-id", "@rpath/" + target.name, str(target))


def _copy_distribution_input(source: Path, tree: Path, relative: str, mode: int = 0o644) -> None:
    path = source_path(relative)
    output = tree.joinpath(*path.parts)
    if output.exists() or output.is_symlink():
        raise ValueError("distribution inputs collide: " + relative)
    source = source.resolve(strict=True)
    size = source.stat().st_size
    if size > MAX_PAYLOAD:
        raise ValueError("distribution input exceeds its file budget: " + relative)
    digest = file_digest(source, size)
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, output)
    output.chmod(mode)
    if file_digest(output, size) != digest:
        raise ValueError("distribution input changed while being copied: " + relative)


def _distribution_common_inputs(repository: Path, trust: Path, source_config: Path) -> dict[str, Path]:
    files = {
        "share/vix/trust/releases.toml": trust,
        "share/vix/distribution/source.toml": source_config,
        "share/doc/vix/LICENSE": repository / "LICENSE",
        "share/doc/vix/CLI-LICENSE": repository / "modules/cli/LICENSE",
        "share/doc/vix/README.md": repository / "modules/cli/README.md",
        "share/licenses/third-party/brotli.txt": repository / "third_party/brotli/LICENSE",
        "share/licenses/third-party/zlib.txt": repository / "third_party/zlib/LICENSE",
        "share/licenses/third-party/nlohmann-json.txt": repository / "third_party/nlohmann-json/LICENSE.MIT",
        "share/licenses/third-party/fmt.txt": repository / "third_party/fmt/LICENSE",
        "share/licenses/third-party/spdlog.txt": repository / "third_party/spdlog/LICENSE",
        "share/licenses/third-party/openssl.txt": repository / "third_party/openssl/LICENSE.txt",
        "share/licenses/third-party/asio.txt": repository / "modules/async/third_party/asio/LICENSE_1_0.txt",
        "share/licenses/third-party/asio-COPYING.txt": repository / "modules/async/third_party/asio/COPYING",
        "share/licenses/third-party/tomlplusplus.txt": repository / "modules/engine/include/vix/engine/detail/tomlplusplus/LICENSE",
    }
    # Legal notices belong to both binary tools, independently of SDK API exports.
    for module in ("core", "async", "crypto", "engine", "env", "error", "io", "json", "log", "path", "requests", "template"):
        files["share/licenses/vix/" + module + ".txt"] = repository / "modules" / module / "LICENSE"
    return files


def assemble_native_host_tree(repository: Path, sdk: Path, cli: Path, tree: Path,
                              host: str, executable: str, version: str, revision: str,
                              trust: Path, source_config: Path, libraries: list[Path],
                              licenses: list[Path], targets_root: Path, targets: list[str]) -> None:
    """Assemble prepared inputs without building or interpreting CMake exports.

    Target SDK prefixes are independently qualified, caller-authorized inputs.
    Their metadata/content identity is checked here; this is not a new target
    resolver, ABI proof, compiler provisioner or source authorization service.
    """
    copy_native_sdk_payload(sdk, tree, revision, version)
    validate_host_sdk(read_sdk_usage(tree), host)

    def aliased_entry(path: Path) -> bool:
        try:
            observed = path.lstat()
        except FileNotFoundError:
            return False
        return stat.S_ISLNK(observed.st_mode) or bool(
            getattr(observed, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))

    def copy_input(source: Path, relative: str, mode: int = 0o644) -> None:
        _copy_distribution_input(source, tree, relative, mode)

    if executable not in ("vix", "vix.exe"):
        raise ValueError("native distribution executable must be vix or vix.exe")
    copy_input(cli, "bin/" + executable, 0o755)
    if platform.system() == "Linux":
        copy_input(cli.parent / "vix-ubsan-report-hook.so", "bin/vix-ubsan-report-hook.so", 0o755)
    for library in libraries:
        copy_input(library, ("bin/" if platform.system() == "Windows" else "lib/") + library.name)
    for notice in licenses:
        copy_input(notice, "share/licenses/runtime/" + notice.name)
    fixed = _distribution_common_inputs(repository, trust, source_config)
    for shell, name in (("bash", "vix"), ("zsh", "_vix"), ("fish", "vix.fish")):
        fixed["share/completions/" + shell + '/' + name] = repository / "modules/cli/share/completions" / shell / name
    for relative, source in fixed.items():
        copy_input(source, relative)
    if len(set(targets)) != len(targets) or any(not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", target) for target in targets):
        raise ValueError("qualified target SDK identities must be unique portable tokens")
    if targets and (not targets_root.is_dir() or aliased_entry(targets_root) or
                    {path.name for path in targets_root.iterdir()} != set(targets)):
        raise ValueError("target SDK inputs differ from the qualified release inventory")
    for target in targets:
        source = targets_root / target
        metadata = source / "share/vix/target-sdk.toml"
        if (aliased_entry(source) or aliased_entry(metadata) or not metadata.is_file() or
                metadata.stat().st_size > 65536 or not (source / "include").is_dir() or
                not (source / "lib/cmake/Vix/VixConfig.cmake").is_file()):
            raise ValueError("qualified target SDK is incomplete or aliased: " + target)
        with metadata.open("rb") as stream:
            identity = tomllib.load(stream)
        if type(identity.get("format")) is not int or identity["format"] != 1 or \
                identity.get("target") != target or identity.get("version") != version:
            raise ValueError("target SDK identity differs from the release: " + target)
        count = 0
        for entry in source.rglob("*"):
            count += 1
            if count > 100000:
                raise ValueError("qualified target SDK exceeds its entry budget")
            relative = source_path(entry.relative_to(source).as_posix())
            validate_official_sdk_api_path(relative.as_posix())
            if aliased_entry(entry) and not entry.is_symlink():
                raise ValueError("target SDK contains an unsupported Windows reparse entry: " + target)
            if relative.parts[0] not in ("include", "lib", "bin", "share") and relative.as_posix() != "vix.toml":
                raise ValueError("target SDK contains development-only files: " + target)
            if entry.is_symlink() and (Path(os.readlink(entry)).is_absolute() or
                                       not entry.resolve(strict=True).is_relative_to(source.resolve(strict=True))):
                raise ValueError("target SDK alias resolves outside its qualified prefix: " + target)
        before = tree_digest(source)
        output = tree / "target-sdks" / target
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, output, symlinks=True)
        if tree_digest(output) != before or tree_digest(source) != before:
            raise ValueError("qualified target SDK changed during distribution assembly: " + target)


def assemble_native_installer_tree(repository: Path, installer: Path, tree: Path,
                                   host: str, trust: Path, source_config: Path,
                                   libraries: list[Path], licenses: list[Path]) -> None:
    """Stage an installer and explicit qualified runtimes in an owned new tree.

    This is the user installation tool, not Seed or the source bootstrap
    Launcher. The caller owns host/ABI qualification, dependency resolution and
    subsequent relocation, provisioning validation and archive publication.
    """
    supported = {architecture + suffix for architecture in ("x86_64", "aarch64")
                 for suffix in ("-linux-gnu", "-windows-msvc", "-macos")}
    if host not in supported:
        raise ValueError("unsupported installer distribution host: " + host)
    windows = host.endswith("-windows-msvc")
    executable = "vix-installer.exe" if windows else "vix-installer"
    inputs = [("bin/" + executable, installer, 0o755)]
    inputs += [(("bin/" if windows else "lib/") + library.name, library, 0o644)
               for library in libraries]
    inputs += [("share/licenses/runtime/" + notice.name, notice, 0o644)
               for notice in licenses]
    inputs += [(name, source, 0o644)
               for name, source in _distribution_common_inputs(repository, trust, source_config).items()]
    names = set()
    for relative, _, _ in inputs:
        name = source_path(relative).as_posix().casefold()
        if name in names:
            raise ValueError("installer distribution inputs collide: " + relative)
        names.add(name)
    if tree.exists() or tree.is_symlink():
        raise ValueError("installer distribution output must be a new owned tree")
    tree.mkdir(parents=True)
    for relative, source, mode in inputs:
        _copy_distribution_input(source, tree, relative, mode)


def stage_runtime_licenses(notices: list[Path], openssl_license: Path,
                          directory: Path) -> list[Path]:
    directory.mkdir()
    staged = []
    for notice in notices:
        name = "openssl.copyright" if notice == openssl_license else notice.parent.name + ".copyright"
        destination = directory / name
        if destination.exists():
            if destination.read_bytes() != notice.read_bytes():
                raise ValueError(f"runtime license notice name collides: {name}")
            continue
        shutil.copy2(notice, destination)
        staged.append(destination)
    return staged


def prepare_installer_candidate(repository: Path, installer: Path, output: Path,
                                host: str, archive_format: str, version: str,
                                source_sha: str, sdk: Path, trust: Path,
                                source_config: Path, openssl_license: Path,
                                fmt_prefix: Path | None, epoch: int) -> dict:
    """Prepare a separate unsigned installer archive; never install or publish it.

    The containing release preparation has already admitted the native host,
    SDK and source identity. The executable must independently pass its existing
    provisioning check after relocation. This check does not provision tools.
    """
    if native_host() != host:
        raise ValueError("installer must be assembled on its declared native host")
    if (not re.fullmatch(r"[0-9a-f]{40}", source_sha) or
            not re.fullmatch(r"[0-9][A-Za-z0-9.+-]{0,127}", version)):
        raise ValueError("installer candidate requires a portable version and exact source revision")
    validate_host_sdk(read_sdk_usage(sdk), host)
    if archive_format not in ("tar.gz", "zip"):
        raise ValueError("unsupported installer archive format")
    if output.exists() or output.is_symlink():
        raise ValueError("installer candidate output must not already exist")
    system = platform.system()
    libraries = (linux_runtime(installer) if system == "Linux" else
                 windows_runtime(installer, sdk) if system == "Windows" else [])
    notices = runtime_licenses(libraries, openssl_license, sdk)
    if fmt_prefix is not None and any(
            dependency.resolve().is_relative_to(fmt_prefix)
            for dependency in mac_dependencies(installer, sdk, fmt_prefix).values()):
        notices.append(repository / "cmake/licenses/fmt-MIT.txt")
    output.mkdir(parents=True)
    notices = stage_runtime_licenses(notices, openssl_license, output / "license-inputs")
    tree = output / "tree"
    assemble_native_installer_tree(repository, installer, tree, host, trust, source_config,
                                   libraries, notices)
    executable = "vix-installer.exe" if system == "Windows" else "vix-installer"
    if system == "Linux":
        relocate_linux(tree, libraries, executable)
    elif system == "Darwin":
        relocate_macos(tree, installer, sdk, fmt_prefix, executable, include_sdk_libraries=False)
    run(str(tree / "bin" / executable), "--validate-provisioning")
    archive = output / f"vix-installer-{host}-{version}-distribution-{source_sha[:12]}.{archive_format}"
    archive_tree(tree, archive, epoch)
    identities = {}
    members = archive_members(archive, identities)
    expected = {path.relative_to(tree).as_posix() for path in tree.rglob("*") if path.is_file()}
    if set(members) != expected:
        raise ValueError("installer archive differs from its staged inventory")
    for name, (size, digest) in identities.items():
        if file_digest(tree / name, size) != digest:
            raise ValueError("installer archive content differs from staging: " + name)
    result = {"format": 1, "host": host, "version": version, "source_sha": source_sha,
              "file": archive.name, "size": archive.stat().st_size,
              "sha256": file_digest(archive, archive.stat().st_size),
              "files": {name: {"bytes": size, "sha256": digest}
                        for name, (size, digest) in identities.items()}}
    # This is preparation evidence, not a signature or a claim of complete
    # platform qualification. No success inventory is written before validation.
    (output / "candidate.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


def archive_tree(tree: Path, archive: Path, epoch: int) -> None:
    paths = sorted(tree.rglob("*"), key=lambda item: item.relative_to(tree).as_posix())
    if archive.suffix == ".zip":
        timestamp = time.gmtime(max(epoch, 315532800))[:6]
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED,
                             compresslevel=9) as output:
            for path in paths:
                relative = path.relative_to(tree).as_posix()
                if path.is_symlink():
                    raise ValueError(f"ZIP distribution contains a symbolic link: {relative}")
                if path.is_dir():
                    continue
                info = zipfile.ZipInfo(relative, timestamp)
                info.external_attr = (path.stat().st_mode & 0xffff) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                output.writestr(info, path.read_bytes())
    else:
        with archive.open("wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=epoch) as compressed:
                with tarfile.open(fileobj=compressed, mode="w") as output:
                    for path in paths:
                        relative = path.relative_to(tree).as_posix()
                        info = output.gettarinfo(str(path), arcname=relative)
                        info.uid = info.gid = 0
                        info.uname = info.gname = ""
                        info.mtime = epoch
                        if info.issym() and Path(info.linkname).is_absolute():
                            raise ValueError(f"absolute symbolic link in distribution: {relative}")
                        if info.isfile():
                            with path.open("rb") as source:
                                output.addfile(info, source)
                        else:
                            output.addfile(info)


def main() -> None:
    parser = argparse.ArgumentParser()
    for name in ("definitions", "host", "version", "source-sha", "cli-sha", "cli",
                 "sdk", "targets", "trust", "source-config", "openssl-license",
                 "output", "source-ref"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--sdk-build", help="CMake build evidence for legacy format-2 SDKs only")
    parser.add_argument("--installer", type=Path,
                        help="also prepare a separate native installer candidate, without installing it")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.source_sha) or \
            not re.fullmatch(r"[0-9a-f]{40}", args.cli_sha):
        raise ValueError("candidate source revisions must be exact Git object IDs")
    if not re.fullmatch(r"refs/(?:heads|tags)/[A-Za-z0-9._/-]+", args.source_ref):
        raise ValueError("candidate source ref is invalid")
    definitions = json.loads(Path(args.definitions).read_text())
    host = next((value for value in definitions["hosts"] if value["host"] == args.host), None)
    if host is None or native_host() != args.host:
        raise ValueError("candidate must be assembled on its declared native host")
    output = Path(args.output).resolve()
    if output.exists():
        raise ValueError("candidate output must not already exist")
    output.mkdir(parents=True)
    tree = output / "tree"
    sdk = Path(args.sdk).resolve()
    cli = Path(args.cli).resolve()
    usage = read_sdk_usage(sdk)
    native_sdk = usage["format"] == 3
    if native_sdk and args.sdk_build:
        raise ValueError("format-3 SDK assembly uses native publication evidence; omit --sdk-build")
    if not native_sdk and not args.sdk_build:
        raise ValueError("legacy format-2 SDK assembly requires --sdk-build")
    system = platform.system()
    fmt_prefix = None
    if system == "Linux":
        libraries = linux_runtime(cli)
    elif system == "Windows":
        libraries = windows_runtime(cli, sdk)
    else:
        if not native_sdk:
            fmt_prefix = Path(run("brew", "--prefix", "fmt").strip()).resolve()
        libraries = []
    openssl_license = Path(args.openssl_license).resolve()
    licenses = runtime_licenses(libraries, openssl_license, sdk)
    if fmt_prefix is not None and any(
            dependency.resolve().is_relative_to(fmt_prefix)
            for dependency in mac_dependencies(cli, sdk, fmt_prefix).values()):
        licenses.append(Path(__file__).resolve().parent.parent / "cmake/licenses/fmt-MIT.txt")
    staged_licenses = stage_runtime_licenses(licenses, openssl_license, output / "license-inputs")
    if native_sdk:
        assemble_native_host_tree(Path(args.definitions).resolve().parent.parent,
                                  sdk, cli, tree, args.host, host["executable"], args.version, args.source_sha,
                                  Path(args.trust).resolve(), Path(args.source_config).resolve(),
                                  libraries, staged_licenses, Path(args.targets).resolve(), definitions["target_sdks"])
    else:
        # Explicit compatibility path for already prepared legacy SDKs. It is
        # never used as a fallback for missing format-3 publication evidence.
        command = ["cmake", f"-DVIX_CLI_BINARY={cli}", f"-DVIX_SDK_PREFIX={sdk}",
                   "-DVIX_SDK_LIBRARIES=" + ";".join(map(str, openssl_libraries(sdk))),
                   "-DVIX_CLI_RUNTIME_LIBRARIES=" + ";".join(map(str, libraries)),
                   "-DVIX_RUNTIME_LICENSE_FILES=" + ";".join(map(str, staged_licenses)),
                   f"-DVIX_RELEASE_TRUST={Path(args.trust).resolve()}",
                   f"-DVIX_DISTRIBUTION_SOURCE={Path(args.source_config).resolve()}",
                   f"-DVIX_TARGET_SDK_ROOT={Path(args.targets).resolve()}",
                   f"-DVIX_TARGET_SDK_VERSION={args.version}",
                   "-DVIX_TARGET_SDK_TARGETS=" + ";".join(definitions["target_sdks"]),
                   f"-DVIX_OUTPUT_ROOT={tree}", "-P",
                   str(Path(args.definitions).resolve().parent / "AssembleVixDistribution.cmake")]
        subprocess.run(command, check=True)
    for target in definitions["target_sdks"]:
        original = Path(args.targets).resolve() / target
        bundled = tree / "target-sdks" / target
        if tree_digest(original) != tree_digest(bundled):
            raise ValueError(f"bundled target SDK bytes differ: {target}")
    if system == "Linux":
        relocate_linux(tree, libraries)
    elif system == "Darwin":
        relocate_macos(tree, cli, sdk, fmt_prefix)
    # Relocation changes the exact library bytes. Regenerate the installed
    # usage contract only after all binary fixups, so direct consumers validate
    # the libraries that are actually inside the archive.
    if not native_sdk:
        run(sys.executable,
            str(Path(args.definitions).resolve().parent / "GenerateNativeSdkUsage.py"),
            "--prefix", str(tree), "--sdk-build", str(Path(args.sdk_build).resolve()),
            "--distribution", args.source_sha,
            "--output", str(tree / "share/vix/native-sdk-usage.json"))
    if run(str(tree / "bin" / host["executable"]), "--version").strip() != "vix " + args.version:
        raise ValueError("staged CLI version differs from the requested release")
    metadata = tree / "share/vix/release-build-info.toml"
    metadata.write_text(
        f'format = 1\nrelease = "v{args.version}-distribution-{args.source_sha[:12]}"\n'
        f'distribution_revision = "{args.source_sha[:12]}"\nsource_ref = "{args.source_ref}"\n'
        f'source_sha = "{args.source_sha}"\ncli_version = "{args.version}"\n'
        f'host = "{args.host}"\nroot = "{args.source_sha}"\n'
        f'cli = "{args.cli_sha}"\nsdk = "{args.version}"\n')
    archive = output / f"vix-{args.host}-{args.version}-distribution-{args.source_sha[:12]}.{host['archive']}"
    epoch = int(run("git", "-C", str(Path(__file__).resolve().parent.parent),
                    "show", "-s", "--format=%ct", args.source_sha).strip())
    archive_tree(tree, archive, epoch)
    result = inventory(archive, args.host, args.version, args.source_sha,
                       host["executable"], definitions["target_sdks"])
    if args.installer:
        prepare_installer_candidate(Path(args.definitions).resolve().parent.parent,
                                    args.installer.resolve(), output / "installer", args.host,
                                    host["archive"], args.version, args.source_sha, sdk,
                                    Path(args.trust).resolve(), Path(args.source_config).resolve(),
                                    openssl_license, fmt_prefix, epoch)
    (output / "candidate.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
