#!/usr/bin/env python3
"""Orchestrate isolated native qualification; Engine owns every build decision.

Preparation uses Git/Python explicitly. The prepared source bootstrap itself
retains its system-toolchain-only entrypoint. No installed Vix, CMake fallback,
manifest parser, scheduler or package resolver is implemented here.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import bootstrap_reference_seed as bootstrap

sources = bootstrap.sources
MAX_JSON = 128 * 1024 * 1024


def resource_check(jobs: int) -> int:
    if type(jobs) is not int or jobs not in (1, 2):
        raise ValueError("qualification requires one or two compiler jobs")
    memory = Path("/proc/meminfo")
    if memory.exists():
        available = re.search(r"^MemAvailable:\s+(\d+)\s+kB$", memory.read_text(), re.M)
        if available is None or int(available[1]) < 4 * 1024 * 1024:
            raise ValueError("heavy qualification deferred: less than 4 GiB available memory")
    if hasattr(os, "getloadavg") and os.getloadavg()[0] >= 4:
        return 1
    return jobs


def bounded_json(path: Path) -> dict:
    with path.open("rb") as stream:
        data = stream.read(MAX_JSON + 1)
    if len(data) > MAX_JSON:
        raise ValueError("qualification metadata exceeds its byte budget")
    value = json.loads(data, object_pairs_hook=bootstrap.references.unique_fields)
    if not isinstance(value, dict):
        raise ValueError("qualification metadata must be an object")
    return value


def execute(command: list, directory: Path, log: Path, jobs=1) -> str:
    resource_check(jobs)
    with log.open("xb") as stream:
        result = subprocess.run(list(map(str, command)), cwd=directory, stdout=stream,
                                stderr=subprocess.STDOUT, check=False)
    # Logs remain complete on disk; bounded tails keep diagnostics usable.
    with log.open("rb") as stream:
        stream.seek(max(0, log.stat().st_size - MAX_JSON))
        text = stream.read(MAX_JSON).decode("utf-8", errors="replace")
    if result.returncode:
        raise ValueError(f"native qualification failed ({result.returncode}); evidence: {log}\n" + text[-8192:])
    return text


def copy_provider(prefix: Path, destination: Path) -> None:
    """Materialize an explicitly prepared OpenSSL provider, never acquire one."""
    prefix = prefix.resolve(strict=True)
    if destination.exists() or destination.is_symlink():
        raise ValueError("native provider destination already exists")
    headers = prefix / "include/openssl"
    libraries = [prefix / "lib" / name for name in
                 (("libcrypto.lib", "libssl.lib") if os.name == "nt" else ("libcrypto.a", "libssl.a"))]
    license_file = next((prefix / name for name in ("LICENSE.txt", "LICENSE", "share/doc/openssl/LICENSE.txt")
                         if (prefix / name).is_file()), None)
    if not headers.is_dir() or not all(path.is_file() for path in libraries) or license_file is None:
        raise ValueError("prepared OpenSSL requires target headers, static libraries and its upstream license")
    records = []
    files = [(path, Path("include/openssl") / path.relative_to(headers))
             for path in sorted(headers.rglob("*")) if path.is_file()]
    files += [(path, Path("lib") / path.name) for path in libraries]
    files += [(license_file, Path("LICENSE.txt"))]
    if len(files) > 10000:
        raise ValueError("prepared OpenSSL file inventory is excessive")
    for path, relative in files:
        if path.is_symlink() or not path.resolve().is_relative_to(prefix):
            raise ValueError("prepared OpenSSL inputs must remain ordinary files inside their explicit prefix")
        size = path.stat().st_size
        digest = sources.digest(path, size)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        if sources.digest(path, size) != digest or sources.digest(target, size) != digest:
            raise ValueError("prepared OpenSSL changed while materializing qualification inputs")
        records.append(dict(path=relative.as_posix(), bytes=size, sha256=digest))
    sources.write_json(destination / "qualification-provider.json", {"format": 1, "files": records})


def prepare(repository: Path, revision: str, reference: Path, output: Path,
            tool_roots: list[str], openssl: Path | None) -> None:
    repository = repository.resolve(strict=True)
    output = output.absolute()
    if output.exists() or output.is_symlink() or output.resolve().is_relative_to(repository):
        raise ValueError("qualification output must be a new directory outside the repository")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".vix-native-qualification-", dir=output.parent) as temporary:
        stage = Path(temporary)
        seed = bootstrap.build(repository, reference, stage / "reference-seed", tool_roots)
        source = stage / "sources"
        origin = sources.snapshot(repository, revision, source)
        sources.verify_sources(source, origin)
        if openssl is not None:
            copy_provider(openssl, source / "third_party/openssl/local")
        sources.write_json(stage / "qualification.json", {"format": 1, "revision": origin["revision"],
            "repositories": origin["repositories"], "seed_sha256": sources.digest(seed),
            "source_inventory": "source-inventory.json"})
        sources.write_json(stage / "source-inventory.json", origin)
        stage.rename(output)


def context(directory: Path) -> tuple[Path, Path]:
    directory = directory.resolve(strict=True)
    value = bounded_json(directory / "qualification.json")
    seed = directory / "reference-seed" / ("vix-seed.exe" if os.name == "nt" else "vix-seed")
    if value.get("format") != 1 or sources.digest(seed) != value.get("seed_sha256"):
        raise ValueError("native qualification Seed differs from its verified reference build")
    return directory / "sources", seed


def build(directory: Path, target: str, profile: str, jobs: int) -> dict:
    source, seed = context(directory)
    jobs = resource_check(jobs)
    with tempfile.TemporaryDirectory(prefix=".native-build-", dir=directory) as temporary:
        log = Path(temporary) / "build.log"
        text = execute([seed, source, "--target", target, "--profile", profile, "--jobs", jobs], directory, log, jobs)
        artifacts = {}
        for line in text.splitlines():
            match = re.fullmatch(r"Artifact \[([^\]]+)\]: (.+)", line)
            if match:
                path = Path(match[2]).resolve(strict=True)
                if not path.is_relative_to(source / ".vix"):
                    raise ValueError("native build returned an artifact outside its owned context")
                artifacts[match[1]] = str(path)
        if target not in artifacts:
            raise ValueError("native build did not publish the requested artifact")
        match = re.search(r"^Tasks executed: (\d+)$", text, re.M)
        if match is None:
            raise ValueError("native build did not return complete task statistics")
        result = dict(format=1, target=target, profile=profile, artifacts=artifacts, tasks=int(match[1]))
        evidence = directory / "evidence"
        evidence.mkdir(exist_ok=True)
        name = hashlib.sha256((target + "/" + profile).encode()).hexdigest()
        shutil.copyfile(log, evidence / (name + ".log"))
        sources.write_json(evidence / (name + ".json"), result)
        return result


def configure(directory: Path, selections: list[str], tests: str, ipo: str | None, jobs: int) -> None:
    source, _ = context(directory)
    tool = build(directory, "cli::qualification-config", "release", jobs)["artifacts"]["cli::qualification-config"]
    command = [tool, str(source), "--documents", "--tests=" + tests, *selections]
    if ipo is not None:
        command.append("--ipo=" + ipo)
    # Typed interpretation is entirely performed by the common native model.
    with tempfile.TemporaryFile() as stream:
        subprocess.run(command, cwd=directory, stdout=stream, check=True)
        stream.seek(0)
        data = stream.read(MAX_JSON + 1)
    if len(data) > MAX_JSON:
        raise ValueError("qualification projection exceeds its byte budget")
    projected = json.loads(data, object_pairs_hook=bootstrap.references.unique_fields)
    if set(projected) != {"format", "documents"} or projected["format"] != 1:
        raise ValueError("unsupported qualification projection")
    files = {}
    for document in projected["documents"]:
        if set(document) != {"path", "manifest"} or not isinstance(document["manifest"], str):
            raise ValueError("invalid qualification document")
        relative = sources.source_path(document["path"])
        if relative.name != "vix.toml" or relative.as_posix() in files:
            raise ValueError("duplicate or nonmanifest qualification destination")
        target = source.joinpath(*relative.parts)
        if target.is_symlink() or not target.resolve(strict=True).is_relative_to(source):
            raise ValueError("qualification manifest escapes its isolated source copy")
        files[relative.as_posix()] = document["manifest"].encode("utf-8")
    # Validate the entire output set before changing any file. This is an owned
    # disposable qualification copy, never a maintainer working tree.
    for relative, content in files.items():
        (source / relative).write_bytes(content)
    sources.write_json(directory / "projection.json", {"format": 1, "selections": selections,
        "tests": tests, "ipo": ipo, "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    preparation = actions.add_parser("prepare")
    preparation.add_argument("--repository", type=Path, required=True)
    preparation.add_argument("--revision", required=True)
    preparation.add_argument("--reference", type=Path, required=True)
    preparation.add_argument("--output", type=Path, required=True)
    preparation.add_argument("--tool-root", action="append", required=True)
    preparation.add_argument("--openssl", type=Path)
    for action in ("build", "configure"):
        command = actions.add_parser(action)
        command.add_argument("--directory", type=Path, required=True)
        command.add_argument("--jobs", type=int, choices=(1, 2), default=2)
        if action == "build":
            command.add_argument("--target", required=True)
            command.add_argument("--profile", choices=("debug", "release"), default="release")
        else:
            command.add_argument("--member", action="append", default=[])
            command.add_argument("--tests", choices=("all", "compiled", "commands"), default="all")
            command.add_argument("--ipo", choices=("on", "off"))
    options = parser.parse_args()
    if options.action == "prepare":
        prepare(options.repository, options.revision, options.reference, options.output, options.tool_root, options.openssl)
    elif options.action == "build":
        print(json.dumps(build(options.directory, options.target, options.profile, options.jobs), sort_keys=True))
    else:
        configure(options.directory, options.member, options.tests, options.ipo, options.jobs)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("native qualification: " + str(error), file=sys.stderr)
        raise SystemExit(1)
