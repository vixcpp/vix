#!/usr/bin/env python3
"""Exercise complete archive assembly without a managed installer."""

import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch


def write(path: Path, content: str = "fixture\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def assemble(root: Path, fixture: Path, output: Path, version: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["cmake", f"-DVIX_CLI_BINARY={fixture / 'vix'}",
         f"-DVIX_SDK_PREFIX={fixture / 'native'}",
         "-DVIX_CLI_RUNTIME_LIBRARIES=", "-DVIX_RUNTIME_LICENSE_FILES=",
         f"-DVIX_RELEASE_TRUST={fixture / 'releases.toml'}",
         f"-DVIX_DISTRIBUTION_SOURCE={fixture / 'source.toml'}",
         f"-DVIX_TARGET_SDK_ROOT={fixture / 'targets'}",
         f"-DVIX_TARGET_SDK_VERSION={version}",
         "-DVIX_TARGET_SDK_TARGETS=android-arm64-v8a-api21;android-x86_64-api21;wasm32-wasip2",
         f"-DVIX_OUTPUT_ROOT={output}",
         "-P", str(root / "cmake/AssembleVixDistribution.cmake")],
        text=True, capture_output=True, check=False,
    )


def main() -> None:
    if not __debug__:
        raise RuntimeError("Distribution contract assertions must remain enabled")
    root = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(root / "scripts"))
    import build_complete_host as host
    import qualify_complete_host as qualification
    assert host.is_windows_crt_apiset("api-ms-win-crt-runtime-l1-1-0.dll")
    assert host.is_windows_crt_apiset("api-ms-win-crt-heap-l1-1-0.dll")
    assert not host.is_windows_crt_apiset("zlib1.dll")
    assert not host.is_windows_crt_apiset("api-ms-win-other-runtime-l1-1-0.dll")
    assert not host.is_windows_crt_apiset("api-ms-win-crt-runtime-l1-1-0.dll/escape")
    with tempfile.TemporaryDirectory(prefix="vix-distribution-contract-") as temporary:
        fixture = Path(temporary)
        write(fixture / "vix")
        if sys.platform.startswith("linux"):
            write(fixture / "vix-ubsan-report-hook.so")
        write(fixture / "releases.toml")
        write(fixture / "source.toml")
        sdk = fixture / "native"
        write(sdk / "include/vix/test.hpp")
        write(sdk / "share/vix/native-sdk-usage.json", "{}\n")
        cmake_dir = sdk / "lib/cmake/Vix"
        for name in ("VixConfig.cmake", "VixConfigVersion.cmake"):
            write(cmake_dir / name)
        write(cmake_dir / "VixTargets.cmake",
              'IMPORTED_LOCATION_RELEASE "${_IMPORT_PREFIX}/lib/libvix_fixture.a"\n'
              'IMPORTED_IMPLIB_RELEASE "${_IMPORT_PREFIX}/lib/vix_fixture.lib"\n')
        write(sdk / "lib/libvix_fixture.a")
        write(sdk / "lib/vix_fixture.lib")
        targets = ("android-arm64-v8a-api21", "android-x86_64-api21", "wasm32-wasip2")
        for target in targets:
            prefix = fixture / "targets" / target
            write(prefix / "include/vix/test.hpp")
            write(prefix / "lib/cmake/Vix/VixConfig.cmake")
            write(prefix / "share/vix/target-sdk.toml",
                  f'format = 1\nversion = "3.0.0"\ntarget = "{target}"\n')
        output = fixture / "complete"
        result = assemble(root, fixture, output, "3.0.0")
        assert result.returncode == 0, result.stderr
        executable = "vix.exe" if os.name == "nt" else "vix"
        assert (output / "bin" / executable).is_file()
        if sys.platform.startswith("linux"):
            assert (output / "bin/vix-ubsan-report-hook.so").is_file()
        assert (output / "lib/libvix_fixture.a").is_file()
        assert (output / "lib/vix_fixture.lib").is_file()
        assert not (output / "bin/vix-installer").exists()
        for target in targets:
            assert (output / "target-sdks" / target / "share/vix/target-sdk.toml").is_file()
        mismatch = assemble(root, fixture, fixture / "mismatch", "3.0.1")
        assert mismatch.returncode != 0 and "identity does not match" in mismatch.stderr
        stale = assemble(root, fixture, output, "3.0.0")
        assert stale.returncode != 0 and "must not exist" in stale.stderr
        if sys.platform.startswith("linux"):
            (fixture / "vix-ubsan-report-hook.so").unlink()
            missing_hook = assemble(root, fixture, fixture / "missing-hook", "3.0.0")
            assert missing_hook.returncode != 0 and "missing its UBSan report hook" in missing_hook.stderr

        # A Visual Studio runner already has the VC runtime in System32.
        # The complete archive must still choose redistributable DLLs from
        # the licensed MSVC directory and retain the vcpkg zlib notice.
        write(fixture / "System32/KERNEL32.dll")
        write(fixture / "vix.exe")
        write(fixture / "libz.dll", "verified zlib fixture\n")
        vcpkg = fixture / "vcpkg"
        write(vcpkg / "installed/x64-windows/bin/libz.dll", "verified zlib fixture\n")
        write(vcpkg / "installed/x64-windows/share/zlib/copyright")
        redist = fixture / "redist/x64/Microsoft.VC143.CRT"
        write(redist / "MSVCP140.dll")
        write(redist / "VCRUNTIME140.dll")
        write(fixture / "openssl-license.txt")
        imports = {
            "vix.exe": "libz.dll\nMSVCP140.dll\nKERNEL32.dll\napi-ms-win-crt-heap-l1-1-0.dll\n",
            "libz.dll": "VCRUNTIME140.dll\n",
            "MSVCP140.dll": "VCRUNTIME140.dll\n",
            "VCRUNTIME140.dll": "KERNEL32.dll\n",
        }

        def fake_dumpbin(*arguments: str) -> str:
            assert arguments[:2] == ("dumpbin", "/dependents")
            return imports[Path(arguments[2]).name]

        variables = {"SystemRoot": str(fixture), "VCPKG_ROOT": str(vcpkg),
                     "VCToolsRedistDir": str(fixture / "redist")}
        usage = {"format": 3, "platform": "Windows", "binary_abi": "MSVC", "architecture": "x86_64"}
        write(sdk / "share/vix/native-sdk-usage.json", json.dumps(usage))
        with patch.dict(os.environ, variables), patch.object(host, "run", fake_dumpbin):
            libraries = host.windows_runtime(fixture / "vix.exe", sdk)
            assert {library.name for library in libraries} == {
                "libz.dll", "MSVCP140.dll", "VCRUNTIME140.dll"}
            with patch.object(host.platform, "system", return_value="Windows"):
                notices = host.runtime_licenses(libraries, fixture / "openssl-license.txt", sdk)
            assert root / "cmake/licenses/msvc-runtime-redistribution.txt" in notices
            assert vcpkg / "installed/x64-windows/share/zlib/copyright" in notices
            (fixture / "libz.dll").write_text("unverified replacement\n")
            with patch.object(host.platform, "system", return_value="Windows"):
                try:
                    host.runtime_licenses(libraries, fixture / "openssl-license.txt", sdk)
                except ValueError as error:
                    assert "differs from the qualified vcpkg binary" in str(error)
                else:
                    raise AssertionError("unverified zlib binary was accepted")

        write(fixture / "libz.dll", "verified zlib fixture\n")
        usage["architecture"] = "aarch64"
        write(sdk / "share/vix/native-sdk-usage.json", json.dumps(usage))
        arm_redist = fixture / "redist/arm64/Microsoft.VC143.CRT"
        for name in ("MSVCP140.dll", "VCRUNTIME140.dll"):
            write(arm_redist / name, "distinct ARM64 runtime fixture\n")
        write(vcpkg / "installed/arm64-windows/bin/libz.dll", "verified zlib fixture\n")
        write(vcpkg / "installed/arm64-windows/share/zlib/copyright")
        with patch.dict(os.environ, variables), patch.object(host, "run", fake_dumpbin):
            libraries = host.windows_runtime(fixture / "vix.exe", sdk)
            assert all(path.parent == arm_redist for path in libraries if host.is_windows_vc_runtime(path.name))
            with patch.object(host.platform, "system", return_value="Windows"):
                notices = host.runtime_licenses(libraries, fixture / "openssl-license.txt", sdk)
            assert vcpkg / "installed/arm64-windows/share/zlib/copyright" in notices
            assert vcpkg / "installed/x64-windows/share/zlib/copyright" not in notices
            (arm_redist / "MSVCP140.dll").unlink()
            try:
                host.windows_runtime(fixture / "vix.exe", sdk)
            except ValueError as error:
                assert "redistributable file is missing" in str(error)
            else:
                raise AssertionError("missing ARM64 runtime silently fell back to x64")
        for architecture in ("unsupported", [], None):
            usage["architecture"] = architecture
            write(sdk / "share/vix/native-sdk-usage.json", json.dumps(usage))
            try:
                host.windows_runtime_layout(sdk)
            except ValueError as error:
                assert "unsupported Windows distribution runtime architecture" in str(error)
            else:
                raise AssertionError("unknown runtime architecture silently selected x64")
        usage["architecture"] = "x86_64"
        usage["binary_abi"] = "ELF"
        write(sdk / "share/vix/native-sdk-usage.json", json.dumps(usage))
        try:
            host.windows_runtime_layout(sdk)
        except ValueError as error:
            assert "observed Windows/MSVC SDK" in str(error)
        else:
            raise AssertionError("foreign SDK accepted for Windows runtime resolution")
        usage["binary_abi"] = "MSVC"
        write(sdk / "share/vix/native-sdk-usage.json", json.dumps(usage))
        with patch.dict(os.environ, {**variables, "SystemRoot": ""}), patch.object(host, "run", fake_dumpbin):
            try:
                host.windows_runtime(fixture / "vix.exe", sdk)
            except ValueError as error:
                assert "system directory is unavailable" in str(error)
            else:
                raise AssertionError("missing SystemRoot was replaced by a hardcoded system path")

        packaged = fixture / "packaged/bin"
        for name in ("vix.exe", "libz.dll", "MSVCP140.dll", "VCRUNTIME140.dll"):
            write(packaged / name)

        def fake_packaged_dumpbin(arguments: list[str], text: bool) -> str:
            assert arguments[:2] == ["dumpbin", "/dependents"] and text
            return imports[Path(arguments[2]).name]

        with patch.dict(os.environ, variables), patch.object(
                qualification.subprocess, "check_output", fake_packaged_dumpbin):
            qualification.verify_windows_runtime(packaged / "vix.exe")
            (packaged / "VCRUNTIME140.dll").unlink()
            try:
                qualification.verify_windows_runtime(packaged / "vix.exe")
            except ValueError as error:
                assert "absent from the archive" in str(error)
            else:
                raise AssertionError("missing VC runtime was accepted from the runner")

        fmt = fixture / "homebrew/fmt"
        write(fmt / "lib/libfmt.12.dylib")
        write(sdk / "lib/libssl.3.dylib")
        other = fixture / "homebrew/unrelated/libother.dylib"
        write(other)

        def fake_otool(*arguments: str) -> str:
            assert arguments[:2] == ("otool", "-L")
            return (f"{arguments[2]}:\n"
                    f"\t{fmt / 'lib/libfmt.12.dylib'} (compatibility version 12.0.0)\n"
                    f"\t{sdk / 'lib/libssl.3.dylib'} (compatibility version 3.0.0)\n"
                    "\t/usr/lib/libz.1.dylib (compatibility version 1.0.0)\n")

        with patch.object(host, "run", fake_otool):
            assert set(host.mac_dependencies(fixture / "vix", sdk, fmt).values()) == {
                fmt / "lib/libfmt.12.dylib", sdk / "lib/libssl.3.dylib"}

        write(sdk / "lib/libssl.dylib")
        write(sdk / "lib/libcrypto.3.dylib")

        def alias_otool(*arguments: str) -> str:
            return (f"{arguments[2]}:\n"
                    "\t@rpath/libssl.3.dylib (compatibility version 3.0.0)\n"
                    "\t@rpath/libcrypto.3.dylib (compatibility version 3.0.0)\n")

        with patch.object(host, "run", alias_otool):
            assert list(host.mac_dependencies(sdk / "lib/libssl.dylib", sdk, fmt).values()) == [
                sdk / "lib/libcrypto.3.dylib"]

        def unapproved_otool(*arguments: str) -> str:
            return f"{arguments[2]}:\n\t{other} (compatibility version 1.0.0)\n"

        with patch.object(host, "run", unapproved_otool):
            try:
                host.mac_dependencies(fixture / "vix", sdk, fmt)
            except ValueError as error:
                assert "unapproved macOS runtime dependency" in str(error)
            else:
                raise AssertionError("unrelated Homebrew library was accepted")

        mac_bin = fixture / "mac-archive/bin/vix"
        mac_lib = fixture / "mac-archive/lib"
        write(mac_bin)
        write(mac_lib / "libfmt.12.dylib")
        write(mac_lib / "libssl.3.dylib")
        write(mac_lib / "libssl.dylib")
        mac_imports = {
            "vix": "@executable_path/../lib/libfmt.12.dylib\n"
                   "@executable_path/../lib/libssl.3.dylib\n",
            "libfmt.12.dylib": "@rpath/libfmt.12.dylib\n/usr/lib/libSystem.B.dylib\n",
            "libssl.3.dylib": "@rpath/libssl.3.dylib\n/usr/lib/libSystem.B.dylib\n",
            "libssl.dylib": "@rpath/libssl.3.dylib\n/usr/lib/libSystem.B.dylib\n",
        }

        def fake_packaged_otool(arguments: list[str], text: bool) -> str:
            assert arguments[:2] == ["otool", "-L"] and text
            return (f"{arguments[2]}:\n" + "".join(
                f"\t{name} (compatibility version 1.0.0)\n"
                for name in mac_imports[Path(arguments[2]).name].splitlines()))

        with patch.object(qualification.subprocess, "check_output", fake_packaged_otool):
            qualification.verify_macos_runtime(mac_bin, fixture / "mac-archive")
            (mac_lib / "libfmt.12.dylib").unlink()
            try:
                qualification.verify_macos_runtime(mac_bin, fixture / "mac-archive")
            except ValueError as error:
                assert "absent from the archive" in str(error)
            else:
                raise AssertionError("missing macOS runtime was accepted from the runner")


if __name__ == "__main__":
    main()
