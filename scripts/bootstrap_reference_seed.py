#!/usr/bin/env python3
"""Build a local reference Seed from authenticated, Engine-generated data.

CI/maintainer orchestration: Git/Python acquire a verified immutable reference
copy before bootstrap. Stage 0, Launcher resolution and Seed construction use
only the declared system toolchain. Prepared source archives retain their
direct, Git/Python-free entrypoint. Authenticate the reference directory before
invoking this tool; recipes are trusted instructions, not a sandbox.
"""

import argparse
import os
from pathlib import Path
import shutil
import tempfile

import prepare_bootstrap_reference as references

sources = references.sources


def unique_output(root: Path, name: str) -> Path:
    found = []
    entries = 0
    for directory, directories, files in os.walk(root, followlinks=False):
        entries += len(directories) + len(files)
        if entries > 400000:
            raise ValueError("bootstrap output exceeds its inspection entry budget")
        if name in files:
            path = Path(directory) / name
            if path.is_symlink() or not path.is_file():
                raise ValueError("bootstrap output is not a regular file: " + name)
            found.append(path)
    if len(found) != 1:
        raise ValueError("bootstrap requires exactly one produced " + name)
    return found[0]


def build(repository: Path, reference_directory: Path, output: Path,
          tool_roots: list[str]) -> Path:
    repository = repository.resolve(strict=True)
    reference_directory = reference_directory.resolve(strict=True)
    reference = references.read_reference(reference_directory)
    names = sources.bootstrap_input_names(reference["variant"])
    roots = {}
    for binding in tool_roots:
        name, separator, value = binding.partition("=")
        if not separator or not value or name in roots:
            raise ValueError("bootstrap tool roots require distinct NAME=DIRECTORY bindings")
        path = Path(value).resolve(strict=True)
        if not path.is_dir():
            raise ValueError("bootstrap tool root is not a directory")
        roots[name] = str(path)
    if set(roots) != set(reference["root_order"]):
        raise ValueError("bootstrap tool roots differ from the Engine-generated reference")
    output = output.absolute()
    if output.resolve().is_relative_to(repository) or repository.is_relative_to(output.resolve()):
        raise ValueError("reference Seed output must be separate from the repository")
    if output.exists() or output.is_symlink():
        raise ValueError("reference Seed output already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".vix-reference-seed-", dir=output.parent) as temporary:
        stage = Path(temporary)
        source = stage / "sources"
        origin = sources.snapshot(repository, reference["revision"], source)
        if (origin["revision"] != reference["revision"] or
                sorted(origin["repositories"], key=lambda item: item["path"]) !=
                sorted(reference["repositories"], key=lambda item: item["path"])):
            raise ValueError("reference source repository revisions differ")
        sources.verify_sources(source, origin)
        metadata = references.reference_directory(source, reference["variant"], names)
        for name in [*names, "reference.json"]:
            shutil.copyfile(reference_directory / name, metadata / name)
        if references.read_reference(metadata) != reference:
            raise ValueError("bootstrap reference changed during source staging")
        preserved = references.preserved_inputs(origin, reference["variant"], names)
        sources.verify_sources(source, preserved)
        stage0 = stage / "stage0"
        stage0.mkdir()
        shell = shutil.which("powershell.exe" if os.name == "nt" else "sh")
        if shell is None:
            raise ValueError("the declared bootstrap entrypoint shell is unavailable")
        command = [shell]
        if os.name == "nt":
            # Respect the caller's existing execution policy; never bypass it.
            command += ["-NoProfile", "-File"]
        command += [str(metadata / names[2]), str(source), str(stage0)]
        command += [roots[name] for name in reference["root_order"]]
        sources.run_bootstrap_tool(command)
        launcher = unique_output(stage0, "vix-bootstrap.exe" if os.name == "nt" else "vix-bootstrap")
        resolution = stage / "resolution"
        command = [str(launcher), "resolve", str(metadata / names[0]), str(source), str(resolution)]
        for name in reference["root_order"]:
            command += ["--root", name + "=" + roots[name]]
        sources.run_bootstrap_tool(command)
        plan = unique_output(resolution, "bootstrap.plan")
        state = stage / "seed-build"
        sources.run_bootstrap_tool([str(launcher), str(plan), str(source), str(state)])
        receipt = unique_output(state, ".bootstrap-complete")
        executable = "vix-seed.exe" if os.name == "nt" else "vix-seed"
        seed = unique_output(state, executable)
        if not seed.is_relative_to(receipt.parent):
            raise ValueError("reference Seed does not belong to its completed bootstrap operation")
        sources.verify_sources(source, preserved)
        if (source / ".vix").exists() or references.read_reference(metadata) != reference:
            raise ValueError("bootstrap modified its immutable reference source closure")
        size = seed.stat().st_size
        identity = sources.digest(seed, size)
        candidate = stage / "candidate"
        candidate.mkdir()
        copied = candidate / executable
        shutil.copy2(seed, copied)
        if sources.digest(copied, size) != identity:
            raise ValueError("reference Seed changed during candidate staging")
        sources.run_bootstrap_tool([str(copied), "--help"])
        if sources.digest(copied, size) != identity:
            raise ValueError("reference Seed changed during candidate validation")
        sources.write_json(candidate / "reference-build.json", {
            "format": 1, "reference_revision": reference["revision"],
            "repositories": reference["repositories"], "variant": reference["variant"],
            "declared_host": reference["declared_host"], "root_order": reference["root_order"],
            "reference_files": reference["files"], "seed_sha256": identity,
            "plan_sha256": sources.digest(plan), "completion_sha256": sources.digest(receipt)})
        if output.exists() or output.is_symlink():
            raise ValueError("reference Seed destination appeared during preparation")
        candidate.rename(output)
    return output / executable


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--tool-root", action="append", required=True, metavar="NAME=DIRECTORY")
    options = parser.parse_args()
    build(options.repository, options.reference, options.output, options.tool_root)


if __name__ == "__main__":
    main()
