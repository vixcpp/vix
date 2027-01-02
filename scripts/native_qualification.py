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
import tomllib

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


def execute(command: list, directory: Path, log: Path, jobs=1, environment=None) -> str:
    resource_check(jobs)
    with log.open("xb") as stream:
        result = subprocess.run(list(map(str, command)), cwd=directory, stdout=stream,
                                stderr=subprocess.STDOUT, check=False, env=environment)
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
    names = ("libcrypto.lib", "libssl.lib") if os.name == "nt" else ("libcrypto.a", "libssl.a")
    layouts = {tuple((prefix / directory / name).resolve() for name in names)
               for directory in ("lib", "lib64")
               if all((prefix / directory / name).is_file() for name in names)}
    if len(layouts) != 1:
        raise ValueError("prepared OpenSSL requires target headers, static libraries and its upstream license; library layout is absent or ambiguous")
    libraries = list(next(iter(layouts)))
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
    resource_check(1)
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


def build(directory: Path, target: str, profile: str, jobs: int, *, frontend: Path | None = None) -> dict:
    source, seed = context(directory)
    frontend_identity = None
    if frontend is not None:
        seed = frontend.resolve(strict=True)
        if not seed.is_relative_to((source / ".vix").resolve(strict=True)):
            raise ValueError("qualification build frontend must be a current artifact of this isolated native workspace")
        frontend_identity = sources.digest(seed)
    jobs = resource_check(jobs)
    with tempfile.TemporaryDirectory(prefix=".native-build-", dir=directory) as temporary:
        log = Path(temporary) / "build.log"
        evidence = directory / "evidence"
        evidence.mkdir(exist_ok=True)
        name = hashlib.sha256((target + "/" + profile).encode()).hexdigest()
        try:
            text = execute([seed, source, "--target", target, "--profile", profile, "--jobs", jobs], directory, log, jobs)
            if frontend_identity is not None and sources.digest(seed) != frontend_identity:
                raise ValueError("qualification build frontend changed during execution")
        finally:
            if log.is_file():
                shutil.copyfile(log, evidence / (name + ".log"))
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
        if frontend_identity is not None:
            result.update(frontend=str(seed), frontend_sha256=frontend_identity)
        sources.write_json(evidence / (name + ".json"), result)
        return result


def configure(directory: Path, selections: list[str], tests: str, ipo: str | None, jobs: int,
              version: str | None = None, installer_trust: Path | None = None,
              installer_source: Path | None = None, test_prefix: list[str] | None = None,
              test_timeouts: dict[str, int] | None = None) -> dict[str, bytes]:
    source, _ = context(directory)
    tool = build(directory, "cli::qualification-config", "release", jobs)["artifacts"]["cli::qualification-config"]
    command = [tool, str(source), "--documents", "--tests=" + tests, *selections]
    if ipo is not None:
        command.append("--ipo=" + ipo)
    for option, value in (("release-version", version), ("installer-trust", installer_trust),
                          ("installer-source", installer_source)):
        if value is not None:
            command.append("--" + option + "=" + str(value.absolute() if isinstance(value, Path) else value))
    if test_prefix is not None:
        command.append("--test-prefix=" + json.dumps(test_prefix, ensure_ascii=False))
    if test_timeouts is not None:
        command.append("--test-timeouts=" + json.dumps(test_timeouts, ensure_ascii=False))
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
        target = source / relative
        if target.read_bytes() != content:
            target.write_bytes(content)
    sources.write_json(directory / "projection.json", {"format": 1, "selections": selections,
        "tests": tests, "ipo": ipo, "release_version": version,
        "test_prefix": test_prefix,
        "test_timeouts": test_timeouts,
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}})
    return files


