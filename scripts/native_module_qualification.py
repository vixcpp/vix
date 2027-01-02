#!/usr/bin/env python3
"""Run module CI policies through the common native build and test frontends.

This is qualification orchestration, not a target resolver or build engine.
Every target/test identity comes from the existing Engine metadata projection.
The operation directory is disposable; the maintainer checkout is never edited.
"""

import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

import native_qualification as native
import native_static_analysis as analysis


def boolean(value, name):
    if type(value) is bool:
        return value
    if isinstance(value, str) and value.lower() in ("on", "off", "true", "false", "auto"):
        return value.lower() in ("on", "true", "auto")
    raise ValueError("invalid explicit module qualification switch: " + name)


def host_platform():
    system = {"Linux": "linux-gnu", "Windows": "pc-windows-msvc", "Darwin": "apple-darwin"}.get(platform.system())
    architecture = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}.get(platform.machine().lower())
    if system is None or architecture is None:
        raise ValueError("module qualification requires an explicitly supported native host")
    return architecture + "-" + system


def inventory(directory: Path, member: str, kind: str, jobs: int):
    source, _ = native.context(directory)
    tool = native.build(directory, "cli::qualification-config", "release", jobs)["artifacts"]["cli::qualification-config"]
    evidence = directory / "evidence"
    evidence.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="inventory-", dir=evidence) as temporary:
        text = native.execute([tool, source, "--" + kind + "-inventory=" + member + "::", "--platform=" + host_platform()],
                              directory, Path(temporary) / "metadata.log", jobs)
    result = json.loads(text, object_pairs_hook=native.bootstrap.references.unique_fields)
    key = "targets" if kind == "target" else "tests"
    if not isinstance(result, dict) or set(result) != {"format", key} or result["format"] != 1:
        raise ValueError("unsupported native module inventory")
    entries = result[key]
    if not isinstance(entries, list) or not 0 < len(entries) <= 65536:
        raise ValueError("native module inventory must be bounded and nonempty")
    if any(not isinstance(item, dict) or not isinstance(item.get("name"), str) or
           not item["name"].startswith(member + "::") for item in entries):
        raise ValueError("native module inventory escapes the selected member")
    native.sources.write_json(evidence / (member + "-" + key + ".json"), result)
    return entries


def system_json(directory: Path):
    """Explicitly select a preprovisioned JSON header provider in an owned copy."""
    source, _ = native.context(directory)
    root = Path(os.environ.get("VIX_SYSTEM_NLOHMANN_JSON", "/usr/include/nlohmann")).resolve(strict=True)
    if not (root / "json.hpp").is_file():
        raise ValueError("explicit system JSON provider lacks json.hpp")
    staged = source / "third_party/nlohmann-json/include/nlohmann"
    records = []
    total = 0
    # The native include binding remains canonical. Only this explicitly
    # requested provider content is materialized, before any consumer build.
    with tempfile.TemporaryDirectory(prefix=".system-json-", dir=directory) as temporary:
        candidate = Path(temporary) / "nlohmann"
        candidate.mkdir()
        for path in sorted(root.rglob("*")):
            if path.is_symlink() or not path.resolve(strict=True).is_relative_to(root):
                raise ValueError("system JSON provider contains an aliased input")
            if not path.is_file():
                continue
            if len(records) >= 10000:
                raise ValueError("system JSON provider exceeds its entry budget")
            size = path.stat().st_size
            total += size
            if size > 16 * 1024 * 1024 or total > 64 * 1024 * 1024:
                raise ValueError("system JSON provider exceeds its byte budget")
            digest = native.sources.digest(path, size)
            relative = path.relative_to(root)
            output = candidate / relative
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, output)
            if native.sources.digest(path, size) != digest or native.sources.digest(output, size) != digest:
                raise ValueError("system JSON provider changed during materialization")
            records.append(dict(path=relative.as_posix(), bytes=size, sha256=digest))
        if not records or staged.is_symlink() or not staged.resolve(strict=True).is_relative_to(source):
            raise ValueError("system JSON provider or its owned destination is invalid")
        retired = directory / "evidence/retired-json-provider"
        if retired.exists():
            raise ValueError("system JSON provider was already projected in this operation")
        staged.rename(retired)
        try:
            candidate.rename(staged)
        except OSError:
            retired.rename(staged)
            raise
    native.sources.write_json(directory / "evidence/system-json-provider.json", dict(format=1, files=records))


