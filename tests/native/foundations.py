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
        repository = Path(__file__).resolve().parents[2]
        cls.temporary = None
        if options.workspace:
            cls.root = options.workspace.absolute()
            if cls.root.resolve() == repository:
                raise RuntimeError("qualification requires an isolated source copy")
        else:
            cls.temporary = tempfile.TemporaryDirectory(prefix="vix-native-foundations-")
            cls.root = Path(cls.temporary.name) / "source with spaces"
            cls.root.mkdir()
            shutil.copy2(repository / "vix.toml", cls.root / "vix.toml")
            (cls.root / "tests/native").mkdir(parents=True)
            for source in (repository / "tests/native").glob("*.cpp"):
                shutil.copy2(source, cls.root / "tests/native" / source.name)
            shutil.copytree(repository / "tests/support", cls.root / "tests/support", symlinks=True)
        cls.manifest = tomllib.loads((cls.root / "vix.toml").read_text())
        if cls.temporary:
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
        if cls.temporary:
            cls.temporary.cleanup()

    def build(self, target, profile="release", project=None):
        resource_check()
        selected_project = project if project is not None else self.root
        jobs = 1 if hasattr(os, "getloadavg") and os.getloadavg()[0] >= 4 else 2
        command = [str(options.seed), str(selected_project), "--profile", profile, "--jobs", str(jobs)]
        if target is not None:
            command.extend(["--target", target])
        # Keep the cold-build budget proportional to allocated compiler jobs.
        # Individual program, test and generator deadlines are unchanged.
        result = subprocess.run(command, env=self.environment, capture_output=True, text=True, timeout=2400 // jobs)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        artifacts = [line.split(": ", 1)[1] for line in result.stdout.splitlines() if line.startswith("Artifact [")]
        self.assertTrue(artifacts, result.stdout)
        tasks = re.search(r"Tasks executed: (\d+)", result.stdout)
        self.assertIsNotNone(tasks, result.stdout)
        self.observations.append({"target": target, "profile": profile, "tasks": int(tasks[1]),
                                  "project": selected_project.relative_to(self.root).as_posix()})
        print(f"{target or 'workspace defaults'} [{profile}]: {int(tasks[1])} tasks", flush=True)
        if options.evidence:
            options.evidence.parent.mkdir(parents=True, exist_ok=True)
            options.evidence.write_text(json.dumps(self.observations, indent=2) + "\n")
        return [Path(artifact) for artifact in artifacts], int(tasks[1])

    def run_target(self, target, profile="release", project=None):
        artifacts, tasks = self.build(target, profile, project)
        executables = [artifact for artifact in artifacts if artifact.suffix.lower() not in (".a", ".lib")]
        self.assertEqual(len(executables), 1, artifacts)
        result = subprocess.run([str(executables[0])], env=self.environment, cwd=executables[0].parent,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return executables[0], tasks, result.stdout

    def test_01_declared_library_source_inventory(self):
        for member, target in (("path", "path"), ("env", "env")):
            declaration = next(value for value in self.manifest["workspace"]["members"] if value["name"] == member)
            source = self.root / declaration["path"]
            manifest = tomllib.loads((source / "vix.toml").read_text())
            production = [value for value in manifest["targets"] if value["kind"] == "static"]
            sources = [source for library in production for source in library["sources"]]
            expected = sorted(file.relative_to(source).as_posix() for file in (source / "src").rglob("*.cpp"))
            self.assertEqual(sorted(sources), expected)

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

    def test_07_engine_source_closure_and_json_provenance(self):
        engine = self.root / "modules/engine"
        manifest = tomllib.loads((engine / "vix.toml").read_text())
        sources = [source for target in manifest["targets"] if target["kind"] == "static" for source in target["sources"]]
        self.assertEqual(sorted(sources), sorted(file.relative_to(engine).as_posix() for file in (engine / "src").rglob("*.cpp")))
        provider = self.root / "third_party/nlohmann-json"
        provenance = tomllib.loads((provider / "provenance.toml").read_text())
        self.assertEqual(provenance["version"], "3.11.3")
        self.assertEqual(provenance["revision"], "9cca280a4d0ccf0c08f47a99aa71d1b0e52f8d03")
        for file in provenance["files"]:
            self.assertEqual(hashlib.sha256((provider / file["path"]).read_bytes()).hexdigest(), file["sha256"])
        runtime = next(target for target in manifest["targets"] if target["name"] == "bootstrap-runtime")
        self.assertNotIn("uses", runtime)
        self.assertEqual(runtime["local-uses"], [{"member": "env", "target": "env-native", "visibility": "private"}])

    def test_08_native_diagnostics_consumer(self):
        self.run_target("engine::diagnostics-consumer-test")

    def test_09_native_seed_and_launcher(self):
        artifacts, _ = self.build("bootstrap::seed")
        seed = next(file for file in artifacts if file.stem == "vix-seed")
        artifacts, _ = self.build("bootstrap::launcher")
        launcher = next(file for file in artifacts if file.stem == "vix-bootstrap")
        for program in (seed, launcher):
            help_result = subprocess.run([str(program), "--help"], capture_output=True, text=True, timeout=15)
            self.assertEqual(help_result.returncode, 0, help_result.stderr)
            self.assertIn("Usage:", help_result.stdout)
        with tempfile.TemporaryDirectory(prefix="vix-native-seed-consumer-") as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            (source / "vix.toml").write_text('format=2\n[project]\nname="consumer"\n[[targets]]\nname="consumer"\nkind="executable"\nsources=["main.cpp"]\n')
            (source / "main.cpp").write_text("int main(){return 31;}\n")
            plan = root / "consumer.plan"
            resource_check()
            result = subprocess.run([str(seed), str(source), "--profile", "release", "--jobs", "1", "--bootstrap-plan", str(plan)],
                                    env=self.environment, capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            resource_check()
            result = subprocess.run([str(launcher), str(plan), str(source), str(root / "state")],
                                    env=self.environment, capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            outputs = [Path(line.removeprefix("Artifact: ")) for line in result.stdout.splitlines() if line.startswith("Artifact: ")]
            self.assertEqual(len(outputs), 1, result.stdout)
            execution = subprocess.run([str(outputs[0])], timeout=15)
            self.assertEqual(execution.returncode, 31)
        _, tasks = self.build("bootstrap::seed")
        self.assertEqual(tasks, 0)

    def test_10_native_domain_composition(self):
        artifact, _, output = self.run_target("domains-smoke")
        self.assertIn("Native domains: PASS", output)
        warmed, tasks, _ = self.run_target("domains-smoke")
        self.assertEqual(warmed, artifact)
        self.assertEqual(tasks, 0)

        self.run_target("network::public-consumer")
        self.run_target("files::public-consumer")
        self.run_target("process::public-consumer")

    def test_11_domain_source_inventory(self):
        for name in ("concurrency", "files", "process", "network"):
            source = self.root / "domains" / name
            manifest = tomllib.loads((source / "vix.toml").read_text())
            target = next(value for value in manifest["targets"] if value["name"] == name)
            declared = {file for group in target["source-groups"] for file in group["sources"]}
            self.assertEqual(declared, {file.relative_to(source).as_posix() for file in (source / "src").rglob("*.cpp")})
            wasi = [group for group in target["source-groups"] if "wasi" in group["when"]["os"]]
            self.assertEqual(len(wasi), 1)
            self.assertEqual(wasi[0]["when"]["triple"], ["wasm32-wasip2"])

    def test_12_native_template_composition(self):
        source = self.root / "modules/template"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        library = next(target for target in manifest["targets"] if target["name"] == "template")
        self.assertEqual(set(library["sources"]),
                         {path.relative_to(source).as_posix() for path in (source / "src").glob("*.cpp")})
        # Exercise the existing integration consumer, with assertions retained
        # by the native manifest in Release as well as Debug.
        artifact, _, _ = self.run_target("template::integration-render-test")
        warmed, tasks, _ = self.run_target("template::integration-render-test")
        self.assertEqual(warmed, artifact)
        self.assertEqual(tasks, 0)

    def test_13_native_http_composition(self):
        source = self.root / "domains/http"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        library = next(target for target in manifest["targets"] if target["name"] == "http")
        self.assertFalse(library["default-build"])
        self.assertEqual(set(library["source-groups"][0]["sources"]),
                         {"src/Http1.cpp", "src/PrivateExchange.cpp", "src/HttpApi.cpp", "src/PersistentSession.cpp"})
        self.run_target("http::protocol-test")
        artifact, _, _ = self.run_target("http::public-api-test")
        warmed, tasks, _ = self.run_target("http::public-api-test")
        self.assertEqual(warmed, artifact)
        self.assertEqual(tasks, 0)

    def test_14_native_brotli_provider(self):
        source = self.root / "third_party/brotli"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        library = manifest["targets"][0]
        self.assertEqual(library["language"], "c")
        self.assertEqual(len(library["sources"]), len(set(library["sources"])))
        self.assertEqual(set(library["sources"]),
                         {path.relative_to(source).as_posix() for directory in ("c/common", "c/enc")
                          for path in (source / directory).glob("*.c")})
        for path in library["sources"]:
            self.assertTrue((source / path).is_file())
            self.assertFalse(path.startswith("c/dec/"))
        artifact, _, output = self.run_target("brotli-smoke")
        self.assertIn("Native Brotli encoder: PASS", output)
        warmed, tasks, _ = self.run_target("brotli-smoke")
        self.assertEqual(warmed, artifact)
        self.assertEqual(tasks, 0)

    def test_15_native_async_provider(self):
        source = self.root / "modules/async"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        library = next(target for target in manifest["targets"] if target["name"] == "async")
        self.assertEqual({path for group in library["source-groups"] for path in group["sources"]},
                         {path.relative_to(source).as_posix() for path in (source / "src").rglob("*.cpp")})
        self.assertEqual(library["system-includes"]["public"], ["third_party/asio/include"])
        self.assertTrue((source / "third_party/asio/include/asio/version.hpp").is_file())
        self.run_target("async::task-smoke")
        artifact, _, _ = self.run_target("async::scheduler-smoke")
        warmed, tasks, _ = self.run_target("async::scheduler-smoke")
        self.assertEqual(warmed, artifact)
        self.assertEqual(tasks, 0)
        self.run_target("task-smoke", project=source)

    def test_16_native_zlib_provider(self):
        source = self.root / "third_party/zlib"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        library = manifest["targets"][0]
        self.assertEqual(library["includes"]["public"], ["."])
        self.assertEqual(len(library["sources"]), 15)
        self.assertEqual(len(library["sources"]), len(set(library["sources"])))
        self.assertEqual(set(library["sources"]), {path.name for path in source.glob("*.c")})
        self.assertEqual(library["language"], "c")
        for name in library["sources"]:
            self.assertTrue((source / name).is_file())
        artifact, _, output = self.run_target("zlib-smoke")
        self.assertIn("Native zlib: PASS", output)
        warmed, tasks, _ = self.run_target("zlib-smoke")
        self.assertEqual(warmed, artifact)
        self.assertEqual(tasks, 0)

    def test_17_native_logging_providers(self):
        for name, revision in (("fmt", "e69e5f977d458f2650bb346dadf2ad30c5320281"),
                               ("spdlog", "27cb4c76708608465c413f6d0e6b8d99a4d84302")):
            provider = self.root / "third_party" / name
            provenance = tomllib.loads((provider / "provenance.toml").read_text())
            self.assertEqual(provenance["revision"], revision)
            self.assertEqual(provenance["license"], "MIT")
            for file in provenance["files"]:
                self.assertEqual(hashlib.sha256((provider / file["path"]).read_bytes()).hexdigest(), file["sha256"])
        source = self.root / "modules/log"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        library = next(target for target in manifest["targets"] if target["name"] == "log")
        self.assertEqual(set(library["sources"]),
                         {path.relative_to(source).as_posix() for path in (source / "src").rglob("*.cpp")})
        artifact, _, _ = self.run_target("log::log-test")
        warmed, tasks, _ = self.run_target("log::log-test")
        self.assertEqual(warmed, artifact)
        self.assertEqual(tasks, 0)

    def test_18_native_io_composition(self):
        source = self.root / "modules/io"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        library = next(target for target in manifest["targets"] if target["name"] == "io")
        self.assertEqual(set(library["sources"]),
                         {path.relative_to(source).as_posix() for path in (source / "src").rglob("*.cpp")})
        self.run_target("io::copy-test")
        artifact, _, _ = self.run_target("io::console-test")
        warmed, tasks, _ = self.run_target("io::console-test")
        self.assertEqual(warmed, artifact)
        self.assertEqual(tasks, 0)

    def prepare_openssl(self):
        provider = self.root / "third_party/openssl"
        provenance = tomllib.loads((provider / "provenance.toml").read_text())
        self.assertEqual(provenance["version"], "3.5.9")
        for file in provenance["files"]:
            self.assertEqual(hashlib.sha256((provider / file["path"]).read_bytes()).hexdigest(), file["sha256"])
        self.assertIsNotNone(options.openssl_prefix,
                             "Native OpenSSL qualification requires an explicitly prepared --openssl-prefix")
        prefix = options.openssl_prefix.resolve(strict=True)
        self.assertTrue((prefix / "include/openssl/opensslv.h").is_file())
        self.assertTrue((prefix / "lib/libcrypto.a").is_file())
        self.assertTrue((prefix / "lib/libssl.a").is_file())
        local = provider / "local"
        local.mkdir(exist_ok=True)
        shutil.copytree(prefix / "include", local / "include", dirs_exist_ok=True)
        (local / "lib").mkdir(exist_ok=True)
        for name in ("libcrypto.a", "libssl.a"):
            shutil.copy2(prefix / "lib" / name, local / "lib" / name)
        shutil.copy2(provider / "LICENSE.txt", local / "LICENSE.txt")
        return provider, provenance, local

    def test_19_native_tls_with_explicit_openssl(self):
        provider, provenance, local = self.prepare_openssl()
        _, _, output = self.run_target("openssl-smoke")
        self.assertIn("OpenSSL " + provenance["version"] + " ", output)
        _, tasks, _ = self.run_target("openssl-smoke")
        self.assertEqual(tasks, 0)
        for member, target in (("tls", "tls"), ("http", "https")):
            source = self.root / "domains" / member
            manifest = tomllib.loads((source / "vix.toml").read_text())
            library = next(item for item in manifest["targets"] if item["name"] == target)
            expected = {"OpenSslDriver.cpp", "PrivateChannel.cpp", "HttpTlsAccess.cpp", "TlsConfig.cpp", "TlsChannel.cpp"} if member == "tls" else {"HttpsApi.cpp", "PrivateTlsExchange.cpp"}
            self.assertEqual({Path(path).name for group in library["source-groups"] for path in group["sources"]}, expected)
            self.assertFalse(library["default-build"])
        artifact, _, _ = self.run_target("http::https-public-api-test")
        warmed, tasks, _ = self.run_target("http::https-public-api-test")
        self.assertEqual(warmed, artifact)
        self.assertEqual(tasks, 0)
        # Removing an optional dependency must not add it to foundation builds.
        unavailable = provider / "unavailable-local"
        self.assertFalse(unavailable.exists())
        local.rename(unavailable)
        try:
            self.run_target("foundations-smoke")
            _, tasks, _ = self.run_target("foundations-smoke")
            self.assertEqual(tasks, 0)
            resource_check()
            missing = subprocess.run([str(options.seed), str(self.root), "--target", "openssl-smoke", "--jobs", "1"],
                                     env=self.environment, capture_output=True, text=True, timeout=60)
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("imported artifact file does not exist", missing.stdout + missing.stderr)
        finally:
            unavailable.rename(local)

    def test_20_native_crypto_feature_policies(self):
        provider, _, local = self.prepare_openssl()
        source = self.root / "modules/crypto"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        library = next(target for target in manifest["targets"] if target["name"] == "crypto")
        self.assertEqual(set(library["sources"]),
                         {path.relative_to(source).as_posix() for path in (source / "src").rglob("*.cpp")})
        _, _, output = self.run_target("crypto::smoke-test")
        self.assertIn("[crypto] smoke tests: OK", output)
        _, tasks, _ = self.run_target("crypto::smoke-test")
        self.assertEqual(tasks, 0)
        root_manifest = self.root / "vix.toml"
        original = root_manifest.read_text()
        declaration = 'name = "crypto"\npath = "modules/crypto"'
        self.assertEqual(original.count(declaration), 1)
        unavailable = provider / "unavailable-local"
        self.assertFalse(unavailable.exists())
        local.rename(unavailable)
        try:
            root_manifest.write_text(original.replace(declaration, declaration + '\nfeatures = []', 1))
            _, _, output = self.run_target("crypto::smoke-test")
            self.assertIn("[crypto] unavailable provider: OK", output)
            _, tasks, _ = self.run_target("crypto::smoke-test")
            self.assertEqual(tasks, 0)
        finally:
            root_manifest.write_text(original)
            unavailable.rename(local)
        _, _, output = self.run_target("crypto::smoke-test")
        self.assertIn("[crypto] smoke tests: OK", output)

    def test_21_native_requests_composition(self):
        self.prepare_openssl()
        source = self.root / "modules/requests"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        library = next(target for target in manifest["targets"] if target["name"] == "requests")
        self.assertEqual({path for group in library["source-groups"] for path in group["sources"]},
                         {path.relative_to(source).as_posix() for path in (source / "src").rglob("*.cpp")})
        _, _, output = self.run_target("requests::url-test")
        self.assertIn("url_test passed", output)
        _, _, output = self.run_target("requests::response-parser-test")
        self.assertIn("response_parser_test passed", output)
        _, tasks, _ = self.run_target("requests::response-parser-test")
        self.assertEqual(tasks, 0)

    def test_22_native_core_feature_isolation(self):
        source = self.root / "modules/core"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        library = next(target for target in manifest["targets"] if target["name"] == "core")
        self.assertEqual({path for group in library["source-groups"] for path in group["sources"]},
                         {path.relative_to(source).as_posix() for path in (source / "src").rglob("*.cpp")})
        self.run_target("core::config-defaults-test")
        self.run_target("core::request-state-test")
        _, _, output = self.run_target("core::template-policy-test")
        self.assertIn("Core template policy: enabled", output)
        self.run_target("core::mysql-header-test")
        root_manifest = self.root / "vix.toml"
        original = root_manifest.read_text()
        declaration = 'name = "core"\npath = "modules/core"'
        self.assertEqual(original.count(declaration), 1)
        try:
            root_manifest.write_text(original.replace(declaration, declaration + '\nfeatures = []', 1))
            artifacts, _ = self.build("core::template-policy-test")
            self.assertFalse(any("vix_template" in path.name for path in artifacts), artifacts)
            _, _, output = self.run_target("core::template-policy-test")
            self.assertIn("Core template policy: disabled", output)
            _, tasks, _ = self.run_target("core::template-policy-test")
            self.assertEqual(tasks, 0)
            self.run_target("core::umbrella-header-test")
        finally:
            root_manifest.write_text(original)
        _, _, output = self.run_target("core::template-policy-test")
        self.assertIn("Core template policy: enabled", output)

    def test_23_native_cli_and_distribution_tools(self):
        self.prepare_openssl()
        source = self.root / "modules/cli"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        by_name = {target["name"]: target for target in manifest["targets"]}
        actual = [path for name in ("cli", "distribution-model", "distribution-runtime")
                  for path in by_name[name]["sources"]]
        expected = {path.relative_to(source).as_posix() for path in (source / "src").rglob("*.cpp")
                    if not (path.name in {"UbsanReportHook.cpp", "Diagnostic.cpp", "Catalog.cpp",
                                          "SanitizerDiagnostic.cpp", "ClangGccParser.cpp"}
                            or path.relative_to(source).as_posix().startswith(("src/errors/rules/", "src/errors/template/",
                                                                             "src/errors/ErrorPipeline")))}
        self.assertEqual(len(actual), len(set(actual)), "shared production sources must compile once")
        self.assertEqual(set(actual), expected)
        artifacts, _ = self.build("cli::release-tool")
        release = next(path for path in artifacts if path.name == "vix-release-tool")
        self.assertFalse(any("vix_requests" in path.name or "vix_core" in path.name for path in artifacts))
        result = subprocess.run([str(release)], env=self.environment, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("Usage: vix-release-tool", result.stdout + result.stderr)
        _, tasks = self.build("cli::release-tool")
        self.assertEqual(tasks, 0)
        artifacts, _ = self.build("cli::installer")
        installer = next(path for path in artifacts if path.name == "vix-installer")
        result = subprocess.run([str(installer), "--validate-provisioning"], env=self.environment,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("not provisioned", result.stdout + result.stderr)
        _, tasks = self.build("cli::installer")
        self.assertEqual(tasks, 0)
        artifacts, _ = self.build("cli::cli")
        program = next(path for path in artifacts if path.name == "vix")
        if sys.platform.startswith("linux"):
            self.assertTrue((program.parent / "vix-ubsan-report-hook.so").is_file())
        for flag in ("--version", "--help"):
            result = subprocess.run([str(program), flag], env=self.environment, cwd=program.parent,
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(result.stdout.strip() or result.stderr.strip())
        _, tasks = self.build("cli::cli")
        self.assertEqual(tasks, 0)

    def test_24_native_cli_local_consumer(self):
        self.prepare_openssl()
        artifacts, _ = self.build("cli::cli")
        program = next(path for path in artifacts if path.name == "vix")
        with tempfile.TemporaryDirectory(prefix="vix-native-cli-consumer-") as temporary:
            root = Path(temporary)
            project = root / "project with spaces"
            project.mkdir()
            (root / "home").mkdir()
            (root / "cache").mkdir()
            (project / "vix.toml").write_text(
                'format=2\n[project]\nname="consumer"\n[[targets]]\nname="app"\n'
                'kind="executable"\nsources=["main.cpp"]\n')
            (project / "main.cpp").write_text(
                '#include <cstdio>\nint main(){std::puts("NATIVE_CLI_CONSUMER_OK");}\n')
            environment = dict(self.environment, HOME=str(root / "home"), XDG_CACHE_HOME=str(root / "cache"), NO_COLOR="1")
            for _ in range(2):
                resource_check()
                result = subprocess.run([str(program), "build", "app", "--release", "--jobs", "1"],
                                        cwd=project, env=environment, capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Up to date", result.stdout + result.stderr)
            executables = [path for path in (project / ".vix/build").glob("*/backend/app") if path.is_file()]
            self.assertEqual(len(executables), 1)
            result = subprocess.run([str(executables[0])], cwd=project, env=environment,
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual((result.returncode, result.stdout), (0, "NATIVE_CLI_CONSUMER_OK\n"), result.stderr)

    def test_25_native_core_regular_test_declarations(self):
        source = self.root / "modules/core"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        regular = re.findall(r"(?m)^vix_core_add_test\(([A-Za-z_]\w*)\s+([A-Za-z0-9_./]+\.cpp)\s*\)",
                             (source / "tests/CMakeLists.txt").read_text())
        by_source = {path: target for target in manifest["targets"] for path in target.get("sources", [])}
        registered = {test["target"] for test in manifest["tests"]}
        self.assertTrue(regular)
        for _, relative in regular:
            target = by_source.get("tests/" + relative)
            self.assertIsNotNone(target, relative)
            self.assertIn(target["name"], registered)
            self.assertTrue(target["compile"]["private"]["assertions"])
            self.assertFalse(target["default-build"])
        self.run_target("core::router-route-options-test")
        self.run_target("core::http-status-test")
        _, tasks, _ = self.run_target("core::http-status-test")
        self.assertEqual(tasks, 0)

    def test_26_native_workspace_frontend_defaults(self):
        self.prepare_openssl()
        artifacts, _ = self.build(None)
        names = {path.name for path in artifacts}
        self.assertIn("vix", names)
        self.assertIn("vix-seed", names)
        _, tasks = self.build(None)
        self.assertEqual(tasks, 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=Path, required=True)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--c-compiler", type=Path, required=True)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--workspace", type=Path, help="Use a caller-owned isolated source copy; never delete it")
    parser.add_argument("--openssl-prefix", type=Path,
                        help="Explicit matching OpenSSL headers and static archives for the TLS fixture")
    options, remaining = parser.parse_known_args()
    # Preserve compiler invocation names: clang++ is not interchangeable with clang.
    options.seed = options.seed.absolute()
    options.compiler = options.compiler.absolute()
    options.c_compiler = options.c_compiler.absolute()
    unittest.main(argv=[sys.argv[0], *remaining])