def prepare_sdk(directory: Path, output: Path, profile: str, version: str, core: bool,
                compiler: str | None, c_compiler: str | None, triple: str | None,
                sysroot: Path | None, jobs: int, variant: str | None = None) -> None:
    source, _ = context(directory)
    with (source / "packages/sdk/prepare.toml").open("rb") as stream:
        exports = tomllib.load(stream)
    if (set(exports) != {"format", "variants"} or type(exports["format"]) is not int or exports["format"] != 2 or
            not isinstance(exports["variants"], dict) or not 0 < len(exports["variants"]) <= 32):
        raise ValueError("unsupported native SDK alias inventory")
    # This specification contains export bindings, never source/compile rules.
    # The existing release tool validates public names against its SDK contract
    # and executes Engine's common target resolution/build/publication path.
    name = variant or ("core" if core else "complete")
    if core and variant is not None:
        raise ValueError("select one explicit SDK variant")
    declaration = exports["variants"].get(name)
    if (not isinstance(declaration, dict) or not {"target", "components"} <= set(declaration) or
            set(declaration) - {"target", "components", "compatibility-targets"}):
        raise ValueError("unknown or invalid native SDK export variant: " + name)
    components = declaration["components"]
    target = declaration["target"]
    if (not isinstance(target, str) or not isinstance(components, dict) or not components or
            any(not isinstance(name, str) or not isinstance(value, str) for name, value in components.items())):
        raise ValueError("invalid native SDK export bindings")
    compatibility = declaration.get("compatibility-targets", {})
    if (not isinstance(compatibility, dict) or len(compatibility) > 128 or
            any(not isinstance(name, str) or not isinstance(value, str) for name, value in compatibility.items())):
        raise ValueError("invalid native SDK compatibility bindings")
    tool = build(directory, "cli::release-tool", "release", jobs)["artifacts"]["cli::release-tool"]
    identity = bounded_json(directory / "qualification.json")
    fields = {"format": 1, "project-root": str(source), "state-directory": str(source),
        "output-prefix": str(output.absolute()), "target": target, "profile": profile,
        "version": version, "revision": identity["revision"], "jobs": resource_check(jobs)}
    for name, value in (("compiler", compiler), ("c-compiler", c_compiler),
                        ("target-triple", triple), ("sysroot", str(sysroot.absolute()) if sysroot else None)):
        if value is not None:
            fields[name] = value
    # JSON scalar quoting is TOML-compatible for these string/integer fields.
    # Native SDK preparation owns parsing, target validation and tool policy.
    with tempfile.TemporaryDirectory(prefix=".native-sdk-", dir=directory) as temporary:
        spec = Path(temporary) / "sdk.toml"
        content = "\n".join(name + " = " + json.dumps(value, ensure_ascii=False) for name, value in fields.items())
        content += "\n[components]\n" + "\n".join(json.dumps(name) + " = " + json.dumps(value)
                                                    for name, value in components.items()) + "\n"
        if compatibility:
            content += "\n[compatibility-targets]\n" + "\n".join(json.dumps(name) + " = " + json.dumps(value)
                for name, value in compatibility.items()) + "\n"
        spec.write_text(content, encoding="utf-8")
        evidence = directory / "evidence"
        evidence.mkdir(exist_ok=True)
        shutil.copyfile(spec, evidence / "sdk-preparation.toml")
        try:
            execute([tool, "--sdk-spec", spec], directory, Path(temporary) / "sdk.log", jobs)
        finally:
            if (Path(temporary) / "sdk.log").is_file():
                shutil.copyfile(Path(temporary) / "sdk.log", evidence / "sdk-preparation.log")


