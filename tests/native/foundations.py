#!/usr/bin/env python3
"""Qualify the native foundation manifests with an explicitly selected Seed."""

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
import unittest

if sys.version_info < (3, 11):
    raise SystemExit("Python 3.11 or newer is required")


def resource_check():
    # Test orchestration only; Engine remains responsible for the actual build.
    memory = Path("/proc/meminfo")
    if memory.exists():
        available = re.search(r"^MemAvailable:\s+(\d+)", memory.read_text(), re.M)
        if available and int(available[1]) < 4 * 1024 * 1024:
            raise RuntimeError("native qualification requires 4 GiB available memory")


class Foundations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="vix-native-foundations-")
        cls.root = Path(cls.temporary.name) / "source with spaces"
        cls.root.mkdir()
        repository = Path(__file__).resolve().parents[2]
        shutil.copy2(repository / "vix.toml", cls.root / "vix.toml")
        (cls.root / "tests/native").mkdir(parents=True)
        shutil.copy2(repository / "tests/native/FoundationsSmoke.cpp", cls.root / "tests/native/FoundationsSmoke.cpp")
        cls.manifest = tomllib.loads((cls.root / "vix.toml").read_text())
        for member in cls.manifest["workspace"]["members"]:
            shutil.copytree(repository / member["path"], cls.root / member["path"],
                            symlinks=True, ignore=shutil.ignore_patterns(".git", ".vix", "__pycache__"))
        cls.environment = dict(os.environ, CXX=str(options.compiler), CC=str(options.c_compiler))
        cls.observations = []

    @classmethod
    def tearDownClass(cls):
        if options.evidence:
            options.evidence.parent.mkdir(parents=True, exist_ok=True)
            options.evidence.write_text(json.dumps(cls.observations, indent=2) + "\n")
        cls.temporary.cleanup()

    def build(self, target, profile="release"):
        resource_check()
        command = [str(options.seed), str(self.root), "--target", target,
                   "--profile", profile, "--jobs",
                   "1" if hasattr(os, "getloadavg") and os.getloadavg()[0] >= 4 else "2"]
        result = subprocess.run(command, env=self.environment, capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        artifacts = [line.split(": ", 1)[1] for line in result.stdout.splitlines() if line.startswith("Artifact [")]
        self.assertTrue(artifacts, result.stdout)
        tasks = re.search(r"Tasks executed: (\d+)", result.stdout)
        self.assertIsNotNone(tasks, result.stdout)
        self.observations.append({"target": target, "profile": profile, "tasks": int(tasks[1])})
        return [Path(artifact) for artifact in artifacts], int(tasks[1])

    def run_target(self, target, profile="release"):
        artifacts, tasks = self.build(target, profile)
        executables = [artifact for artifact in artifacts if artifact.suffix.lower() not in (".a", ".lib")]
        self.assertEqual(len(executables), 1, artifacts)
        result = subprocess.run([str(executables[0])], env=self.environment, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return executables[0], tasks, result.stdout

    def test_01_declared_library_source_inventory(self):
        for member, target in (("path", "path"), ("env", "env")):
            declaration = next(value for value in self.manifest["workspace"]["members"] if value["name"] == member)
            source = self.root / declaration["path"]
            manifest = tomllib.loads((source / "vix.toml").read_text())
            library = next(value for value in manifest["targets"] if value["name"] == target)
            expected = sorted(file.relative_to(source).as_posix() for file in (source / "src").rglob("*.cpp"))
            self.assertEqual(sorted(library["sources"]), expected)

    def test_02_release_composition_and_warm_reuse(self):
        artifact, _, output = self.run_target("foundations-smoke")
        self.assertIn("Native foundations: PASS", output)
        before = (hashlib.sha256(artifact.read_bytes()).hexdigest(), artifact.stat().st_mtime_ns)
        warmed, tasks, _ = self.run_target("foundations-smoke")
        self.assertEqual(tasks, 0)
        self.assertEqual(warmed, artifact)
        self.assertEqual(before, (hashlib.sha256(artifact.read_bytes()).hexdigest(), artifact.stat().st_mtime_ns))

    def test_03_native_environment_consumer(self):
        self.run_target("env::get-native-test")

    def test_04_standard_consumer(self):
        self.run_target("standard::target-smoke-test")

    def test_05_error_and_path_consumers(self):
        self.run_target("error::error-test")
        self.run_target("path::path-test")

    def test_06_debug_context_and_release_return(self):
        debug, _, _ = self.run_target("foundations-smoke", "debug")
        release, tasks, _ = self.run_target("foundations-smoke", "release")
        self.assertNotEqual(debug, release)
        self.assertEqual(tasks, 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=Path, required=True)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--c-compiler", type=Path, required=True)
    parser.add_argument("--evidence", type=Path)
    options, remaining = parser.parse_known_args()
    # Preserve compiler invocation names: clang++ is not interchangeable with clang.
    options.seed = options.seed.absolute()
    options.compiler = options.compiler.absolute()
    options.c_compiler = options.c_compiler.absolute()
    unittest.main(argv=[sys.argv[0], *remaining])