def benchmark_provider(directory: Path):
    """Bind the explicitly provisioned host benchmark library for CI fixtures."""
    source, _ = native.context(directory)
    archive = os.environ.get("VIX_BENCHMARK_ARCHIVE")
    headers = os.environ.get("VIX_BENCHMARK_HEADERS")
    if not archive or not headers:
        tool = shutil.which("pkg-config")
        if tool is None:
            raise ValueError("Template benchmark qualification requires an explicit installed provider")
        archive = archive or str(Path(subprocess.check_output([tool, "--variable=libdir", "benchmark"], text=True, timeout=15).strip()) / "libbenchmark.a")
        headers = headers or str(Path(subprocess.check_output([tool, "--variable=includedir", "benchmark"], text=True, timeout=15).strip()) / "benchmark")
    archive, headers = Path(archive).resolve(strict=True), Path(headers).resolve(strict=True)
    if not archive.is_file() or not (headers / "benchmark.h").is_file():
        raise ValueError("Template benchmarks require matching explicit host headers and a static benchmark archive")
    destination = source / "qualification/providers/benchmark"
    if destination.exists() or destination.is_symlink():
        raise ValueError("benchmark provider destination already exists")
    records, total = [], 0
    with tempfile.TemporaryDirectory(prefix=".benchmark-provider-", dir=directory) as temporary:
        stage = Path(temporary)
        files = [(archive, Path("lib/library.a"))]
        files += [(path, Path("include/benchmark") / path.relative_to(headers)) for path in headers.rglob("*") if path.is_file()]
        if len(files) > 10000:
            raise ValueError("benchmark header provider exceeds its entry budget")
        for original, relative in files:
            if original.is_symlink() or (original != archive and not original.resolve(strict=True).is_relative_to(headers)):
                raise ValueError("benchmark provider input is aliased or outside its explicit header root")
            size = original.stat().st_size
            total += size
            if size > 128 * 1024 * 1024 or total > 192 * 1024 * 1024:
                raise ValueError("benchmark provider exceeds its byte budget")
            identity = native.sources.digest(original, size)
            output = stage / relative
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original, output)
            if native.sources.digest(original, size) != identity or native.sources.digest(output, size) != identity:
                raise ValueError("benchmark provider changed during materialization")
            records.append(dict(path=relative.as_posix(), bytes=size, sha256=identity))
        (stage / "vix.toml").write_text('format=2\n[project]\nname="qualification-benchmark-provider"\n'
            '[[targets]]\nname="benchmark"\nkind="static"\nlanguage="c++"\ndefault-build=false\n'
            'artifact="lib/library.a"\nsystem-includes={public=["include"]}\nsystem={public=["threads"]}\n', encoding="utf-8")
        destination.parent.mkdir(parents=True, exist_ok=True)
        stage.rename(destination)
    manifest = source / "vix.toml"
    with manifest.open("a", encoding="utf-8") as stream:
        stream.write('\n[[workspace.members]]\nname="benchmark"\npath="qualification/providers/benchmark"\n')
    native.sources.write_json(directory / "evidence/benchmark-provider.json", dict(format=1, files=records,
        scope="Explicit preprovisioned host fixture provider; Engine still validates the imported machine artifact and consumes the native declaration."))


