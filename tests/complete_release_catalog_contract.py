#!/usr/bin/env python3
"""Reject incomplete, inconsistent, and tampered complete release sets."""

import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile


def make_archive(path: Path, host: str, version: str, source: str,
                 executable: str, targets: list[str]) -> None:
    files = {
        f"bin/{executable}": b"fixture\n",
        "lib/cmake/Vix/VixConfig.cmake": b"fixture\n",
        "lib/cmake/Vix/VixConfigVersion.cmake":
            f'set(PACKAGE_VERSION "{version}")\n'.encode(),
        "share/vix/native-sdk-usage.json":
            json.dumps({"format": 2, "distribution": source}).encode(),
        "share/vix/release-build-info.toml":
            (f'source_sha = "{source}"\nroot = "{source}"\nhost = "{host}"\n'
             f'cli_version = "{version}"\nsdk = "{version}"\n').encode(),
    }
    for target in targets:
        files[f"target-sdks/{target}/share/vix/target-sdk.toml"] = (
            f'format = 1\nversion = "{version}"\ntarget = "{target}"\n').encode()
        files[f"target-sdks/{target}/lib/cmake/Vix/VixConfig.cmake"] = b"fixture\n"
    if path.suffix == ".zip":
        import zipfile
        # Native Windows text output may use CRLF. Identity parsing must
        # still require the exact fields while accepting native line endings.
        files = {name: (content.replace(b"\n", b"\r\n")
                        if name.endswith((".toml", ".cmake")) else content)
                 for name, content in files.items()}
        with zipfile.ZipFile(path, "w") as archive:
            for name, content in files.items():
                archive.writestr(name, content)
    else:
        with tarfile.open(path, "w:gz") as archive:
            for name, content in files.items():
                entry = tarfile.TarInfo(name)
                entry.size = len(content)
                archive.addfile(entry, io.BytesIO(content))


def main() -> None:
    root = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(root / "scripts"))
    from complete_release_catalog import digest, load_hosts, prepare
    from write_complete_candidate import inventory

    definition = load_hosts(root / "cmake/ReleaseHosts.json")
    version = "3.0.0"
    source = "a" * 40
    with tempfile.TemporaryDirectory(prefix="vix-complete-catalog-") as temporary:
        candidates = Path(temporary) / "candidates"
        candidates.mkdir()
        for host in definition["hosts"]:
            identity = host["host"]
            directory = candidates / identity
            directory.mkdir()
            archive = directory / f"vix-{identity}-{version}-distribution-{source[:12]}.{host['archive']}"
            make_archive(archive, identity, version, source, host["executable"],
                         definition["target_sdks"])
            metadata = inventory(archive, identity, version, source,
                                 host["executable"], definition["target_sdks"])
            (directory / "candidate.json").write_text(json.dumps(metadata))
        assets = Path(temporary) / "assets"
        spec = prepare(definition, candidates, version, source, "v3.0.0", "vixcpp/vix", 2,
                       assets, {"x86_64-linux-gnu": "vix-x86_64-linux-gnu-3.0.0-r2.tar.gz"})
        assert spec.count("[[artifact]]") == 5
        assert "[[component]]" not in spec
        assert 'archive = "zip"' in spec
        assert "-distribution-" not in spec
        assert 'vix-x86_64-linux-gnu-3.0.0-r2.tar.gz' in spec
        assert len(list(assets.glob("vix-*"))) == 5
        for host in definition["hosts"]:
            public_name = ("vix-x86_64-linux-gnu-3.0.0-r2.tar.gz" if host["host"] == "x86_64-linux-gnu"
                           else f"vix-{host['host']}-{version}.{host['archive']}")
            assert digest(assets / public_name) == json.loads(
                (candidates / host["host"] / "candidate.json").read_text())["sha256"]
        missing = candidates / definition["hosts"][-1]["host"]
        missing.rename(candidates / "missing")
        try:
            prepare(definition, candidates, version, source, "v3.0.0", "vixcpp/vix", 2)
        except ValueError as error:
            assert "candidate set differs" in str(error)
        else:
            raise AssertionError("missing host was accepted")
        (candidates / "missing").rename(missing)
        archive = next(missing.glob("*.tar.gz"))
        with archive.open("ab") as output:
            output.write(b"tampering")
        try:
            prepare(definition, candidates, version, source, "v3.0.0", "vixcpp/vix", 2)
        except ValueError as error:
            assert "candidate bytes differ" in str(error)
        else:
            raise AssertionError("tampered host was accepted")


if __name__ == "__main__":
    main()