def run_tests(directory: Path, pattern: str, profile: str, sanitizer: str | None,
              repeat: int, jobs: int, triple: str | None = None, sysroot: Path | None = None,
              compiler: str | None = None, c_compiler: str | None = None,
              frontend: Path | None = None) -> None:
    if type(repeat) is not int or not 1 <= repeat <= 100:
        raise ValueError("native qualification repetition must be from 1 through 100")
    if profile not in ("debug", "release"):
        raise ValueError("native test profile must be debug or release")
    if not triple and (sysroot is not None or compiler is not None or c_compiler is not None):
        raise ValueError("target compiler/SDK overrides require an explicit target triple")
    source, _ = context(directory)
    # A campaign may hold its already-built current host frontend while varying
    # a target module's feature configuration. This is an execution input, not
    # another compilation cache or permission to substitute an installed Vix.
    if frontend is not None and not frontend.resolve(strict=True).is_relative_to((source / ".vix").resolve(strict=True)):
        raise ValueError("retained qualification frontend must be a current artifact of this isolated native workspace")
    cli = str(frontend.resolve(strict=True)) if frontend is not None else build(directory, "cli::cli", "release", jobs)["artifacts"]["cli::cli"]
    frontend_identity = sources.digest(Path(cli)) if frontend is not None else None
    command = [cli, "test", "-d", str(source), "--backend", "native", "--fail-fast", "--preset",
               "dev" if profile == "debug" else "release"]
    # Existing fail-fast semantics serialize both test compilation and execution;
    # no hidden environment variable or unbounded automatic parallelism.
    command += ["--" + sanitizer] if sanitizer is not None else ["--diagnostics=off"]
    if pattern:
        command.append(pattern)
    if triple:
        command += ["--platform", triple]
    if sysroot is not None:
        command += ["--sysroot", str(sysroot.absolute())]
    child_environment = None
    if compiler is not None or c_compiler is not None:
        child_environment = dict(os.environ)
        for name, value in (("CXX", compiler), ("CC", c_compiler)):
            if value is not None:
                child_environment[name] = value
    evidence = directory / "evidence"
    evidence.mkdir(exist_ok=True)
    label = hashlib.sha256((pattern + '/' + profile + '/' + str(sanitizer)).encode()).hexdigest()
    for index in range(repeat):
        with tempfile.TemporaryDirectory(prefix=".native-test-", dir=directory) as temporary:
            log = Path(temporary) / "tests.log"
            try:
                text = (execute(command, directory, log, 1, environment=child_environment)
                        if child_environment is not None else execute(command, directory, log, 1))
            finally:
                if log.is_file():
                    shutil.copyfile(log, evidence / (label + '-' + str(index) + '.log'))
        plain = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)
        summaries = re.findall(r"Finished ([0-9]+) passed, ([0-9]+) failed(?:, ([0-9]+) skipped)?", plain)
        if (len(summaries) != 1 or int(summaries[0][0]) == 0 or int(summaries[0][1]) != 0 or
                int(summaries[0][2] or '0') != 0):
            raise ValueError("native qualification requires executed passing tests without skips; inspect " + str(evidence))
        if frontend_identity is not None and sources.digest(Path(cli)) != frontend_identity:
            raise ValueError("the explicitly retained qualification frontend changed during execution")


