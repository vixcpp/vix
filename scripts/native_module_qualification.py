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


def qualify(directory: Path, member: str, mode: str, matrix: dict, jobs: int):
    directory = directory.resolve(strict=True)
    source, _ = native.context(directory)
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", member) or not (source / "modules" / member / "vix.toml").is_file():
        raise ValueError("qualification requires an existing native module")
    if not isinstance(matrix, dict) or len(matrix) > 32:
        raise ValueError("module matrix must be a bounded object")
    evidence = directory / "evidence"
    evidence.mkdir(exist_ok=True)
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
            switches.update(template_mode="template", ui_mode="ui")
            if mode == "benchmarks":
                features.add("bench")
        for key, feature in switches.items():
            if key not in matrix or isinstance(matrix[key], str) and matrix[key].lower() == "auto":
                continue  # AUTO retains the canonical native feature policy.
            if boolean(matrix[key], key):
                features.add(feature)
            else:
                features.discard(feature)
        selections.append(member + "=" + ",".join(sorted(features)))
    ipo = "on" if "lto" in matrix and boolean(matrix["lto"], "lto") else None
    prefix = None
    if mode == "valgrind":
        tool = shutil.which("valgrind")
        if tool is None:
            raise ValueError("Valgrind qualification requires the explicitly provisioned tool")
        prefix = [tool, "--error-exitcode=99", "--leak-check=full", "--show-leak-kinds=all",
                  "--errors-for-leak-kinds=definite,indirect", "--track-origins=yes"]
    native.configure(directory, selections, "all", ipo, jobs, test_prefix=prefix)
    if matrix.get("provider", matrix.get("json_mode")) == "system":
        system_json(directory)
    targets = inventory(directory, member, "target", jobs)
    examples = boolean(matrix.get("examples", mode in ("release", "benchmarks")), "examples")
    selected = []
    for target in targets:
        if target.get("kind") in ("interface", "imported") or target.get("test"):
            continue
        sources = target.get("sources")
        if not isinstance(sources, list) or any(not isinstance(path, str) for path in sources):
            raise ValueError("invalid native module source-role evidence")
        if any(path.startswith("examples/") for path in sources) and not examples:
            continue
        if any(path.startswith("benchmarks/") for path in sources) and not benchmarks:
            continue
        selected.append(target["name"])
    for target in selected:
        native.build(directory, target, profile, jobs)
    tests = inventory(directory, member, "test", jobs)
    if mode == "analysis":
        tool = shutil.which("clang-tidy")
        checker = shutil.which("cppcheck")
        if tool is None or checker is None:
            raise ValueError("module analysis requires both Clang-Tidy and Cppcheck")
        compiled = sorted({test["target"] for test in tests if test["kind"] == "run" and test["target"]})
        if not compiled:
            raise ValueError("module analysis requires real compiled test contexts")
        analysis.analyze(directory, Path(tool), jobs, compiled, ("modules/" + member + "/",))
        for index, database in enumerate(sorted((evidence / "static-analysis").glob("*/compile_commands.json"))):
            native.execute([checker, "--project=" + str(database), "--enable=warning,style,performance,portability",
                            "--inconclusive", "--error-exitcode=1", "--inline-suppr"], source,
                           evidence / ("cppcheck-" + str(index) + ".log"), 1)
    elif boolean(matrix.get("tests", True), "tests"):
        profiles = ("debug", "release") if mode == "configuration" else (profile,)
        for selected_profile in profiles:
            native.run_tests(directory, member + "::", selected_profile,
                             "san" if mode == "sanitized" else None, 1, jobs)
    native.sources.write_json(evidence / "module-qualification.json", dict(format=1, status="PASS", member=member,
        mode=mode, matrix=matrix, profile=profile, native_targets=selected,
        scope="Native module build/test/analysis policy; external package consumption is qualified separately."))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--member", required=True)
    parser.add_argument("--mode", required=True, choices=("build", "sanitized", "release", "configuration", "valgrind", "analysis", "benchmarks", "package"))
    parser.add_argument("--matrix", default="{}")
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    options = parser.parse_args()
    if len(options.matrix) > 65536:
        raise ValueError("module matrix exceeds its byte budget")
    qualify(options.directory, options.member, options.mode,
            json.loads(options.matrix, object_pairs_hook=native.bootstrap.references.unique_fields), options.jobs)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("native module qualification: " + str(error), file=sys.stderr)
        raise SystemExit(1)
