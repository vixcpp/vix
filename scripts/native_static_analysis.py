#!/usr/bin/env python3
"""Run the existing Clang-Tidy policy against real Engine command evidence."""

import argparse
import json
from pathlib import Path
import re
import sys

import native_qualification as native


def analyze(directory: Path, clang_tidy: Path, jobs: int,
            targets=("sdk-core", "cli::cli", "cli::installer", "cli::release-tool"),
            prefixes=("domains/concurrency/", "domains/files/", "domains/process/", "domains/network/", "modules/cli/")) -> None:
    directory = directory.resolve(strict=True)
    source, _ = native.context(directory)
    clang_tidy = clang_tidy.resolve(strict=True)
    if not targets or not prefixes:
        raise ValueError("native analysis requires explicit targets and source ownership")
    owners = "|".join(re.escape(prefix.rstrip("/")) for prefix in (*prefixes, "standard/"))
    # Reference Seed builds the current Seed. Only the current frontend owns
    # the optional command-evidence API; no historical CLI/SDK is consulted.
    seed = native.build(directory, "bootstrap::seed", "release", jobs)["artifacts"]["bootstrap::seed"]
    evidence = directory / "evidence/static-analysis"
    evidence.mkdir(parents=True, exist_ok=False)
    reviewed = set()
    results = []
    for target in targets:
        label = target.replace("::", "-")
        command_directory = evidence / label
        command_directory.mkdir()
        database = command_directory / "compile_commands.json"
        native.execute([seed, source, "--target", target, "--profile", "debug", "--jobs",
                        native.resource_check(jobs), "--compilation-database", database],
                       directory, command_directory / "build.log", jobs)
        with database.open("rb") as stream:
            data = stream.read(native.MAX_JSON + 1)
        if len(data) > native.MAX_JSON:
            raise ValueError("native analysis command database exceeds its byte budget")
        commands = json.loads(data, object_pairs_hook=native.bootstrap.references.unique_fields)
        if not isinstance(commands, list) or not 0 < len(commands) <= 100000:
            raise ValueError("native analysis requires bounded, nonempty compilation evidence")
        selected = []
        for command in commands:
            if not isinstance(command, dict) or not isinstance(command.get("file"), str):
                raise ValueError("native analysis command evidence lacks its source identity")
            file = Path(command["file"]).resolve(strict=True)
            if not file.is_relative_to(source):
                raise ValueError("native analysis source escapes the isolated native workspace")
            relative = file.relative_to(source).as_posix()
            # The same source can have different definitions/requirements in
            # the CLI and release tools. Do not discard a distinct context.
            identity = (file, json.dumps(command, sort_keys=True))
            foundation = relative.startswith(("domains/concurrency/", "domains/files/", "domains/process/", "domains/network/"))
            if relative.startswith(prefixes) and identity not in reviewed:
                selected.append((file, foundation))
                reviewed.add(identity)
        if not selected:
            raise ValueError("native analysis selected no current first-party translation units: " + target)
        for index, (file, foundation) in enumerate(selected):
            arguments = [clang_tidy, "-p", command_directory,
                         "--header-filter=.*(" + owners + ")/.*",
                         "--system-headers=false"]
            if foundation:
                arguments.append("--warnings-as-errors=*")
            log = command_directory / (str(index) + ".log")
            text = native.execute([*arguments, file], source, log, 1)
            if re.search(r"(?:" + owners + r")/[^\r\n]*:[0-9]+:[0-9]+: (?:warning|error):", text.replace("\\", "/")):
                raise ValueError("Clang-Tidy reported a first-party diagnostic: " + str(log))
        results.append(dict(target=target, reviewed=len(selected), status="PASS"))
    native.sources.write_json(evidence / "results.json", dict(status="PASS", results=results,
        scope="Current native Foundation and CLI/distribution translation units and their first-party headers; no CMake configuration or alternate source graph."))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--clang-tidy", required=True, type=Path)
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    options = parser.parse_args()
    analyze(options.directory, options.clang_tidy, options.jobs)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        print("native static analysis: " + str(error), file=sys.stderr)
        raise SystemExit(1)