def compile_tests(directory: Path, pattern: str, profile: str, triple: str,
                  compiler: str, c_compiler: str, sysroot: Path, jobs: int) -> None:
    """Build eligible test artifacts; execute only declared compiler checks.

    Platform eligibility and feature projection belong to the existing native
    model. This adapter never attempts to run a cross-built test executable.
    """
    source, _ = context(directory)
    tool = build(directory, "cli::qualification-config", "release", jobs)["artifacts"]["cli::qualification-config"]
    cli = build(directory, "cli::cli", "release", jobs)["artifacts"]["cli::cli"]
    evidence = directory / "evidence"
    label = hashlib.sha256((pattern + "/" + triple + "/" + profile).encode()).hexdigest()
    evidence.mkdir(exist_ok=True)
    evidence = Path(tempfile.mkdtemp(prefix="cross-tests-" + label[:12] + "-", dir=evidence))
    inventory = execute([tool, source, "--test-inventory=" + pattern, "--platform=" + triple],
                        directory, evidence / "inventory.log")
    value = json.loads(inventory, object_pairs_hook=bootstrap.references.unique_fields)
    if not isinstance(value, dict) or set(value) != {"format", "tests"} or value["format"] != 1:
        raise ValueError("unsupported native cross-test inventory")
    if not isinstance(value["tests"], list) or len(value["tests"]) > 65536:
        raise ValueError("native cross-test inventory exceeds its test budget")
    environment = dict(os.environ, CXX=compiler, CC=c_compiler)
    targets = set()
    checks = []
    records = []
    for test in value["tests"]:
        if (not isinstance(test, dict) or set(test) != {"name", "target", "kind"} or
                any(not isinstance(entry, str) for entry in test.values()) or
                test["kind"] not in ("run", "compile-pass", "compile-fail")):
            raise ValueError("invalid native cross-test registration evidence")
        if not test["target"]:
            continue  # Host-only command tests are not target compilations.
        if test["kind"] != "run":
            checks.append(test["name"])
            continue
        if test["target"] in targets:
            continue
        targets.add(test["target"])
        log = evidence / (label + "-" + str(len(records)) + ".log")
        text = execute([cli, "build", test["target"], "--dir", source, "--backend", "native",
                        "--preset", "dev" if profile == "debug" else "release", "--jobs", resource_check(jobs),
                        "--platform", triple, "--sysroot", sysroot, "--emit", "artifact"],
                       directory, log, jobs, environment)
        if not re.search(r"^artifact: .+$", text, re.M):
            raise ValueError("native cross-build did not report a published artifact: " + str(log))
        records.append(dict(target=test["target"], status="PASS", execution="NOT RUN"))
    for name in checks:
        run_tests(directory, name, profile, None, 1, jobs, triple, sysroot, compiler, c_compiler)
        records.append(dict(test=name, status="PASS", scope="declared compiler acceptance/rejection only"))
    if not records:
        raise ValueError("native cross-test filter selected no target compilation")
    sources.write_json(evidence / (label + ".json"), dict(status="PASS", target=triple,
        results=records, scope="Native target compilation/linkage and compiler checks; target program execution NOT RUN."))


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
    for action in ("build", "configure", "sdk", "test", "compile-tests"):
        command = actions.add_parser(action)
        command.add_argument("--directory", type=Path, required=True)
        command.add_argument("--jobs", type=int, choices=(1, 2), default=2)
        if action == "build":
            command.add_argument("--target", required=True)
            command.add_argument("--profile", choices=("debug", "release"), default="release")
        elif action == "configure":
            command.add_argument("--member", action="append", default=[])
            command.add_argument("--tests", choices=("all", "compiled", "commands"), default="all")
            command.add_argument("--ipo", choices=("on", "off"))
            command.add_argument("--release-version")
            command.add_argument("--installer-trust", type=Path)
            command.add_argument("--installer-source", type=Path)
        elif action == "sdk":
            command.add_argument("--output", type=Path, required=True)
            command.add_argument("--profile", choices=("debug", "release"), default="release")
            command.add_argument("--version", required=True)
            command.add_argument("--core", action="store_true")
            command.add_argument("--variant")
            command.add_argument("--compiler")
            command.add_argument("--c-compiler")
            command.add_argument("--triple")
            command.add_argument("--sysroot", type=Path)
        elif action == "test":
            command.add_argument("--pattern", default="")
            command.add_argument("--profile", choices=("debug", "release"), default="debug")
            command.add_argument("--sanitizer", choices=("san", "asan", "ubsan", "tsan"))
            command.add_argument("--repeat", type=int, default=1)
            command.add_argument("--triple")
            command.add_argument("--sysroot", type=Path)
            command.add_argument("--compiler")
            command.add_argument("--c-compiler")
        else:
            command.add_argument("--pattern", required=True)
            command.add_argument("--profile", choices=("debug", "release"), default="debug")
            command.add_argument("--triple", required=True)
            command.add_argument("--compiler", required=True)
            command.add_argument("--c-compiler", required=True)
            command.add_argument("--sysroot", type=Path, required=True)
    options = parser.parse_args()
    if options.action == "prepare":
        prepare(options.repository, options.revision, options.reference, options.output, options.tool_root, options.openssl)
    elif options.action == "build":
        print(json.dumps(build(options.directory, options.target, options.profile, options.jobs), sort_keys=True))
    elif options.action == "configure":
        configure(options.directory, options.member, options.tests, options.ipo, options.jobs,
                  options.release_version, options.installer_trust, options.installer_source)
    elif options.action == "sdk":
        prepare_sdk(options.directory, options.output, options.profile, options.version, options.core,
                    options.compiler, options.c_compiler, options.triple, options.sysroot, options.jobs, options.variant)
    elif options.action == "test":
        run_tests(options.directory, options.pattern, options.profile, options.sanitizer, options.repeat, options.jobs,
                  options.triple, options.sysroot, options.compiler, options.c_compiler)
    else:
        compile_tests(options.directory, options.pattern, options.profile, options.triple, options.compiler,
                      options.c_compiler, options.sysroot, options.jobs)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("native qualification: " + str(error), file=sys.stderr)
        raise SystemExit(1)
