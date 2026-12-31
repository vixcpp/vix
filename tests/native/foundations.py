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
import unittest

if sys.version_info < (3, 11):
    raise SystemExit("Python 3.11 or newer is required")

import tomllib


def resource_check():
    # Test orchestration only; Engine remains responsible for the actual build.
    snapshot = {}
    memory = Path("/proc/meminfo")
    if memory.exists():
        fields = {name: int(value) for name, value in
                  re.findall(r"^(MemAvailable|SwapTotal|SwapFree):\s+(\d+)", memory.read_text(), re.M)}
        snapshot["memory-kib"] = fields
        if fields.get("MemAvailable", 0) < 4 * 1024 * 1024:
            raise RuntimeError("native qualification requires 4 GiB available memory")
    if hasattr(os, "getloadavg"):
        snapshot["load-average"] = list(os.getloadavg())
    pressure = Path("/proc/pressure/memory")
    if pressure.exists():
        snapshot["memory-pressure"] = pressure.read_text()
    return snapshot


class Foundations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        repository = Path(__file__).resolve().parents[2]
        cls.repository = repository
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
        resources = resource_check()
        selected_project = project if project is not None else self.root
        jobs = 1 if resources.get("load-average", [0])[0] >= 4 else 2
        command = [str(options.seed), str(selected_project), "--profile", profile, "--jobs", str(jobs)]
        if target is not None:
            command.extend(["--target", target])
        # Keep the cold-build budget proportional to allocated compiler jobs.
        # Individual program, test and generator deadlines are unchanged.
        result = subprocess.run(command, env=self.environment, capture_output=True, text=True, timeout=2400 // jobs)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        bindings = {match[1]: match[2] for match in
                    re.finditer(r"^Artifact \[([^\]]+)\]: (.+)$", result.stdout, re.M)}
        artifacts = list(bindings.values())
        self.assertTrue(artifacts, result.stdout)
        tasks = re.search(r"Tasks executed: (\d+)", result.stdout)
        self.assertIsNotNone(tasks, result.stdout)
        self.observations.append({"target": target, "profile": profile, "tasks": int(tasks[1]), "artifacts": bindings,
                                  "resources-before-build": resources, "build-jobs": jobs,
                                  "project": selected_project.relative_to(self.root).as_posix()})
        print(f"{target or 'workspace defaults'} [{profile}]: {int(tasks[1])} tasks", flush=True)
        if options.evidence:
            options.evidence.parent.mkdir(parents=True, exist_ok=True)
            options.evidence.write_text(json.dumps(self.observations, indent=2) + "\n")
        return [Path(artifact) for artifact in artifacts], int(tasks[1])

    def run_target(self, target, profile="release", project=None, timeout=15):
        artifacts, tasks = self.build(target, profile, project)
        bindings = self.observations[-1]["artifacts"]
        self.assertIn(target, bindings, artifacts)
        executable = Path(bindings[target])
        result = subprocess.run([str(executable)], env=self.environment, cwd=executable.parent,
                                capture_output=True, text=True, timeout=timeout)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return executable, tasks, result.stdout

    def development_cli(self):
        if options.cli:
            program = options.cli.absolute()
            self.assertTrue(program.is_file(), program)
            return program
        self.prepare_openssl()
        artifacts, _ = self.build("cli::cli")
        return next(path for path in artifacts if path.name == "vix")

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
        self.assertEqual(runtime["uses"], {"public": ["native-runtime"]})
        self.assertEqual(runtime["local-uses"], [{"member": "env", "target": "env-native", "visibility": "private"}])
        shared = next(target for target in manifest["targets"] if target["name"] == "native-runtime")
        self.assertEqual(shared["uses"], {"public": ["diagnostics-headers"]})
        headers = next(target for target in manifest["targets"] if target["name"] == "diagnostics-headers")
        self.assertEqual(headers["kind"], "interface")
        self.assertEqual(headers["includes"], {"interface": ["include"]})
        self.assertNotIn("sources", headers)
        self.assertNotIn("uses", headers)
        diagnostics = next(target for target in manifest["targets"] if target["name"] == "diagnostics")
        self.assertEqual(diagnostics["uses"], {"public": ["diagnostics-headers"]})
        self.assertEqual(shared["local-uses"], [
            {"member": "env", "target": "env-native", "visibility": "private"},
            {"member": "path", "target": "path", "visibility": "private"},
            {"member": "json", "target": "json", "visibility": "private"},
        ])
        for forbidden in ("src/NativeManifest.cpp", "src/NativeBuildPlanner.cpp", "src/BuildScheduler.cpp"):
            self.assertNotIn(forbidden, shared["sources"])
        self.assertIn("src/NativeToolchain.cpp", shared["sources"])
        self.assertIn("src/NativeDriverLinkInputs.cpp", shared["sources"])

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

    def test_27_native_test_execution_policies(self):
        program = self.development_cli()
        with tempfile.TemporaryDirectory(prefix="vix-native-test-policies-") as temporary:
            root = Path(temporary)
            project = root / "project with spaces"
            project.mkdir()
            (root / "home").mkdir()
            (root / "cache").mkdir()
            environment = dict(self.environment, HOME=str(root / "home"),
                               XDG_CACHE_HOME=str(root / "cache"), NO_COLOR="1")
            # One translation unit bounds compilation concurrency independently of
            # the CLI's test execution worker count. No sanitizer is requested here.
            (project / "main.cpp").write_text(
                '#include <cstdlib>\n#include <cstdio>\n'
                'int main(int argc,char** argv){std::puts("POLICY_PROCESS_EXECUTED");'
                'return argc==2?std::atoi(argv[1]):9;}\n')
            foreign = "windows" if sys.platform.startswith("linux") else "linux"
            base = ('format=2\n[project]\nname="policy-consumer"\n[[targets]]\n'
                    'name="probe"\nkind="executable"\nsources=["main.cpp"]\n')
            registrations = (
                '[[tests]]\nname="passing"\ntarget="probe"\narguments=["0"]\n'
                '[[tests]]\nname="unavailable"\ntarget="probe"\narguments=["77"]\n'
                'skip-exit-code=77\nrun-serial=true\n'
                '[[tests]]\nname="foreign"\ntarget="probe"\narguments=["99"]\n'
                f'when={{os=["{foreign}"]}}\n')
            (project / "vix.toml").write_text(base + registrations)

            def invoke(arguments, expected):
                resource_check()
                result = subprocess.run(
                    [str(program), "test", *arguments, "--release", "--fail-fast", "--diagnostics=off"],
                    cwd=project, env=environment, capture_output=True, text=True, timeout=60)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, expected, output)
                self.observations.append({"operation": "native-test-policy", "arguments": arguments,
                                          "exit-code": result.returncode, "output": output})
                return output

            output = invoke([], 0)
            self.assertIn("1 passed, 0 failed, 1 skipped, 1 not run", output)
            self.assertIn("unavailable ... skipped (exit 77)", output)
            output = invoke(["unavailable"], 77)
            self.assertIn("0 passed, 0 failed, 1 skipped", output)
            output = invoke(["foreign"], 77)
            self.assertIn("0 passed, 0 failed, 1 not run", output)
            self.assertNotIn("POLICY_PROCESS_EXECUTED", output)
            selected_compilers = {name: environment[name] for name in ("CXX", "CC")}
            try:
                environment.update(CXX=str(root / "absent C++ compiler"), CC=str(root / "absent C compiler"))
                output = invoke(["--list"], 0)
            finally:
                environment.update(selected_compilers)
            for name in ("passing", "unavailable", "foreign"):
                self.assertIn(name, output)
            self.assertNotIn("POLICY_PROCESS_EXECUTED", output)
            (project / "vix.toml").write_text(base +
                '[[tests]]\nname="undeclared-skip"\ntarget="probe"\narguments=["77"]\n')
            output = invoke([], 1)
            self.assertIn("0 passed, 1 failed", output)
            self.assertIn("undeclared-skip ... FAILED (exit 77)", output)
            if not options.cli:
                _, tasks = self.build("cli::cli")
                self.assertEqual(tasks, 0)

    def test_28_native_core_network_test_declarations(self):
        source = self.root / "modules/core"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        declarations = re.findall(
            r"vix_core_add_network_test\((\w+)\s+(\d+)\s+([^\s)]+)\s*\)",
            (source / "tests/CMakeLists.txt").read_text())
        by_source = {path: target for target in manifest["targets"] for path in target.get("sources", [])}
        registered = {test["target"]: test for test in manifest["tests"]}
        self.assertTrue(declarations)
        for _, port, relative in declarations:
            target = by_source.get("tests/" + relative)
            self.assertIsNotNone(target, relative)
            self.assertTrue(target["compile"]["private"]["assertions"])
            self.assertFalse(target["default-build"])
            test = registered[target["name"]]
            self.assertEqual(test["timeout-ms"], 20000)
            self.assertEqual(test["skip-exit-code"], 77)
            self.assertTrue(test["run-serial"])
            self.assertEqual(test["environment"], {"SERVER_PORT": port})

    def test_29_native_foundation_development_targets(self):
        for target in ("env::get-int-test", "json::build-test", "json::simple-01-basic-values-example",
                       "standard::args-multi-tu"):
            self.run_target(target)
        artifacts, _ = self.build("standard::result-fault-test")
        programs = [path for path in artifacts if path.suffix.lower() not in (".a", ".lib")]
        self.assertEqual(len(programs), 1, artifacts)
        program = programs[0]
        result = subprocess.run([str(program), "value"], env=self.environment,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 42, result.stdout + result.stderr)
        _, tasks = self.build("standard::result-fault-test")
        self.assertEqual(tasks, 0)

    def test_30_native_engine_and_cli_test_declarations(self):
        for member in ("engine", "cli"):
            source = self.root / "modules" / member
            manifest = tomllib.loads((source / "vix.toml").read_text())
            targets = {target["name"]: target for target in manifest["targets"]}
            self.assertGreater(len(manifest["tests"]), 50)
            for test in manifest["tests"]:
                target = targets[test["target"]]
                if test.get("runner") and target["name"] in ("cli", "installer", "release-tool"):
                    # Integration runners consume the production frontend with
                    # its ordinary Release policy. The runner owns assertions;
                    # C++ probe targets below still require active assertions.
                    self.assertTrue(test["run-serial"])
                    if test["runner"][0] == "python3":
                        self.assertEqual(test["environment"]["PYTHONOPTIMIZE"], "0")
                    elif test["runner"][0] == "bash":
                        self.assertEqual(test["environment"]["VIX_NATIVE_ENGINE_PLANNER"], "0")
                    continue
                self.assertFalse(target["default-build"])
                self.assertTrue(target["compile"]["private"]["assertions"])
                self.assertEqual(len(target["sources"]), len(set(target["sources"])))
        for target in ("engine::native-manifest-tests", "cli::code-frame-style-tests",
                       "cli::native-toml-parser-tests"):
            self.run_target(target)

    def test_31_native_standard_compiler_and_exit_checks(self):
        program = self.development_cli()
        with tempfile.TemporaryDirectory(prefix="vix-native-standard-checks-") as temporary:
            root = Path(temporary)
            (root / "home").mkdir()
            (root / "cache").mkdir()
            environment = dict(self.environment, HOME=str(root / "home"),
                               XDG_CACHE_HOME=str(root / "cache"), NO_COLOR="1")
            for name, expected in (("result-value-fault-test", "expected exit 42"),
                                   ("result-exceptions-disabled", "expected compiler acceptance"),
                                   ("reject-empty-error-domain", "expected compiler rejection"),
                                   ("reject-zero-error-code", "expected compiler rejection")):
                resource_check()
                result = subprocess.run(
                    [str(program), "test", "standard::" + name, "--release", "--fail-fast", "--diagnostics=off"],
                    cwd=self.root, env=environment, capture_output=True, text=True, timeout=60)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, 0, output)
                self.assertIn("1 passed, 0 failed", output)
                self.assertIn(expected, output)
                self.observations.append({"operation": "native-standard-check", "name": name,
                                          "exit-code": result.returncode, "output": output,
                                          "cli-sha256": hashlib.sha256(program.read_bytes()).hexdigest()})

    def test_32_native_core_benchmark_declarations(self):
        source = self.root / "modules/core"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        by_source = {path: target for target in manifest["targets"] for path in target.get("sources", [])}
        benchmarks = re.findall(r"vix_core_add_benchmark\((\w+)\s+([^\s)]+)\s*\)",
                                (source / "benchmarks/CMakeLists.txt").read_text())
        registered = {test["target"] for test in manifest["tests"]}
        self.assertTrue(benchmarks)
        for name, relative in benchmarks:
            target = by_source.get("benchmarks/" + relative)
            self.assertIsNotNone(target, relative)
            self.assertEqual(target["output-name"], name)
            self.assertEqual(target["includes"]["private"], ["benchmarks"])
            self.assertFalse(target["default-build"])
            self.assertNotIn(target["name"], registered)
        # Qualify compilation/linkage only; performance runs belong to phase 12.
        self.build("core::runtime-task-bench")

    def test_33_native_crypto_example_declarations(self):
        self.prepare_openssl()
        source = self.root / "modules/crypto"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        expected = set(re.findall(r"(?m)^vix_crypto_example\((\w+)\)",
                                  (source / "examples/CMakeLists.txt").read_text()))
        actual = {Path(path).stem for target in manifest["targets"] for path in target.get("sources", [])
                  if path.startswith("examples/")}
        self.assertEqual(actual, expected)
        _, _, output = self.run_target("crypto::hash-sha256-example")
        self.assertEqual(output.strip(), hashlib.sha256(b"vix crypto: sha256 demo").hexdigest())

    def test_34_native_domain_development_targets(self):
        declarations = {
            "concurrency": ("execution-resource-test", "exception-disabled-check"),
            "files": ("files-test", "exceptions-disabled-check"),
            "process": ("process-test", "exceptions-disabled-check"),
        }
        for member, names in declarations.items():
            source = self.root / "domains" / member
            manifest = tomllib.loads((source / "vix.toml").read_text())
            targets = {target["name"]: target for target in manifest["targets"]}
            tests = {test["name"]: test for test in manifest["tests"]}
            for name in names:
                target = targets[name]
                self.assertFalse(target["default-build"])
                self.assertTrue(target["compile"]["private"]["assertions"])
                self.assertIn("linux", tests[name]["when"]["os"])
            self.run_target(member + "::" + names[0])
            self.build(member + "::" + names[1])
        process = tomllib.loads((self.root / "domains/process/vix.toml").read_text())
        by_name = {target["name"]: target for target in process["targets"]}
        self.assertEqual(by_name["process-test"]["artifact-uses"], [{"target": "test-child"}])
        self.assertEqual(by_name["test-child"]["output-name"], "vix_process_test_child")
        probe = by_name["exceptions-disabled-provider-check"]
        self.assertFalse(probe["compile"]["private"]["exceptions"])
        self.assertEqual(probe["sources"], ["src/ProcessPosix.cpp"])
        self.build("process::exceptions-disabled-provider-check")
        _, tasks = self.build("process::process-test")
        self.assertEqual(tasks, 0)

    def test_35_native_standard_input_and_print_targets(self):
        manifest = tomllib.loads((self.root / "standard/vix.toml").read_text())
        by_name = {target["name"]: target for target in manifest["targets"]}
        tests = {test["name"]: test for test in manifest["tests"]}
        self.assertEqual(tests["print-portable"]["artifact-arguments"],
                         [{"position": 0, "target": "print-multi-tu"}])
        self.assertEqual(tests["print-reject-type"]["expected-diagnostic"],
                         "vix::print does not support this type")
        self.assertEqual(by_name["input-multi-tu"]["sources"],
                         ["tests/input/multi_tu.cpp", "tests/input/other_tu.cpp"])
        self.run_target("standard::input-contract")
        self.build("standard::input-usage")
        program = self.development_cli()
        with tempfile.TemporaryDirectory(prefix="vix-native-print-checks-") as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            environment = dict(self.environment, HOME=str(home), NO_COLOR="1", PYTHONOPTIMIZE="0")
            public, _, _ = self.run_target("standard::print-public")
            self.build("standard::print-multi-tu")
            multi = self.observations[-1]["artifacts"]["standard::print-multi-tu"]
            harness = subprocess.run(
                [sys.executable, str(self.root / "standard/tests/print/run.py"), str(public), multi, "--portable"],
                env=environment, capture_output=True, text=True, timeout=30)
            self.assertEqual(harness.returncode, 0, harness.stdout + harness.stderr)
            self.assertIn("PASS", harness.stdout)
            self.observations.append({"operation": "native-standard-print-output-harness", "exit-code": harness.returncode,
                                      "output": harness.stdout + harness.stderr})
            # One-source negative check bounds CLI compilation independently of
            # its test execution workers. Multi-source preparation above uses
            # Seed's explicit Engine worker limit; --fail-fast is not that limit.
            for name in ("print-reject-type",):
                resource_check()
                result = subprocess.run(
                    [str(program), "test", "standard::" + name, "--release", "--fail-fast", "--diagnostics=off"],
                    cwd=self.root, env=environment, capture_output=True, text=True, timeout=120)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, 0, output)
                self.assertIn("1 passed, 0 failed", output)
                self.observations.append({"operation": "native-standard-print-check", "name": name,
                                          "exit-code": result.returncode, "output": output,
                                          "cli-sha256": hashlib.sha256(program.read_bytes()).hexdigest()})

    def test_36_native_qualification_and_cmake_fixture_targets(self):
        self.run_target("engine::qualification-arguments-tests")
        for selected in ("cli::cmake-file-api-tests", "cli::native-package-build-graph-tests"):
            self.build(selected)
            program = self.observations[-1]["artifacts"][selected]
            resource_check()
            result = subprocess.run(
                [program], cwd=Path(program).parent,
                env=dict(self.environment, CMAKE_BUILD_PARALLEL_LEVEL="1"),
                capture_output=True, text=True, timeout=120)
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, output)
            self.observations.append({"operation": "native-cmake-compatibility-test", "target": selected,
                                      "exit-code": result.returncode, "output": output,
                                      "program-sha256": hashlib.sha256(Path(program).read_bytes()).hexdigest()})

    def test_37_native_network_and_private_exchange_targets(self):
        self.prepare_openssl()
        network = tomllib.loads((self.root / "domains/network/vix.toml").read_text())
        tests = {test["name"]: test for test in network["tests"]}
        self.assertEqual(tests["phase2c-test"]["skip-exit-code"], 77)
        self.assertEqual(tests["continuations-worker-reacquire"]["arguments"], ["worker-reacquire"])
        self.assertEqual(tests["operation-runner-test"]["timeout-ms"], 15000)
        self.run_target("network::operation-runner-test")
        self.build("network::network")
        library = Path(self.observations[-1]["artifacts"]["network::network"])
        original_identity = hashlib.sha256(library.read_bytes()).hexdigest()
        rejected = subprocess.run(
            [str(options.seed), str(self.root), "--target", "http::private-exchange-test", "--jobs", "1"],
            env=self.environment, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("private-exchange-test", rejected.stdout + rejected.stderr)
        self.assertEqual(hashlib.sha256(library.read_bytes()).hexdigest(), original_identity)
        root_manifest = self.root / "vix.toml"
        original = root_manifest.read_text()
        configured = original
        for member, feature in (("network", "test-capture"), ("http", "private-tests"), ("tls", "test-hooks")):
            declaration = f'name = "{member}"\npath = "domains/{member}"'
            self.assertEqual(configured.count(declaration), 1)
            configured = configured.replace(declaration, declaration + f'\nfeatures = ["{feature}"]', 1)
        try:
            root_manifest.write_text(configured)
            self.run_target("http::private-exchange-test", timeout=30)
            # Qualify the new source/include/link declaration without executing
            # the separate TLS runtime or memory suites in this phase.
            self.build("tls::private-driver-test")
            _, tasks = self.build("tls::private-driver-test")
            self.assertEqual(tasks, 0)
        finally:
            root_manifest.write_text(original)
        self.build("network::network")
        restored = Path(self.observations[-1]["artifacts"]["network::network"])
        self.assertEqual(hashlib.sha256(restored.read_bytes()).hexdigest(), original_identity)
        _, tasks = self.build("network::network")
        self.assertEqual(tasks, 0)

    def test_38_native_cli_filesystem_and_elf_fixture_targets(self):
        self.run_target("cli::format-storage-tests")
        self.build("cli::elf-soname-fixture")
        library = self.observations[-1]["artifacts"]["cli::elf-soname-fixture"]
        self.build("cli::elf-dynamic-info-tests")
        bindings = self.observations[-1]["artifacts"]
        program = bindings["cli::elf-dynamic-info-tests"]
        result = subprocess.run([program, library], env=self.environment,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.observations.append({"operation": "native-elf-soname-consumer", "exit-code": result.returncode,
                                  "library-sha256": hashlib.sha256(Path(library).read_bytes()).hexdigest()})

    def test_39_native_existing_example_targets(self):
        self.prepare_openssl()
        self.run_target("path::join-example")
        requests = tomllib.loads((self.root / "modules/requests/vix.toml").read_text())
        examples = [target for target in requests["targets"] if target["name"].endswith("-example")]
        self.assertEqual(len(examples), 16)
        self.assertTrue(all(not target["default-build"] for target in examples))
        # These programs exercise HTTP services and ports. Compile/link one
        # representative only; no network application is executed here.
        self.build("requests::simple-get-example")

    def test_40_native_cmake_metadata_path_boundaries(self):
        self.run_target("cli::cmake-toolchain-metadata-tests")

    def test_41_native_cli_script_registration(self):
        manifest = tomllib.loads((self.root / "modules/cli/vix.toml").read_text())
        declarations = {test["name"]: test for test in manifest["tests"]}
        compatibility = declarations["native-development-runtime-tests"]
        self.assertEqual(compatibility["environment"]["VIX_NATIVE_ENGINE_PLANNER"], "0")
        selected = declarations["upgrade-command-ownership-workflow"]
        self.assertEqual(selected["target"], "cli")
        self.assertEqual(selected["runner"], ["python3", "-B", "tests/UpgradeCommandOwnershipTest.py"])
        self.assertTrue(selected["run-serial"])
        self.assertEqual(declarations["runtime-sanitizer-matrix-workflow"]["skip-exit-code"], 77)
        self.assertEqual(declarations["runtime-sanitizer-matrix-workflow"]["timeout-ms"], 300000)
        program = self.development_cli()
        with tempfile.TemporaryDirectory(prefix="vix-native-script-registration-") as temporary:
            home = Path(temporary)
            environment = dict(self.environment, HOME=str(home), NO_COLOR="1",
                               CXX=str(home / "absent compiler"), CC=str(home / "absent C compiler"))
            listed = subprocess.run([str(program), "test", "upgrade-command-ownership-workflow", "--list"],
                                    cwd=self.root, env=environment, capture_output=True, text=True, timeout=30)
            self.assertEqual(listed.returncode, 0, listed.stdout + listed.stderr)
            self.assertIn("cli::upgrade-command-ownership-workflow", listed.stdout)
            environment.update(selected["environment"])
            environment["PATH"] = str(Path(sys.executable).parent) + os.pathsep + environment.get("PATH", "")
            interpreter = shutil.which(selected["runner"][0], path=environment["PATH"])
            self.assertIsNotNone(interpreter, "the declared Python runner must be explicitly available")
            version = subprocess.run([interpreter, "-c", "import sys; print(*sys.version_info[:3])"],
                                     env=environment, capture_output=True, text=True, timeout=5)
            self.assertEqual(version.returncode, 0, version.stderr)
            self.assertGreaterEqual(tuple(map(int, version.stdout.split()))[:2], (3, 11))
            result = subprocess.run([*selected["runner"], str(program)],
                                    cwd=self.root / "modules/cli", env=environment,
                                    capture_output=True, text=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Upgrade command ownership regression PASS", result.stdout)
            self.observations.append({"operation": "native-script-runner-arguments", "exit-code": result.returncode,
                                      "output": result.stdout + result.stderr,
                                      "python": interpreter, "python-version": version.stdout.strip(),
                                      "cli-sha256": hashlib.sha256(program.read_bytes()).hexdigest()})

    def test_42_native_warning_and_progress_runner_inputs(self):
        import contextlib
        import importlib.util
        import io
        from unittest.mock import patch

        source = self.root / "modules/cli/tests/CompilerWarningsCliTest.py"
        specification = importlib.util.spec_from_file_location("qualified_compiler_warnings", source)
        module = importlib.util.module_from_spec(specification)
        with patch.object(sys, "dont_write_bytecode", True):
            specification.loader.exec_module(module)
        with patch.object(module.shutil, "which", return_value=None), \
                patch.object(module.sys, "argv", [str(source), "--cli", "unavailable-qualification-cli"]), \
                patch.object(module.subprocess, "run") as execute, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(module.main(), 77)
            execute.assert_not_called()
            self.assertIn("NOT RUN", output.getvalue())
        manifest = tomllib.loads((self.root / "modules/cli/vix.toml").read_text())
        declarations = {test["name"]: test for test in manifest["tests"]}
        program = self.development_cli()
        with tempfile.TemporaryDirectory(prefix="vix-native-runner-inputs-") as temporary:
            environment = dict(self.environment, HOME=temporary, NO_COLOR="1", PYTHONDONTWRITEBYTECODE="1",
                               PATH=str(Path(sys.executable).parent) + os.pathsep + self.environment.get("PATH", ""))
            selected = declarations["compiler-warnings-workflow"]
            environment.update(selected["environment"])
            resource_check()
            result = subprocess.run([*selected["runner"], str(program)], cwd=self.root / "modules/cli",
                                    env=environment, capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertRegex(result.stdout, r"[12] compiler\(s\) passed")
            self.observations.append({"operation": "compiler-warning-runner", "exit-code": result.returncode,
                                      "output": result.stdout + result.stderr})
            self.build("cli::progress-history-fixture")
            fixture = self.observations[-1]["artifacts"]["cli::progress-history-fixture"]
            selected = declarations["progress-resize-pty"]
            environment.update(selected["environment"])
            result = subprocess.run([*selected["runner"], fixture], cwd=self.root / "modules/cli",
                                    env=environment, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.observations.append({"operation": "native-progress-resize-runner", "exit-code": result.returncode,
                                      "output": result.stdout + result.stderr})

    def test_43_native_individual_publication_case_registration(self):
        import ast

        source = self.root / "modules/cli"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        tests = {test["name"]: test for test in manifest["tests"]}
        cases = [test for name, test in tests.items() if name.startswith("native-linked-artifact-identity-")]
        self.assertEqual(len(cases), 22)
        fixture = ast.parse((source / "tests/NativeLinkedArtifactIdentityCliTest.py").read_text())
        methods = {node.name for node in ast.walk(fixture) if isinstance(node, ast.FunctionDef)}
        for test in cases:
            self.assertEqual(test["arguments"][1], "-v")
            self.assertIn(test["arguments"][0].removeprefix("NativeLinkedArtifactIdentity."), methods)
            self.assertEqual(test["timeout-ms"], 180000)
        for name in ("dependency-workflow", "mixed-source-workflow", "registry-publish-consume-workflow"):
            self.assertEqual(tests[name]["arguments"], ["--signer"])
            self.assertEqual(tests[name]["artifact-arguments"], [{"position": 1, "target": "registry-reference-signer"}])
        program = self.development_cli()
        selected = tests["native-linked-artifact-identity-pure-c-does-not-require-an-unused-cxx-compiler"]
        environment = dict(self.environment, **selected["environment"],
                           PATH=str(Path(sys.executable).parent) + os.pathsep + self.environment.get("PATH", ""))
        resource_check()
        result = subprocess.run([*selected["runner"], str(program), *selected["arguments"]],
                                cwd=source, env=environment, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Ran 1 test", result.stderr)
        self.assertNotIn("skipped", result.stderr)
        self.observations.append({"operation": "individual-native-publication-case", "exit-code": result.returncode,
                                  "output": result.stdout + result.stderr})

    def test_44_native_foreign_runner_configuration(self):
        import contextlib
        import importlib.util
        import io
        from unittest.mock import patch

        source = self.root / "modules/cli"
        helper = source / "tests/QualificationTools.py"
        manifest = tomllib.loads((source / "vix.toml").read_text())
        registrations = {test["name"]: test for test in manifest["tests"]}
        self.assertEqual(registrations["native-apple-toolchain-workflow"]["timeout-ms"], 90000)
        self.assertEqual(registrations["native-wasi-toolchain-workflow"]["timeout-ms"], 120000)
        self.assertEqual(registrations["native-cross-target-workflow"]["timeout-ms"], 120000)
        self.assertEqual(registrations["native-cross-target-workflow"]["when"]["architecture"], ["x86_64"])
        specification = importlib.util.spec_from_file_location("qualified_tools", helper)
        module = importlib.util.module_from_spec(specification)
        with patch.object(sys, "dont_write_bytecode", True):
            specification.loader.exec_module(module)
        with patch.dict(os.environ, {"VIX_CLI_TEST_A": "environment tool \u03c0"}, clear=True):
            self.assertEqual(module.require_tool_inputs([("VIX_CLI_TEST_A", None)]), ["environment tool \u03c0"])
            self.assertEqual(module.require_tool_inputs([("VIX_CLI_TEST_A", "explicit path with spaces")]),
                             ["explicit path with spaces"])
            with contextlib.redirect_stderr(io.StringIO()) as output, self.assertRaises(SystemExit) as missing:
                module.require_tool_inputs([("VIX_CLI_TEST_B", None)])
            self.assertEqual(missing.exception.code, 77)
            self.assertIn("VIX_CLI_TEST_B", output.getvalue())
        cases = [("NativeForeignEmissionCliTest.py", ["unavailable-cli"]),
                 ("NativeAppleToolchainCliTest.py", ["unavailable-cli"]),
                 ("NativeCrossTargetCliTest.py", ["unavailable-cli"]),
                 ("NativeWasiToolchainCliTest.py", ["--cli", "unavailable-cli"]),
                 ("ExternalAndroidToolchainCliTest.py", ["--cli", "unavailable-cli"]),
                 ("NativeAndroidToolchainCliTest.py", ["--cli", "unavailable-cli", "--signer", "unavailable-signer"])]
        environment = {name: value for name, value in self.environment.items() if not name.startswith("VIX_CLI_TEST_")}
        environment.update(PYTHONDONTWRITEBYTECODE="1", PYTHONOPTIMIZE="0")
        for script, arguments in cases:
            result = subprocess.run([sys.executable, "-B", str(source / "tests" / script), *arguments],
                                    env=environment, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 77, script + result.stdout + result.stderr)
            self.assertIn("NOT RUN", result.stderr)
            self.observations.append({"operation": "missing-foreign-qualification-input", "script": script,
                                      "observed-exit": result.returncode, "backend-qualification": "NOT RUN"})
        invalid = subprocess.run([sys.executable, "-B", str(source / "tests/ExternalAndroidToolchainCliTest.py"),
                                  "--cli", "unavailable-cli", "--toolchain", str(self.root / "missing NDK/tools/prebuilt/host")],
                                 env=environment, capture_output=True, text=True, timeout=10)
        self.assertNotIn(invalid.returncode, (0, 77))
        self.assertIn("android.toolchain.cmake", invalid.stderr)

    def test_45_native_extended_registration_listing(self):
        program = self.development_cli()
        with tempfile.TemporaryDirectory(prefix="vix-native-registration-list-") as temporary:
            environment = dict(self.environment, HOME=temporary,
                               CXX=str(Path(temporary) / "missing CXX"), CC=str(Path(temporary) / "missing CC"))
            for selection, expected in (("native-linked-artifact-identity-", 22), ("native-wasi-toolchain-workflow", 1)):
                result = subprocess.run([str(program), "test", selection, "--list"],
                                        cwd=self.root, env=environment, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                names = [line for line in result.stdout.splitlines() if line.startswith("cli::" + selection)]
                self.assertEqual(len(names), expected, result.stdout)
                self.observations.append({"operation": "native-workflow-list", "selection": selection,
                                          "declarations": len(names), "test-runners-executed": 0})

    def test_46_native_cmake_fixture_directory_ownership(self):
        runner = self.root / "modules/cli/tests/CMakeFixtureRunner.py"
        with tempfile.TemporaryDirectory(prefix="vix-cmake-runner-contract-") as temporary:
            root = Path(temporary)
            owner = root / "source with spaces \u03bb '"
            owner.mkdir()
            sentinel = owner / "sentinel"
            sentinel.write_bytes(b"maintainer data")
            proof = root / "proof"
            proof.touch()
            script = owner / "fixture.cmake"
            body = ('if(NOT EXISTS "${VIX_BIN}" OR NOT EXISTS "${VIX_INPUT}/sentinel")\n'
                    'message(FATAL_ERROR "declared input or executable lost")\nendif()\n'
                    'file(WRITE "${VIX_PROOF}" "${CMAKE_CURRENT_BINARY_DIR}")\n'
                    'file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/owned-output" "temporary")\n')
            for fail in (False, True):
                script.write_text(body + ('message(FATAL_ERROR "expected fixture failure")\n' if fail else ''))
                command = [sys.executable, "-B", str(runner), sys.executable, "--script", str(script),
                           "--executable-variable", "VIX_BIN", "--input", "VIX_INPUT=" + str(owner),
                           "--input", "VIX_PROOF=" + str(proof)]
                result = subprocess.run(command, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode == 0, not fail, result.stdout + result.stderr)
                work = Path(proof.read_text())
                self.assertNotEqual(work, owner)
                self.assertFalse(work.exists(), "fixture temporary directory survived completion/failure")
                self.assertEqual(sentinel.read_bytes(), b"maintainer data")
            program = self.development_cli()
            registrations = {test["name"]: test for test in
                             tomllib.loads((self.root / "modules/cli/vix.toml").read_text())["tests"]}
            for name in ("argument-diagnostics-workflow", "diagnostic-presentation-boundary-workflow",
                         "diagnostic-catalog-coverage-workflow", "build-target-migration-compatibility"):
                selected = registrations[name]
                environment = dict(self.environment, **selected["environment"],
                                   PATH=str(Path(sys.executable).parent) + os.pathsep + self.environment.get("PATH", ""))
                resource_check()
                result = subprocess.run([*selected["runner"], str(program), *selected["arguments"]],
                                        cwd=self.root / "modules/cli", env=environment,
                                        capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.observations.append({"operation": "isolated-cmake-compatibility-fixture", "name": name,
                                          "exit-code": result.returncode, "output": result.stdout + result.stderr})

    def test_47_native_optional_template_benchmark_targets(self):
        manifest = tomllib.loads((self.root / "modules/template/vix.toml").read_text())
        targets = {target["name"]: target for target in manifest["targets"]}
        for name in ("parse", "cache", "render"):
            target = targets[name + "-bench"]
            self.assertFalse(target["default-build"])
            self.assertEqual(target["output-name"], "template_" + name + "_bench")
            self.assertNotIn(name + "-bench", {test["target"] for test in manifest["tests"]})
        self.assertEqual(targets["render-bench"]["requires-features"], ["benchmark"])
        root_manifest = self.root / "vix.toml"
        original = root_manifest.read_text()
        declaration = 'name = "template"\npath = "modules/template"'
        self.assertEqual(original.count(declaration), 1)
        try:
            root_manifest.write_text(original.replace(declaration, declaration + '\nfeatures = ["benchmark"]', 1))
            result = subprocess.run([str(options.seed), str(self.root), "--target", "template::render-bench", "--jobs", "1"],
                                    env=self.environment, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("benchmark", result.stdout + result.stderr)
        finally:
            root_manifest.write_text(original)
        # Compile/link only; benchmark execution and the external Google
        # Benchmark provider qualification belong to the final campaign.
        self.build("template::cache-bench")
        _, tasks = self.build("template::cache-bench")
        self.assertEqual(tasks, 0)

    def test_48_native_matrix_compiler_selection(self):
        import contextlib
        import importlib.util
        import io
        from unittest.mock import patch

        program = self.development_cli()
        source = self.root / "modules/cli/tests"
        for script in ("CompilerDiagnosticMatrixCliTest.py", "CompilerWarningPolicyCliTest.py", "RuntimeSanitizerMatrixTest.py"):
            specification = importlib.util.spec_from_file_location("qualified_" + Path(script).stem, source / script)
            module = importlib.util.module_from_spec(specification)
            with patch.object(sys, "dont_write_bytecode", True):
                specification.loader.exec_module(module)
            for selected, explicit in ((None, None), ("environment compiler", None), ("environment compiler", "explicit compiler")):
                arguments = [script, str(program)] if script == "RuntimeSanitizerMatrixTest.py" else [script, "--cli", str(program)]
                if explicit:
                    arguments.extend([explicit] if script == "RuntimeSanitizerMatrixTest.py" else ["--compiler", explicit])
                environment = dict(os.environ)
                environment.pop("VIX_CLI_TEST_COMPILER", None)
                if selected:
                    environment["VIX_CLI_TEST_COMPILER"] = selected
                with patch.dict(os.environ, environment, clear=True), patch.object(sys, "argv", arguments), \
                        patch.object(module.shutil, "which", return_value=None) as lookup, \
                        patch.object(module.subprocess, "run") as execute, contextlib.redirect_stdout(io.StringIO()):
                    if script == "CompilerDiagnosticMatrixCliTest.py":
                        with self.assertRaisesRegex(AssertionError, "requested compiler is unavailable"):
                            module.main()
                    else:
                        self.assertEqual(module.main(), 77)
                    lookup.assert_called_once_with(explicit or selected or "g++")
                    execute.assert_not_called()
        manifest = tomllib.loads((self.root / "modules/cli/vix.toml").read_text())
        registrations = {test["name"]: test for test in manifest["tests"]}
        for name, timeout in (("compiler-diagnostic-matrix-clang-workflow", 180000),
                              ("compiler-warning-policy-clang-workflow", 180000),
                              ("runtime-sanitizer-matrix-clang-workflow", 900000)):
            self.assertEqual(registrations[name]["environment"]["VIX_CLI_TEST_COMPILER"], "clang++")
            self.assertEqual(registrations[name]["timeout-ms"], timeout)

    def test_49_native_managed_plugin_fixture_arguments(self):
        script = self.root / "modules/cli/tests/ManagedPluginsTest.py"
        environment = dict(self.environment, PYTHONDONTWRITEBYTECODE="1", PYTHONOPTIMIZE="0")
        for arguments in (["--help"], ["unused-cli", "legacy-parent", "legacy-fixture", "--help"],
                          ["unused-cli", "--fixture", "explicit fixture", "--help"]):
            result = subprocess.run([sys.executable, "-B", str(script), *arguments], env=environment,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("--fixture", result.stdout)
        conflict = subprocess.run([sys.executable, "-B", str(script), "unused-cli", "legacy-parent", "legacy-fixture",
                                   "--fixture", "explicit fixture"], env=environment,
                                  capture_output=True, text=True, timeout=10)
        self.assertEqual(conflict.returncode, 2)
        self.assertIn("select either", conflict.stderr)
        selected = next(test for test in tomllib.loads((self.root / "modules/cli/vix.toml").read_text())["tests"]
                        if test["name"] == "managed-plugins-workflow")
        self.assertEqual(selected["artifact-arguments"], [{"position": 1, "target": "plugin-activation-fixture"}])
        self.assertEqual(selected["timeout-ms"], 180000)

    def test_50_native_frontend_candidate_refresh(self):
        self.prepare_openssl()
        revisions = {name: subprocess.check_output(["git", "-C", str(self.repository / relative), "rev-parse", "HEAD"],
                                                    text=True).strip()
                     for name, relative in (("vix", "."), ("engine", "modules/engine"), ("cli", "modules/cli"))}
        inputs = {}
        for relative in ("vix.toml", "modules/engine/vix.toml", "modules/cli/vix.toml",
                         "modules/cli/src/project/cmake/CMakeFileApi.cpp"):
            identity = hashlib.sha256((self.root / relative).read_bytes()).hexdigest()
            self.assertEqual(identity, hashlib.sha256((self.repository / relative).read_bytes()).hexdigest())
            inputs[relative] = identity
        self.build("cli::cli")
        program = Path(self.observations[-1]["artifacts"]["cli::cli"])
        identity = hashlib.sha256(program.read_bytes()).hexdigest()
        for option in ("--version", "--help"):
            result = subprocess.run([str(program), option], env=self.environment,
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(result.stdout.strip() or result.stderr.strip())
        _, tasks = self.build("cli::cli")
        self.assertEqual(tasks, 0)
        self.assertEqual(hashlib.sha256(program.read_bytes()).hexdigest(), identity)
        self.observations.append({"operation": "native-frontend-candidate", "path": str(program),
                                  "sha256": identity, "source-revisions": revisions, "source-inputs": inputs})

    def test_51_native_bootstrap_dependency_foundation(self):
        manifest = tomllib.loads((self.root / "modules/engine/vix.toml").read_text())
        targets = {target["name"]: target for target in manifest["targets"]}
        self.assertIn("src/DependencyFile.cpp", targets["native-runtime"]["sources"])
        self.assertNotIn("src/DependencyFile.cpp", targets["engine"]["sources"])
        self.assertIn("src/CompilerDependencyFile.cpp", targets["engine"]["sources"])
        self.assertNotIn("uses", targets["dependency-file-tests"])
        self.assertEqual(targets["dependency-file-tests"]["sources"], ["tests/DependencyFileTests.cpp", "src/DependencyFile.cpp"])
        _, _, output = self.run_target("engine::dependency-file-tests")
        self.assertEqual(output, "")
        artifacts = self.observations[-1]["artifacts"]
        self.assertNotIn("engine::engine", artifacts)
        self.assertNotIn("engine::diagnostics", artifacts)
        self.assertNotIn("path::path", artifacts)
        _, tasks = self.build("engine::dependency-file-tests")
        self.assertEqual(tasks, 0)

    def test_52_native_bootstrap_wire_format(self):
        _, _, output = self.run_target("engine::bootstrap-wire-tests")
        self.assertRegex(output, r"^[1-9][0-9]* bootstrap wire checks passed\n$")
        self.assertNotIn("engine::engine", self.observations[-1]["artifacts"])
        self.assertNotIn("engine::diagnostics", self.observations[-1]["artifacts"])
        _, tasks = self.build("engine::bootstrap-wire-tests")
        self.assertEqual(tasks, 0)

    def test_53_native_bootstrap_recipe_document(self):
        _, _, output = self.run_target("engine::bootstrap-recipe-tests")
        self.assertRegex(output, r"^[1-9][0-9]* bootstrap recipe document checks passed; no tool execution\n$")
        self.assertNotIn("engine::engine", self.observations[-1]["artifacts"])
        self.assertNotIn("engine::diagnostics", self.observations[-1]["artifacts"])
        _, tasks = self.build("engine::bootstrap-recipe-tests")
        self.assertEqual(tasks, 0)

    def test_54_native_bootstrap_recipe_resolution(self):
        _, _, output = self.run_target("engine::bootstrap-recipe-resolution-tests", timeout=30)
        self.assertRegex(output, r"^[1-9][0-9]* local bootstrap recipe resolution checks passed\n$")
        bindings = self.observations[-1]["artifacts"]
        for unrelated in ("engine::engine", "engine::diagnostics"):
            self.assertNotIn(unrelated, bindings)
        _, tasks = self.build("engine::bootstrap-recipe-resolution-tests")
        self.assertEqual(tasks, 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=Path, required=True)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--c-compiler", type=Path, required=True)
    parser.add_argument("--cli", type=Path,
                        help="Explicit already built development CLI for command-only checks")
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