def register_runtime_checks(source: Path, member: str, targets: list[dict], benchmarks: bool, examples: bool, prefix=None):
    """Declare finite CI executions; Engine owns their execution and timeouts."""
    # These examples terminate without a network service, user input or signals.
    # Requests' network behavior is covered by its declared local integration
    # tests, not by contacting the public services used in example programs.
    unattended = {
        "async": {"example-00-hello-task", "example-01-timer", "example-02-thread-pool", "example-04-when-all-any"},
        "crypto": {"hash-sha256-example", "aead-roundtrip-example", "sign-verify-example"},
        "json": {"builders-example", "jpath-example", "simple-01-basic-values-example", "simple-02-arrays-example",
                 "simple-03-objects-example", "simple-04-nested-example", "simple-05-mutation-example",
                 "simple-06-iteration-example", "simple-07-merge-and-erase-example", "simple-08-to-nlohmann-json-example"},
    }
    checks = []
    for target in targets:
        if target.get("kind") != "executable" or target.get("test") and not (member == "cli" and target["name"] == "cli::cli"):
            continue
        name = target["name"].removeprefix(member + "::")
        bench = benchmarks and any(path.startswith("benchmarks/") for path in target.get("sources", []))
        if bench or examples and name in unattended.get(member, set()):
            checks.append((name, name, []))
        if member == "cli" and name == "cli" and examples:
            checks += [("cli-help", name, ["--help"]), ("cli-version", name, ["--version"]),
                       ("cli-upgrade-help", name, ["upgrade", "--help"])]
    manifest = source / "modules" / member / "vix.toml"
    text = manifest.read_text(encoding="utf-8")
    start = "\n# BEGIN isolated native qualification executions\n"
    end = "# END isolated native qualification executions\n"
    if start in text or end in text:
        if text.count(start) != 1 or text.count(end) != 1:
            raise ValueError("invalid isolated qualification registration boundaries")
        before, _, remainder = text.partition(start)
        _, separator, after = remainder.partition(end)
        if not separator:
            raise ValueError("incomplete isolated qualification registrations")
        text = before + after
    additions = ""
    for name, target, arguments in checks:
        registration = "native-qualification-" + name
        marker = "name = " + json.dumps(registration)
        additions += "\n[[tests]]\n" + marker + "\ntarget = " + json.dumps(target) + "\narguments = " + json.dumps(arguments) + "\ntimeout-ms = 60000\n"
        if prefix:
            additions += "runner = " + json.dumps(prefix) + "\n"
    if additions:
        text += start + additions + end
    if manifest.read_text(encoding="utf-8") != text:
        manifest.write_text(text, encoding="utf-8")
    return checks


