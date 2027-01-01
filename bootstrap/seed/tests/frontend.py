"""Targeted Seed checks. Python is a test dependency, never a Seed dependency."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from ToolchainFixture import compiler_path

if sys.version_info < (3, 11):
    raise SystemExit("Seed tests require Python 3.11 or newer")

parser = argparse.ArgumentParser()
parser.add_argument("--seed", required=True, type=Path)
parser.add_argument("--compiler", type=Path)
options, remaining = parser.parse_known_args()
SEED = options.seed.resolve(strict=True)
COMPILER = compiler_path(options.compiler)


class Frontend(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="vix seed \u00e9 ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.project = self.root / "project with spaces"
        self.project.mkdir()
        self.home = self.root / "empty home"
        self.home.mkdir()
        self.environment = os.environ.copy()
        for key in ("VIX_ROOT", "VIX_HOME", "VIX_SDK_ROOT", "VIX_REGISTRY_TOKEN", "CXXFLAGS", "CFLAGS", "LDFLAGS"):
            self.environment.pop(key, None)
        self.environment.update(HOME=str(self.home), USERPROFILE=str(self.home),
                                XDG_CACHE_HOME=str(self.home / "cache"), CXX=str(COMPILER))
        # The isolated executable path contains only the selected system tools,
        # not the maintainer's Vix distribution or its SDK.
        if os.name != "nt":
            self.environment["PATH"] = os.pathsep.join(dict.fromkeys((str(COMPILER.parent), "/usr/bin", "/bin")))
            self.assertIsNone(shutil.which("vix", path=self.environment["PATH"]), "test PATH must not expose a Vix CLI")

    def write(self, name, content):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        return path

    def run_seed(self, *arguments, success=True):
        result = subprocess.run([str(SEED), *map(str, arguments)], cwd=self.project, env=self.environment,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", timeout=60)
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def artifact(self, result, name="app"):
        prefix = f"Artifact [{name}]: "
        paths = [Path(line.removeprefix(prefix)) for line in result.stdout.splitlines() if line.startswith(prefix)]
        self.assertEqual(len(paths), 1, result.stdout)
        self.assertTrue(paths[0].is_file())
        return paths[0]

    def run_artifact(self, path, expected):
        result = subprocess.run([str(path)], env=self.environment, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def minimal(self):
        self.write("vix.toml", 'format=1\n[project]\nname="seed-check"\n[[targets]]\nname="app"\nkind="executable"\nsources=["main.cpp"]\n')
        return self.write("main.cpp", "int main(){return 41;}\n")

    def test_arguments(self):
        self.assertIn("Vix Engine", self.run_seed("--help").stdout)
        for arguments in (("--jobs", "0"), ("-j", "-1"), ("-j", "1x"), ("--jobs", "99999999999999"),
                          ("--profile", "unknown"), ("--target",), ("--bogus",), ("a", "b"),
                          ("--jobs", "1", "--jobs", "2"), ("--profile", "debug", "--profile", "debug")):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.run_seed(*arguments, success=False).returncode, 2)
        for arguments in (("--bootstrap-recipe", "recipe"), ("--bootstrap-root", "invalid"),
                          ("--bootstrap-variant", "profile"), ("--bootstrap-root", "system=tools"),
                          ("--bootstrap-plan", "plan", "--bootstrap-recipe", "recipe"),
                          ("--bootstrap-recipe", "a", "--bootstrap-recipe", "b"),
                          ("--bootstrap-root", "tools=a", "--bootstrap-root", "tools=b"),
                          ("--bootstrap-entrypoint", "entry"),
                          ("--bootstrap-entrypoint", "entry", "--bootstrap-recipe", "recipe"),
                          ("--bootstrap-entrypoint", "a", "--bootstrap-entrypoint", "b")):
            with self.subTest(bootstrap_arguments=arguments):
                self.assertEqual(self.run_seed(*arguments, success=False).returncode, 2)
        for raw, escaped in (("--bad-\x1b[31m", r"\x1b[31m"), ("--bad-\u009b31m", r"\u009b31m")):
            result = self.run_seed(raw, success=False)
            self.assertIn(escaped, result.stderr)
            self.assertNotIn(raw, result.stderr)
        if os.name != "nt":
            self.assertIn(r"\x9b", self.run_seed(os.fsdecode(b"--bad-\x9b"), success=False).stderr)

    def test_profiles_cache_and_content_restoration(self):
        source = self.minimal()
        for profile in ("debug", "release", "debug"):
            built = self.run_seed("build", self.project, "--profile", profile, "--jobs", "1")
            artifact = self.artifact(built)
            self.run_artifact(artifact, 41)
            before = (artifact.stat().st_mtime_ns, hashlib.sha256(artifact.read_bytes()).hexdigest())
            warm = self.run_seed(self.project, "--profile", profile, "-j", "1")
            self.assertIn("Tasks executed: 0", warm.stdout)
            self.assertEqual(before, (artifact.stat().st_mtime_ns, hashlib.sha256(artifact.read_bytes()).hexdigest()))
        old = source.stat()
        source.write_text("int main(){return 42;}\n", encoding="utf-8")
        os.utime(source, ns=(old.st_atime_ns, old.st_mtime_ns))
        self.run_artifact(self.artifact(self.run_seed("-j", "1")), 42)
        source.write_text("int main(){return 41;}\n", encoding="utf-8")
        os.utime(source, ns=(old.st_atime_ns, old.st_mtime_ns))
        self.run_artifact(self.artifact(self.run_seed("-j", "1")), 41)

    def test_compilation_database_retains_cached_units_without_new_build_work(self):
        source = self.minimal()
        built = self.run_seed("--target", "app", "-j", "1")
        artifact = self.artifact(built)
        before = (artifact.stat().st_mtime_ns, hashlib.sha256(artifact.read_bytes()).hexdigest())
        database = self.root / "native compilation Ω.json"
        warm = self.run_seed("--target", "app", "-j", "1", "--compilation-database", database)
        self.assertIn("Tasks executed: 0", warm.stdout)
        self.assertEqual(before, (artifact.stat().st_mtime_ns, hashlib.sha256(artifact.read_bytes()).hexdigest()))
        entries = json.loads(database.read_text())
        self.assertEqual(len(entries), 1)
        self.assertEqual(Path(entries[0]["file"]), source)
        self.assertEqual(Path(entries[0]["directory"]), self.project)
        self.assertTrue(Path(entries[0]["output"]).is_file())
        self.assertNotIn(".vix-tmp-", " ".join(entries[0]["arguments"]))
        retained = (database.read_bytes(), database.stat().st_mtime_ns)
        self.assertIn("Tasks executed: 0", self.run_seed("--target", "app", "-j", "1",
            "--compilation-database", database).stdout)
        self.assertEqual(retained, (database.read_bytes(), database.stat().st_mtime_ns))
        for arguments in (("--compilation-database", self.project / "compile_commands.json"),
                          ("--compilation-database", database, "--compilation-database", database),
                          ("--compilation-database", database, "--bootstrap-plan", self.root / "plan")):
            self.assertEqual(self.run_seed(*arguments, success=False).returncode, 2)
        source.write_text("#error database-publication-must-not-change-on-failure\n")
        self.assertEqual(self.run_seed("-j", "1", "--compilation-database", database, success=False).returncode, 1)
        self.assertEqual(retained, (database.read_bytes(), database.stat().st_mtime_ns))

    def test_multitarget_and_target_selection(self):
        self.write("vix.toml", '''format=1
[project]
name="local-composition"
[[targets]]
name="core"
kind="static"
sources=["core.cpp"]
[[targets]]
name="app"
kind="executable"
sources=["main.cpp"]
uses={private=["core"]}
[[targets]]
name="unselected"
kind="executable"
sources=["invalid.cpp"]
''')
        self.write("core.cpp", "int value(){return 7;}\n")
        self.write("main.cpp", "int value(); int main(){return value();}\n")
        self.write("invalid.cpp", "#error unselected target must not be compiled\n")
        built = self.run_seed("--target", "app", "-j", "1")
        self.run_artifact(self.artifact(built), 7)
        self.assertIn("Tasks executed: 0", self.run_seed("--target", "app", "-j", "1").stdout)

    def test_diagnostics_and_recovery(self):
        source = self.minimal()
        source.write_text("#error seed-specific-compiler-evidence\n", encoding="utf-8")
        failed = self.run_seed("-j", "1", success=False)
        self.assertEqual(failed.returncode, 1)
        self.assertIn("seed-specific-compiler-evidence", failed.stderr)
        self.assertIn("main.cpp", failed.stderr)
        source.write_text("int main(){return 0;}\n", encoding="utf-8")
        self.run_artifact(self.artifact(self.run_seed("-j", "1")), 0)

    def test_manifest_failure(self):
        self.write("vix.toml", 'format=999\n[project]\nname="invalid"\n')
        failed = self.run_seed("-j", "1", success=False)
        self.assertIn("format", failed.stderr.lower())
        self.assertNotIn("Tasks executed:", failed.stdout)

    def test_workspace_with_local_dependency(self):
        self.write("vix.toml", '''format=2
[project]
name="seed-workspace"
[[workspace.members]]
name="core"
path="core"
[[workspace.members]]
name="client"
path="client"
''')
        self.write("core/vix.toml", '''format=2
[project]
name="core"
[[targets]]
name="core"
kind="static"
sources=["core.cpp"]
''')
        self.write("core/core.cpp", "int core(){return 9;}\n")
        self.write("client/vix.toml", '''format=2
[project]
name="client"
[[targets]]
name="app"
kind="executable"
sources=["main.cpp"]
[[targets.local-uses]]
member="core"
target="core"
visibility="private"
''')
        self.write("client/main.cpp", "int core(); int main(){return core();}\n")
        built = self.run_seed("--target", "client::app", "-j", "1")
        self.run_artifact(self.artifact(built, "client::app"), 9)
        self.assertIn("Tasks executed: 0", self.run_seed("--target", "client::app", "-j", "1").stdout)

    @unittest.skipIf(os.name == "nt", "POSIX signal delivery; Windows console delivery requires a Windows runner")
    def test_interrupt_and_retry(self):
        marker = self.project / "generator-started"
        helper = self.write("generator.py", '''import pathlib, sys, time
pathlib.Path(__file__).with_name("generator-started").write_text("started", encoding="ascii")
time.sleep(30)
pathlib.Path(sys.argv[1]).write_text("inline constexpr int generated=0;\\n", encoding="ascii")
''')
        # JSON strings are also valid TOML basic strings for these paths.
        import json
        self.write("vix.toml", f'''format=2
[project]
name="interrupt"
[[generators]]
name="header"
tool={{executable={json.dumps(sys.executable)}}}
arguments=["{{input:0}}", "{{output:0}}"]
inputs=["generator.py"]
outputs=["generated.hpp"]
working-directory="."
[[targets]]
name="app"
kind="executable"
sources=["main.cpp"]
generated-includes=[{{generator="header",path=".",visibility="private"}}]
''')
        self.write("main.cpp", '#include "generated.hpp"\nint main(){return generated;}\n')
        process = subprocess.Popen([str(SEED), "-j", "1"], cwd=self.project, env=self.environment,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 20
            while not marker.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            if not marker.exists() and process.poll() is not None:
                stdout, stderr = process.communicate()
                self.fail("generator did not start: " + stdout + stderr)
            self.assertTrue(marker.exists(), "generator did not start within the bounded wait")
            process.send_signal(signal.SIGINT)
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 130, stdout + stderr)
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                try:
                    process.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
        helper.write_text(helper.read_text(encoding="utf-8").replace("time.sleep(30)", "time.sleep(0)"), encoding="utf-8")
        self.run_artifact(self.artifact(self.run_seed("-j", "1")), 0)
        self.assertIn("Tasks executed: 0", self.run_seed("-j", "1").stdout)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *remaining], verbosity=2)
