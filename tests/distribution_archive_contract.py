#!/usr/bin/env python3
"""Check the actual release archive writer against the bounded native reader."""

import argparse
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> None:
    require(sys.version_info >= (3, 11), "archive interoperability tests require Python 3.11 or newer")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader", required=True, type=Path)
    arguments = parser.parse_args()
    reader = arguments.reader.resolve(strict=True)
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "scripts"))
    from build_complete_host import archive_tree

    with tempfile.TemporaryDirectory(prefix="vix archive writer ") as temporary:
        workspace = Path(temporary)
        tree = workspace / "input"
        contents = {
            "bin/vix.exe": b"native executable fixture\x00original bytes\n",
            "include/header with spaces.hpp": b"spaced header\n",
            "include/\u00e9 header.hpp": b"Unicode header\n",
            "include/" + "generated-" * 13 + ".hpp": b"long PAX path\n",
            "share/vix/distribution/empty": b"",
        }
        for name, data in contents.items():
            file = tree / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
            if os.name != "nt":
                file.chmod(0o755 if name.startswith("bin/") else 0o644)
        for extension in ("zip", "tar.gz"):
            archive = workspace / ("release with spaces." + extension)
            archive_tree(tree, archive, 0)
            output = workspace / ("extracted-" + extension)
            result = subprocess.run([str(reader), "--extract", extension, str(archive), str(output)],
                                    text=True, capture_output=True, timeout=30, check=False)
            require(result.returncode == 0, f"{extension} writer/reader mismatch: {result.stderr}")
            actual = {path.relative_to(output).as_posix(): path.read_bytes()
                      for path in output.rglob("*") if path.is_file()}
            require(actual == contents, f"{extension} extraction changed the inventory or payloads")
            require(not result.stdout, "archive extraction produced unexpected implicit output")
            if os.name != "nt":
                require(bool((output / "bin/vix.exe").stat().st_mode & stat.S_IXUSR),
                        f"{extension} discarded executable permissions")

        # Symlink creation on Windows requires an explicitly authorized host
        # capability. This POSIX check exercises actual directory/long PAX
        # link targets without treating it as Windows execution qualification.
        if os.name != "nt":
            target = "include/" + "generated-" * 13 + ".hpp"
            (tree / "long-link").symlink_to(target)
            (tree / "headers").symlink_to("include", target_is_directory=True)
            archive = workspace / "links.tar.gz"
            archive_tree(tree, archive, 0)
            output = workspace / "linked-output"
            result = subprocess.run([str(reader), "--extract", "tar.gz", str(archive), str(output)],
                                    text=True, capture_output=True, timeout=30, check=False)
            require(result.returncode == 0, f"TAR writer/reader link mismatch: {result.stderr}")
            require((output / "long-link").read_bytes() == contents[target], "PAX long link target changed")
            require((output / "headers/\u00e9 header.hpp").read_bytes() == contents["include/\u00e9 header.hpp"],
                    "directory link did not preserve its in-tree target")
            try:
                archive_tree(tree, workspace / "unsupported-links.zip", 0)
            except ValueError as error:
                require("symbolic link" in str(error), "ZIP link rejection had an unrelated cause")
            else:
                raise RuntimeError("Windows ZIP producer accepted a symbolic link outside its declared profile")


if __name__ == "__main__":
    main()
