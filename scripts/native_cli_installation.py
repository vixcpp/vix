#!/usr/bin/env python3
"""Qualify an isolated native CLI installation using existing release assembly.

This prepares an unsigned test-only tree. It never installs into a user prefix,
publishes a release, acquires packages or provisions a system toolchain.
"""

import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

import native_qualification as native
import build_complete_host as distribution


def qualify(directory: Path, jobs: int):
    source, _ = native.context(directory)
    system = platform.system()
    required = {"Linux": "patchelf", "Darwin": "install_name_tool", "Windows": "dumpbin"}.get(system)
    if required is None or shutil.which(required) is None:
        raise ValueError("native installation qualification requires its explicit host runtime tool: " + str(required))
    version = (source / "VERSION").read_text(encoding="utf-8").strip()
    revision = native.bounded_json(directory / "qualification.json")["revision"]
    work = Path(tempfile.mkdtemp(prefix="native-cli-installation-", dir=directory / "evidence"))
    sdk = work / "prepared SDK"
    native.prepare_sdk(directory, sdk, "release", version, True, None, None, None, None, jobs)
    native.configure(directory, [], "all", None, jobs, version=version)
    cli = Path(native.build(directory, "cli::cli", "release", jobs)["artifacts"]["cli::cli"])
    trust, release_source = work / "test-trust.toml", work / "test-source.toml"
    # Public test key only; this fixture is not production provisioning trust.
    trust.write_text('format=1\n[[trusted-key]]\nkey-id="native-installation-fixture"\nalgorithm="ed25519"\n'
        'public-key="d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"\n', encoding="utf-8")
    release_source.write_text('format=1\n[channels.stable]\nmanifest="https://releases.invalid/manifest.toml"\n'
        'signature="https://releases.invalid/signature.toml"\n', encoding="utf-8")
    libraries = (distribution.linux_runtime(cli) if system == "Linux" else
                 list(distribution.mac_dependencies(cli, sdk, None).values()) if system == "Darwin" else
                 distribution.windows_runtime(cli, sdk) if system == "Windows" else None)
    if libraries is None:
        raise ValueError("no native CLI installation qualification contract for this host")
    license_file = source / "third_party/openssl/LICENSE.txt"
    notices = distribution.runtime_licenses(libraries, license_file, sdk)
    notices = distribution.stage_runtime_licenses(notices, license_file, work / "runtime notices")
    tree = work / "installed prefix"
    executable = "vix.exe" if system == "Windows" else "vix"
    distribution.assemble_native_host_tree(source, sdk, cli, tree, distribution.native_host(), executable,
        version, revision, trust, release_source, libraries, notices, work / "unused-targets", [])
    if system == "Linux":
        distribution.relocate_linux(tree, libraries)
    elif system == "Darwin":
        distribution.relocate_macos(tree, cli, sdk, None)
    relocated = work / "relocated installation Ω"
    tree.rename(relocated)
    candidate = relocated / "bin" / executable
    environment = dict(os.environ, VIX_SELECTED_SDK_PREFIX=str(relocated))
    outputs = {}
    for label, arguments in (("version", ["--version"]), ("help", ["--help"]), ("upgrade-help", ["upgrade", "--help"])):
        outputs[label] = native.execute([candidate, *arguments], work, work / (label + ".log"), 1, environment)
    if outputs["version"].strip() != "vix " + version or "upgrade" not in outputs["upgrade-help"].lower():
        raise ValueError("installed native CLI identity/help differs from the prepared candidate")
    if any((relocated / "include/vix" / name).exists() for name in ("engine", "diagnostics")):
        raise ValueError("independent package APIs entered the official SDK")
    native.sources.write_json(work / "results.json", dict(status="PASS", revision=revision, version=version,
        executable_sha256=native.sources.digest(candidate),
        scope="Actual native SDK/release assembly, private installation, runtime relocation and installed CLI help/version. No system installation, publication, provisioning or cross-platform qualification."))
    return work


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    options = parser.parse_args()
    print(qualify(options.directory.resolve(strict=True), options.jobs))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("native CLI installation: " + str(error), file=sys.stderr)
        raise SystemExit(1)
