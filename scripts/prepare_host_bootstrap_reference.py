#!/usr/bin/env python3
"""Prepare reference data on a new host through independent Engine packages.

This is an explicit maintainer preparation operation, not a bootstrap fallback.
CMake consumes the existing source packages; the Seed frontend is unchanged.
Engine then owns all native builds and recipe/entrypoint generation. The
prepared source bootstrap never invokes this script or its external build tools.
"""

import argparse
import os
from pathlib import Path
import shutil
import tempfile

import native_qualification as native
import native_source_package_qualification as consumers
import prepare_bootstrap_reference as references


def prepare(repository: Path, revision: str, archive: Path, identity: str,
            output: Path, variant: str, roots: list[str], cmake: Path, jobs: int) -> dict:
    native.sources.bootstrap_input_names(variant)
    repository = repository.resolve(strict=True)
    revision = native.sources.git(repository, "rev-parse", "--verify", revision + "^{commit}").decode().strip()
    output = output.absolute()
    if output.exists() or output.is_symlink() or output.resolve().is_relative_to(repository):
        raise ValueError("host reference preparation requires a new output outside its source checkout")
    native.resource_check(jobs)
    output.parent.mkdir(parents=True, exist_ok=True)
    # Keep complete failed-operation logs for diagnosis, without publishing a
    # reference success record or replacing any previously accepted profile.
    work = Path(tempfile.mkdtemp(prefix="host-reference-", dir=output.parent))
    _, packages = consumers.extract_candidates(archive, identity, work / "packages", revision)
    source = work / "sources"
    inventory = native.sources.snapshot(repository, revision, source)
    cmake = cmake.resolve(strict=True)
    installed = work / "installed"
    order = consumers.install_candidates(packages, "engine", installed, cmake, work, "release", jobs)
    external = work / "external-seed"
    native.execute([cmake, "-S", source / "tests/seed_engine_consumer", "-B", external, "-G", "Ninja",
                    "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_PREFIX_PATH=" + str(installed),
                    "-DVIX_SOURCE_ROOT=" + str(source)], work, work / "seed-configure.log", jobs)
    native.execute([cmake, "--build", external, "--config", "Release", "--parallel", native.resource_check(jobs)],
                   work, work / "seed-build.log", jobs)
    executable = external / ("seed_consumer.exe" if os.name == "nt" else "seed_consumer")
    bootstrap = work / "reference-seed"
    bootstrap.mkdir()
    seed = bootstrap / ("vix-seed.exe" if os.name == "nt" else "vix-seed")
    shutil.copyfile(executable, seed)
    seed.chmod(0o755)
    native.sources.write_json(work / "qualification.json", dict(format=1, revision=revision,
        repositories=inventory["repositories"], seed_sha256=native.sources.digest(seed)))
    native.sources.write_json(work / "source-inventory.json", inventory)
    native_seed = Path(native.build(work, "bootstrap::seed", "release", jobs)["artifacts"]["bootstrap::seed"])
    launcher = Path(native.build(work, "bootstrap::launcher", "release", jobs)["artifacts"]["bootstrap::launcher"])
    native.sources.verify_sources(source, inventory)
    references.prepare(repository, revision, output, native_seed, launcher, roots, variant, jobs)
    reference = references.read_reference(output)
    result = dict(format=1, status="PASS", revision=revision, variant=variant,
                  source_packages_sha256=identity, package_order=order,
                  seed_sha256=native.sources.digest(native_seed), launcher_sha256=native.sources.digest(launcher),
                  reference=reference, evidence=str(work),
                  scope="Actual host reference preparation and local recipe resolution; compiler-only bootstrap and complete suites require separate qualification")
    native.sources.write_json(work / "result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("--packages-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--variant", required=True)
    parser.add_argument("--tool-root", action="append", required=True)
    parser.add_argument("--cmake", type=Path, required=True)
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    prepare(args.repository, args.revision, args.packages, args.packages_sha256,
            args.output, args.variant, args.tool_root, args.cmake, args.jobs)


if __name__ == "__main__":
    main()
