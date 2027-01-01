#!/usr/bin/env python3
"""Generate bootstrap reference data from committed native manifests.

Maintainer preparation only: requires an explicitly supplied development Seed
and Launcher, Git and Python. The generated entrypoint and recipes do not use
these preparation dependencies. No source graph or tool policy is kept here.
The output is a new private candidate directory, never a publication.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

import prepare_bootstrap_sources as sources


def reference_directory(source: Path, variant: str, names: list[str]) -> Path:
    metadata = source
    for part in ("bootstrap", "reference", variant):
        metadata /= part
        if metadata.is_symlink() or (metadata.exists() and not metadata.is_dir()):
            raise ValueError("bootstrap reference metadata must use ordinary source directories")
        metadata.mkdir(exist_ok=True)
    declared = {*names, "reference.json"}
    if any(path.name not in declared or path.is_symlink() or not path.is_file()
           for path in metadata.iterdir()):
        raise ValueError("bootstrap reference metadata contains undeclared entries")
    return metadata


def preserved_inputs(origin: dict, variant: str, names: list[str]) -> dict:
    replaced = {(Path("bootstrap/reference") / variant / name).as_posix()
                for name in [*names, "reference.json"]}
    return dict(origin, files=[item for item in origin["files"] if item["path"] not in replaced])


def unique_fields(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate bootstrap reference field")
        result[name] = value
    return result


def read_reference(directory: Path) -> dict:
    metadata = directory / "reference.json"
    size = metadata.lstat().st_size
    if size > 65536:
        raise ValueError("bootstrap reference metadata exceeds its byte budget")
    identity = sources.digest(metadata, size)
    with metadata.open("rb") as stream:
        data = stream.read(65537)
    if hashlib.sha256(data).hexdigest() != identity:
        raise ValueError("bootstrap reference metadata changed during admission")
    value = json.loads(data, object_pairs_hook=unique_fields)
    fields = {"format", "revision", "variant", "repositories", "files", "declared_host", "manifest_format", "root_order"}
    if (not isinstance(value, dict) or set(value) != fields or type(value["format"]) is not int or value["format"] != 1 or
            not isinstance(value["revision"], str) or not re.fullmatch(r"[0-9a-f]{40}", value["revision"]) or
            not isinstance(value["variant"], str) or not isinstance(value["declared_host"], str) or
            not 0 < len(value["declared_host"]) <= 256 or type(value["manifest_format"]) is not int or
            value["manifest_format"] not in (1, 2) or not isinstance(value["root_order"], list) or
            not 0 < len(value["root_order"]) <= 32 or
            any(not isinstance(root, str) or not 0 < len(root) <= 256 or "\0" in root for root in value["root_order"]) or
            len(set(value["root_order"])) != len(value["root_order"])):
        raise ValueError("unsupported bootstrap reference metadata contract")
    names = sources.bootstrap_input_names(value["variant"])
    if not isinstance(value["files"], dict) or set(value["files"]) != set(names):
        raise ValueError("bootstrap reference requires its exact native recipe/entrypoint set")
    repositories = value["repositories"]
    if not isinstance(repositories, list) or not 0 < len(repositories) <= 4096:
        raise ValueError("bootstrap reference repository inventory is absent or excessive")
    paths = set()
    for repository in repositories:
        if (not isinstance(repository, dict) or set(repository) != {"path", "revision"} or
                not isinstance(repository["revision"], str) or not re.fullmatch(r"[0-9a-f]{40}", repository["revision"])):
            raise ValueError("bootstrap reference repository identity is invalid")
        path = repository["path"]
        if path != ".":
            sources.source_path(path)
        if path in paths:
            raise ValueError("bootstrap reference repository paths are duplicated")
        paths.add(path)
    if {"path": ".", "revision": value["revision"]} not in repositories:
        raise ValueError("bootstrap reference root repository identity differs")
    for name, record in value["files"].items():
        if (not isinstance(record, dict) or set(record) != {"bytes", "sha256"} or
                type(record["bytes"]) is not int or not 0 <= record["bytes"] <= sources.MAX_FILE_BYTES or
                not isinstance(record["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])):
            raise ValueError("bootstrap reference file identity is invalid")
        if sources.digest(directory / name, record["bytes"]) != record["sha256"]:
            raise ValueError("bootstrap reference content differs: " + name)
    return value


def inspect_recipe(launcher: Path, recipe: Path) -> dict:
    # Read the shared native decoder's bounded data view. This is not a second
    # recipe parser or a reimplementation of Engine's tool-root ordering.
    with tempfile.TemporaryFile() as stream:
        sources.run_bootstrap_tool([str(launcher), "inspect", str(recipe)], stdout=stream)
        stream.seek(0)
        data = stream.read(65537)
    if len(data) > 65536:
        raise ValueError("bootstrap recipe inspection exceeds its metadata budget")
    value = json.loads(data)
    fields = {"format", "declared_host", "variant", "manifest_format", "roots"}
    if (not isinstance(value, dict) or set(value) != fields or type(value["format"]) is not int or
            value["format"] != 1 or type(value["manifest_format"]) is not int or value["manifest_format"] not in (1, 2) or
            not isinstance(value["declared_host"], str) or not 0 < len(value["declared_host"]) <= 256 or
            not isinstance(value["variant"], str) or not isinstance(value["roots"], list) or
            not 0 < len(value["roots"]) <= 32 or
            any(not isinstance(root, str) or not 0 < len(root) <= 256 or "\0" in root for root in value["roots"]) or
            len(set(value["roots"])) != len(value["roots"])):
        raise ValueError("bootstrap recipe inspection has an unsupported data contract")
    return value


def prepare(repository: Path, revision: str, output: Path, seed: Path,
            launcher: Path, roots: list[str], variant: str, jobs: int) -> Path:
    names = sources.bootstrap_input_names(variant)
    if type(jobs) is not int or jobs < 1:
        raise ValueError("bootstrap preparation requires a positive worker limit")
    repository = repository.resolve(strict=True)
    output = output.absolute()
    if output.resolve().is_relative_to(repository) or repository.is_relative_to(output.resolve()):
        raise ValueError("bootstrap reference output must be separate from the repository")
    if output.exists() or output.is_symlink():
        raise ValueError("bootstrap reference output already exists")
    seed, launcher = seed.resolve(strict=True), launcher.resolve(strict=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".vix-reference-", dir=output.parent) as temporary:
        stage = Path(temporary)
        source = stage / "sources"
        origin = sources.snapshot(repository, revision, source)
        sources.verify_sources(source, origin)
        metadata = reference_directory(source, variant, names)
        declared = {*names, "reference.json"}
        # Declare the complete namespace before Engine observes any inputs.
        # Only these generated metadata files may change afterwards. They must
        # not be compilation inputs: the post-generation Launcher checks below
        # reject such a cycle without weakening any recipe/source observation.
        for name in declared:
            (metadata / name).write_bytes(b"Generated bootstrap metadata placeholder.\n")
        exported = stage / "exported"
        exported.mkdir()
        sources.export_bootstrap_inputs(source, exported, seed, roots, variant, jobs)
        records = {}
        for name in names:
            path = exported / name
            if path.is_symlink() or not path.is_file() or path.stat().st_size > sources.MAX_FILE_BYTES:
                raise ValueError("bootstrap reference exporter produced an invalid metadata file")
            records[name] = {"bytes": path.stat().st_size, "sha256": sources.digest(path)}
            shutil.copyfile(path, metadata / name)
        seed_info, launcher_info = (inspect_recipe(launcher, metadata / name) for name in names[:2])
        if seed_info != launcher_info or seed_info["variant"] != variant:
            raise ValueError("bootstrap recipe host, format, variant or tool-root order differs")
        reference = {"format": 1, "revision": origin["revision"], "variant": variant,
                     "repositories": origin["repositories"], "files": records,
                     "declared_host": seed_info["declared_host"],
                     "manifest_format": seed_info["manifest_format"], "root_order": seed_info["roots"]}
        sources.write_json(metadata / "reference.json", reference)
        # Preserve every committed input except the explicitly regenerated data.
        preserved = preserved_inputs(origin, variant, names)
        sources.verify_sources(source, preserved)
        for index, name in enumerate(names[:2]):
            command = [str(launcher), "resolve", str(metadata / name), str(source),
                       str(stage / f"validate-{index}")]
            for root in roots:
                command += ["--root", root]
            sources.run_bootstrap_tool(command)
        sources.verify_sources(source, preserved)
        candidate = stage / "candidate"
        candidate.mkdir()
        for name in declared:
            source_file = metadata / name
            destination = candidate / name
            shutil.copyfile(source_file, destination)
            if sources.digest(source_file) != sources.digest(destination):
                raise ValueError("bootstrap reference changed during candidate staging")
            if name in records and sources.digest(destination) != records[name]["sha256"]:
                raise ValueError("bootstrap reference changed after Launcher validation")
        if json.loads((candidate / "reference.json").read_text(encoding="utf-8")) != reference:
            raise ValueError("bootstrap reference identity changed during validation")
        if output.exists() or output.is_symlink():
            raise ValueError("bootstrap reference destination appeared during preparation")
        candidate.rename(output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", required=True, type=Path)
    parser.add_argument("--launcher", required=True, type=Path)
    parser.add_argument("--tool-root", action="append", required=True, metavar="NAME=DIRECTORY")
    parser.add_argument("--variant", required=True)
    parser.add_argument("--jobs", type=int, default=1)
    options = parser.parse_args()
    prepare(options.repository, options.revision, options.output, options.seed,
            options.launcher, options.tool_root, options.variant, options.jobs)


if __name__ == "__main__":
    main()
