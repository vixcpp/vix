#!/usr/bin/env python3
"""Exercise complete archive assembly without a managed installer."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile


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
    root = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(root / "scripts"))
    from build_complete_host import is_windows_crt_apiset
    assert is_windows_crt_apiset("api-ms-win-crt-runtime-l1-1-0.dll")
    assert is_windows_crt_apiset("api-ms-win-crt-heap-l1-1-0.dll")
    assert not is_windows_crt_apiset("zlib1.dll")
    assert not is_windows_crt_apiset("api-ms-win-other-runtime-l1-1-0.dll")
    assert not is_windows_crt_apiset("api-ms-win-crt-runtime-l1-1-0.dll/escape")
    with tempfile.TemporaryDirectory(prefix="vix-distribution-contract-") as temporary:
        fixture = Path(temporary)
        write(fixture / "vix")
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
        assert (output / "lib/libvix_fixture.a").is_file()
        assert (output / "lib/vix_fixture.lib").is_file()
        assert not (output / "bin/vix-installer").exists()
        for target in targets:
            assert (output / "target-sdks" / target / "share/vix/target-sdk.toml").is_file()
        mismatch = assemble(root, fixture, fixture / "mismatch", "3.0.1")
        assert mismatch.returncode != 0 and "identity does not match" in mismatch.stderr
        stale = assemble(root, fixture, output, "3.0.0")
        assert stale.returncode != 0 and "must not exist" in stale.stderr


if __name__ == "__main__":
    main()
