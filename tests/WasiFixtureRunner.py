"""Host adapter for declared WASI tests; it never builds or acquires tools."""

import argparse
from contextlib import nullcontext
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def run(arguments):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preopen-workspace", action="store_true")
    parser.add_argument("--require-version")
    parser.add_argument("--runtime-argument", action="append", default=[])
    parser.add_argument("artifact", type=Path)
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    options = parser.parse_args(arguments)
    if not options.artifact.is_file():
        raise ValueError("WASI test artifact is missing: " + str(options.artifact))
    runtime = os.environ.get("VIX_WASMTIME_EXECUTABLE", "wasmtime")
    if not runtime or "\0" in runtime:
        raise ValueError("VIX_WASMTIME_EXECUTABLE must identify an available host runtime")
    if options.require_version:
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", options.require_version):
            raise ValueError("invalid required Wasmtime version")
        version = subprocess.run([runtime, "--version"], capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", timeout=15, check=False)
        if version.returncode != 0 or not re.match(
                r"^wasmtime " + re.escape(options.require_version) + r"(?:\s|$)", version.stdout):
            raise ValueError("WASI fixture requires Wasmtime " + options.require_version +
                             "; observed: " + (version.stdout + version.stderr)[:4096].strip())
    # Each invocation owns its preopen. Parallel tests cannot mutate each
    # other's filesystem, and an invocation never grants the source directory.
    directory = tempfile.TemporaryDirectory(prefix="vix WASI preopen ") if options.preopen_workspace else nullcontext()
    with directory as preopen:
        command = [runtime, "run", *options.runtime_argument]
        if preopen is not None:
            command.extend(["--dir", str(preopen) + "::/workspace"])
        command.extend([str(options.artifact), *options.arguments])
        # Keep this child in Engine's process group. Its timeout/cancellation
        # applies to the runtime as well as this adapter; streams are inherited.
        result = subprocess.run(command, check=False)
        return result.returncode if result.returncode >= 0 else 128 - result.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(run(sys.argv[1:]))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("WASI test runner: " + str(error), file=sys.stderr)
        raise SystemExit(2)