def qualify(directory: Path, member: str, mode: str, matrix: dict, jobs: int, frontend: Path | None = None):
    directory = directory.resolve(strict=True)
    source, _ = native.context(directory)
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", member) or not (source / "modules" / member / "vix.toml").is_file():
        raise ValueError("qualification requires an existing native module")
    if not isinstance(matrix, dict) or len(matrix) > 32:
        raise ValueError("module matrix must be a bounded object")
    evidence = directory / "evidence"
    evidence.mkdir(exist_ok=True)
    register_runtime_checks(source, member, [], False, False)
    profile = str(matrix.get("build_type", "Release" if mode in ("release", "benchmarks", "valgrind", "package") else "Debug")).lower()
    if profile not in ("debug", "release"):
        raise ValueError("unsupported explicit module profile")
    selections = []
    benchmarks = boolean(matrix.get("benchmarks", mode == "benchmarks"), "benchmarks")
    if member == "template" and benchmarks:
        benchmark_provider(directory)
        selections.append("template=benchmark")
    if member in ("core", "crypto"):
        defaults = inventory(directory, member, "target", jobs)
        features = defaults[0].get("features")
        if not isinstance(features, list) or any(not isinstance(value, str) for value in features):
            raise ValueError("module feature policy requires the current Engine feature inventory")
        features = set(features)
        switches = {"openssl": "openssl"}
        if member == "core":
            switches.update(template_mode="template", ui_mode="ui", bench_mode="bench", mysql_mode="mysql")
        for key, feature in switches.items():
            if key not in matrix or isinstance(matrix[key], str) and matrix[key].lower() == "auto":
                continue  # AUTO retains the canonical native feature policy.
            if boolean(matrix[key], key):
                features.add(feature)
            else:
                features.discard(feature)
        if member == "core" and str(matrix.get("ui_mode", "AUTO")).lower() == "auto" and "template" in features:
            receipt = directory / "evidence/optional-ui-provider.json"
            if receipt.is_file():
                provider = native.bounded_json(receipt)
                files = provider.get("files")
                if provider.get("format") != 1 or not isinstance(files, list) or not 0 < len(files) <= 10000:
                    raise ValueError("optional UI provider lacks its completed content inventory")
                for record in files:
                    path = source / "qualification/providers/ui" / native.sources.source_path(record["path"])
                    if native.sources.digest(path, record["bytes"]) != record["sha256"]:
                        raise ValueError("optional UI provider content changed before native qualification")
                features.add("ui")
        selections.append(member + "=" + ",".join(sorted(features)))
    ipo = "on" if "lto" in matrix and boolean(matrix["lto"], "lto") else None
    prefix = None
    if mode == "valgrind":
        tool = shutil.which("valgrind")
        if tool is None:
            raise ValueError("Valgrind qualification requires the explicitly provisioned tool")
        prefix = [tool, "--error-exitcode=99", "--leak-check=full", "--show-leak-kinds=all",
                  "--errors-for-leak-kinds=" + ("definite,indirect,possible" if member in ("core", "requests") else "definite,indirect"),
                  "--track-origins=yes"]
    native.configure(directory, selections, "all", ipo, jobs, test_prefix=prefix if member != "cli" else None)
    if matrix.get("provider", matrix.get("json_mode")) == "system":
        system_json(directory)
    targets = inventory(directory, member, "target", jobs)
    examples = boolean(matrix.get("examples", mode in ("release", "benchmarks")), "examples")
    runtime_benchmarks = mode == "benchmarks"
    runtime_examples = boolean(matrix.get("smoke_examples", mode == "valgrind"), "smoke_examples") and examples
    runtime_checks = register_runtime_checks(source, member, targets, runtime_benchmarks, runtime_examples,
                                            prefix=prefix if member == "cli" else None)
    if runtime_checks:
        # Apply the existing runner policy to newly declared compiled checks.
        native.configure(directory, [], "all", ipo, jobs, test_prefix=prefix if member != "cli" else None)
    selected = []
    requested = matrix.get("targets")
    if requested is not None and (not isinstance(requested, list) or not requested or len(requested) > 256 or
            any(not isinstance(name, str) or not name.startswith(member + "::") for name in requested)):
        raise ValueError("module qualification targets must be an explicit bounded member selection")
    for target in targets:
        if target.get("kind") in ("interface", "imported") or target.get("test") and requested is None:
            continue
        sources = target.get("sources")
        if not isinstance(sources, list) or any(not isinstance(path, str) for path in sources):
            raise ValueError("invalid native module source-role evidence")
        if any(path.startswith("examples/") for path in sources) and not examples:
            continue
        if any(path.startswith("benchmarks/") for path in sources) and not benchmarks:
            continue
        if requested is not None and target["name"] not in requested:
            continue
        selected.append(target["name"])
    if requested is not None and set(selected) != set(requested):
        raise ValueError("module qualification selected an unavailable or incompatible native target")
    for target in selected:
        if mode == "sanitized":
            cli = frontend or Path(native.build(directory, "cli::cli", "release", jobs)["artifacts"]["cli::cli"])
            with tempfile.TemporaryDirectory(prefix="sanitized-build-", dir=evidence) as temporary:
                log = Path(temporary) / "build.log"
                try:
                    native.execute([cli, "build", target, "--backend", "native", "-d", source, "--preset",
                                    "dev" if profile == "debug" else "release", "--san", "--jobs", native.resource_check(jobs)],
                                   directory, log, jobs)
                finally:
                    if log.is_file():
                        shutil.copyfile(log, evidence / (target.replace("::", "-") + "-sanitized-build.log"))
        else:
            native.build(directory, target, profile, jobs)
    tests = inventory(directory, member, "test", jobs)
    if mode == "valgrind" and member != "cli":
        deadlines = {"core": 90000, "requests": 120000, "engine": 120000,
                     "async": 20000, "crypto": 20000, "error": 20000, "path": 20000,
                     "json": 20000, "io": 20000, "template": 20000}
        special = {"core::runtime-worker-test": 300000, "core::app-lifecycle-test": 240000}
        limits = {test["name"]: special.get(test["name"], deadlines[member])
                  for test in tests if member in deadlines and test["kind"] == "run" and test["target"]}
        if limits:
            native.configure(directory, [], "all", ipo, jobs, test_timeouts=limits)
    if mode == "analysis":
        tool = shutil.which("clang-tidy")
        checker = shutil.which("cppcheck")
        if tool is None or checker is None:
            raise ValueError("module analysis requires both Clang-Tidy and Cppcheck")
        compiled = selected if member == "cli" else sorted({test["target"] for test in tests if test["kind"] == "run" and test["target"]})
        if not compiled:
            raise ValueError("module analysis requires real compiled test contexts")
        analysis.analyze(directory, Path(tool), jobs, compiled, ("modules/" + member + "/",))
        for index, database in enumerate(sorted((evidence / "static-analysis").glob("*/compile_commands.json"))):
            native.execute([checker, "--project=" + str(database), "--enable=warning,style,performance,portability",
                            "--inconclusive", "--error-exitcode=1", "--inline-suppr"], source,
                           evidence / ("cppcheck-" + str(index) + ".log"), 1)
    elif boolean(matrix.get("tests", True), "tests") or runtime_checks:
        profiles = ("debug", "release") if mode == "configuration" else (profile,)
        for selected_profile in profiles:
            patterns = matrix.get("test_patterns", [member + "::" if boolean(matrix.get("tests", True), "tests") else member + "::native-qualification-"])
            if not isinstance(patterns, list) or not patterns or len(patterns) > 256 or any(not isinstance(pattern, str) or not pattern.startswith(member + "::") for pattern in patterns):
                raise ValueError("qualification test filters must remain explicit and within their member")
            if mode == "sanitized":
                # Keep every registration in this campaign. A host runner is
                # not instrumented merely because its child target is: execute
                # the complete ordinary contracts first, then the native-model
                # compiled partition under SAN without weakening provenance.
                for pattern in patterns:
                    native.run_tests(directory, pattern, selected_profile, None, 1, jobs, frontend=frontend)
                native.configure(directory, [], "compiled", ipo, jobs)
            for pattern in patterns:
                native.run_tests(directory, pattern, selected_profile,
                                 "san" if mode == "sanitized" else None, 1, jobs, frontend=frontend)
    native.sources.write_json(evidence / "module-qualification.json", dict(format=1, status="PASS", member=member,
        mode=mode, matrix=matrix, profile=profile, native_targets=selected, test_execution_policy="complete ordinary plus compiled SAN" if mode == "sanitized" else "all",
        scope="Native module build/test/analysis policy; external package consumption is qualified separately."))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--member", required=True)
    parser.add_argument("--mode", required=True, choices=("prepare", "build", "sanitized", "release", "configuration", "valgrind", "analysis", "benchmarks", "package"))
    parser.add_argument("--matrix", default="{}")
    parser.add_argument("--policies", default="[{}]")
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    options = parser.parse_args()
    if len(options.matrix) > 65536 or len(options.policies) > 65536:
        raise ValueError("module matrix exceeds its byte budget")
    matrix = json.loads(options.matrix, object_pairs_hook=native.bootstrap.references.unique_fields)
    policies = json.loads(options.policies, object_pairs_hook=native.bootstrap.references.unique_fields)
    if not isinstance(matrix, dict) or not isinstance(policies, list) or not 0 < len(policies) <= 32 or any(not isinstance(policy, dict) for policy in policies):
        raise ValueError("module qualification requires an explicit bounded configuration campaign")
    directory = options.directory.resolve(strict=True)
    if options.mode == "prepare":
        targets = inventory(directory, options.member, "target", options.jobs)
        native.sources.write_json(directory / "evidence/module-preparation.json", dict(status="PASS",
            member=options.member, scope="Verified reference Seed and common Engine manifest/target admission only; no runtime qualification.",
            native_targets=[target["name"] for target in targets]))
        return
    frontend = Path(native.build(directory, "cli::cli", "release", options.jobs)["artifacts"]["cli::cli"])
    identity = native.sources.digest(frontend)
    source, _ = native.context(directory)
    baseline = native.configure(directory, [], "all", None, options.jobs)
    records = []
    for index, policy in enumerate(policies):
        # Every case starts from the same Engine-serialized declarations. A
        # preceding OFF, runner or IPO override must not become the next AUTO.
        for relative, content in baseline.items():
            path = source / relative
            if path.read_bytes() != content:
                path.write_bytes(content)
        configuration = {**matrix, **policy}
        mode = configuration.pop("mode", options.mode)
        if mode not in ("build", "sanitized", "release", "configuration", "valgrind", "analysis", "benchmarks", "package"):
            raise ValueError("unknown explicit native qualification mode")
        if native.sources.digest(frontend) != identity:
            raise ValueError("current host qualification frontend changed between module configurations")
        qualify(directory, options.member, mode, configuration, options.jobs, frontend)
        evidence = directory / "evidence"
        completed = native.bounded_json(evidence / "module-qualification.json")
        native.sources.write_json(evidence / ("module-configuration-" + str(index) + ".json"), completed)
        records.append(completed)
    native.sources.write_json(directory / "evidence/module-campaign.json", dict(status="PASS", member=options.member,
        frontend_sha256=identity, matrix=matrix, configurations=records))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("native module qualification: " + str(error), file=sys.stderr)
        raise SystemExit(1)
