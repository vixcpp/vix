"""Qualify module orchestration boundaries without running component suites."""

import json
import os
from pathlib import Path
import sys
import tempfile
import subprocess
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import native_module_qualification as module
import native_module_integration as integration


class ModulePolicies(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="native module Ω ")
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.source = self.directory / "sources"
        (self.source / "modules/json").mkdir(parents=True)
        (self.source / "modules/json/vix.toml").write_text('format=2\n')
        (self.directory / "evidence").mkdir()
        self.targets = [dict(name="json::json", kind="interface", test=False, sources=[]),
            dict(name="json::check", kind="executable", test=True, sources=["tests/check.cpp"]),
            dict(name="json::example", kind="executable", test=False, sources=["examples/main.cpp"]),
            dict(name="json::benchmark", kind="executable", test=False, sources=["benchmarks/main.cpp"])]
        self.tests = [dict(name="json::check", kind="run", target="json::check")]

    def invoke(self, mode, matrix, **changes):
        with patch.object(module.native, "context", return_value=(self.source, self.directory / "seed")), \
             patch.object(module, "inventory", side_effect=[self.targets, self.tests]), \
             patch.object(module.native, "configure") as configured, \
             patch.object(module.native, "build", return_value=dict(artifacts={"cli::cli": "/current/native/cli"})) as built, \
             patch.object(module.native, "run_tests") as tested, \
             patch.object(module.native, "resource_check", return_value=1), \
             patch.object(module.native, "execute") as executed, \
             patch.object(module.shutil, "which", return_value="/literal tools Ω/valgrind"):
            module.qualify(self.directory, "json", mode, matrix, 2)
        self.executions = executed.call_args_list
        return configured, built, tested

    def test_native_matrix_selects_declared_roles_and_profiles(self):
        _, built, tested = self.invoke("release", dict(examples=True, benchmarks=False, build_type="Release"))
        self.assertEqual([call.args[1] for call in built.call_args_list], ["json::example"])
        self.assertEqual(tested.call_args.args[1:5], ("json::", "release", None, 1))

    def test_sanitizer_and_build_only_cases_are_distinct(self):
        configured, _, tested = self.invoke("sanitized", {})
        self.assertEqual([call.args[2] for call in configured.call_args_list], ["all", "compiled"])
        self.assertEqual([call.args[3] for call in tested.call_args_list], [None, "san"])
        self.assertEqual(tested.call_args.args[3], "san")
        configured, _, tested = self.invoke("release", {})
        self.assertEqual(configured.call_args_list[0].args[2], "all")
        self.assertIsNone(tested.call_args.args[3])
        _, built, tested = self.invoke("build", dict(tests=False, benchmarks=True))
        tested.assert_not_called()
        self.assertEqual([call.args[1] for call in built.call_args_list], ["json::benchmark"])

    def test_selected_sanitized_examples_use_the_common_native_cli_request(self):
        _, built, tested = self.invoke("sanitized", dict(examples=True))
        self.assertEqual([call.args[1] for call in built.call_args_list], ["cli::cli"])
        command = self.executions[0].args[0]
        self.assertEqual(command[:3], [Path("/current/native/cli"), "build", "json::example"])
        self.assertIn("--san", command)
        self.assertIn("--backend", command)
        self.assertEqual(tested.call_args.args[3], "san")

    def test_valgrind_uses_existing_literal_native_runner(self):
        configured, _, tested = self.invoke("valgrind", {})
        prefix = configured.call_args_list[0].kwargs["test_prefix"]
        self.assertEqual(prefix[0], "/literal tools Ω/valgrind")
        self.assertIn("--error-exitcode=99", prefix)
        self.assertEqual(configured.call_args.kwargs["test_timeouts"], {"json::check": 20000})
        self.assertIsNone(tested.call_args.args[3])

    def test_configuration_preserves_both_profiles_and_explicit_ipo(self):
        configured, _, tested = self.invoke("configuration", dict(lto="ON"))
        self.assertEqual(configured.call_args.args[3], "on")
        self.assertEqual([call.args[2] for call in tested.call_args_list], ["debug", "release"])

    def test_system_provider_replaces_complete_owned_content(self):
        provider = self.directory / "system provider Ω"
        provider.mkdir()
        (provider / "json.hpp").write_text("explicit system provider")
        staged = self.source / "third_party/nlohmann-json/include/nlohmann"
        staged.mkdir(parents=True)
        (staged / "stale.hpp").write_text("old vendor must not leak")
        with patch.object(module.native, "context", return_value=(self.source, self.directory / "seed")), \
             patch.dict(os.environ, VIX_SYSTEM_NLOHMANN_JSON=str(provider)):
            module.system_json(self.directory)
        self.assertEqual([file.name for file in staged.iterdir()], ["json.hpp"])
        record = json.loads((self.directory / "evidence/system-json-provider.json").read_text())["files"][0]
        self.assertEqual(record["sha256"], module.native.sources.digest(provider / "json.hpp"))

    def test_alias_provider_cannot_replace_existing_content(self):
        provider = self.directory / "provider"
        provider.mkdir()
        (provider / "json.hpp").write_text("provider")
        try:
            (provider / "alias.hpp").symlink_to(provider / "json.hpp")
        except OSError:
            self.skipTest("host does not permit symlink creation")
        staged = self.source / "third_party/nlohmann-json/include/nlohmann"
        staged.mkdir(parents=True)
        (staged / "original.hpp").write_text("preserve original")
        with patch.object(module.native, "context", return_value=(self.source, self.directory / "seed")), \
             patch.dict(os.environ, VIX_SYSTEM_NLOHMANN_JSON=str(provider)), self.assertRaisesRegex(ValueError, "aliased"):
            module.system_json(self.directory)
        self.assertEqual((staged / "original.hpp").read_text(), "preserve original")

    def test_integration_cannot_mutate_a_maintainer_checkout(self):
        with patch.dict(os.environ, GITHUB_ACTIONS="false"), \
             patch.object(integration.subprocess, "run") as execute, self.assertRaisesRegex(ValueError, "disposable"):
            integration.integrate(self.directory, "json", "vixcpp/json", "a" * 40)
        execute.assert_not_called()

    def test_auto_features_preserve_native_defaults(self):
        (self.source / "modules/core").mkdir()
        (self.source / "modules/core/vix.toml").write_text('format=2\n')
        target = dict(name="core::core", kind="interface", sources=[], test=False, features=["template"])
        with patch.object(module.native, "context", return_value=(self.source, self.directory / "seed")), \
             patch.object(module, "inventory", side_effect=[[target], [target], [dict(name="core::test", kind="run", target="core::test")]]), \
             patch.object(module.native, "configure") as configure, patch.object(module.native, "run_tests"):
            module.qualify(self.directory, "core", "build", dict(template_mode="AUTO", ui_mode="AUTO", openssl="ON"), 1)
        self.assertEqual(configure.call_args.args[1], ["core=openssl,template"])

    def test_benchmark_fixture_is_an_explicit_native_import(self):
        archive, headers = self.directory / "benchmark archive.a", self.directory / "benchmark headers"
        archive.write_bytes(b"fixture provider bytes; not an actual machine qualification")
        headers.mkdir()
        (headers / "benchmark.h").write_text("// explicit fixture provider\n")
        (self.source / "vix.toml").write_text('format=2\n[project]\nname="provider-fixture"\n')
        with patch.object(module.native, "context", return_value=(self.source, self.directory / "seed")), \
             patch.dict(os.environ, VIX_BENCHMARK_ARCHIVE=str(archive), VIX_BENCHMARK_HEADERS=str(headers)):
            module.benchmark_provider(self.directory)
        import tomllib
        provider = self.source / "qualification/providers/benchmark"
        target = tomllib.loads((provider / "vix.toml").read_text())["targets"][0]
        self.assertEqual(target["artifact"], "lib/library.a")
        self.assertEqual((provider / target["artifact"]).read_bytes(), archive.read_bytes())
        model = tomllib.loads((self.source / "vix.toml").read_text())
        self.assertEqual(model["workspace"]["members"], [dict(name="benchmark", path="qualification/providers/benchmark")])

    def test_runtime_checks_are_native_registrations_and_do_not_leak_between_policies(self):
        import tomllib
        path = self.source / "modules/json/vix.toml"
        original = path.read_text()
        target = dict(name="json::benchmark", kind="executable", test=False, sources=["benchmarks/main.cpp"])
        module.register_runtime_checks(self.source, "json", [target], True, False)
        tests = tomllib.loads(path.read_text())["tests"]
        self.assertEqual(tests, [{"name": "native-qualification-benchmark", "target": "benchmark", "arguments": [], "timeout-ms": 60000}])
        module.register_runtime_checks(self.source, "json", [], False, False)
        self.assertEqual(path.read_text(), original)

    def test_cli_help_checks_preserve_literal_program_arguments(self):
        import tomllib
        path = self.source / "modules/cli/vix.toml"
        path.parent.mkdir()
        path.write_text('format=2\n')
        target = dict(name="cli::cli", kind="executable", test=True, sources=["src/main.cpp"])
        module.register_runtime_checks(self.source, "cli", [target], False, True)
        registrations = tomllib.loads(path.read_text())["tests"]
        self.assertEqual([entry["arguments"] for entry in registrations], [["--help"], ["--version"], ["upgrade", "--help"]])
        self.assertTrue(all(entry["target"] == "cli" for entry in registrations))

    def test_explicit_selection_cannot_silently_accept_an_unavailable_target(self):
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.invoke("build", dict(targets=["json::missing"]))

    def test_a_member_cannot_select_another_members_targets(self):
        with self.assertRaisesRegex(ValueError, "bounded member"):
            self.invoke("build", dict(targets=["cli::cli"]))

    def test_cli_primary_target_and_wrapped_help_use_the_existing_native_test_path(self):
        path = self.source / "modules/cli/vix.toml"
        path.parent.mkdir()
        path.write_text('format=2\n')
        target = dict(name="cli::cli", kind="executable", test=True, sources=["src/main.cpp"])
        with patch.object(module.native, "context", return_value=(self.source, self.directory / "seed")), \
             patch.object(module, "inventory", side_effect=[[target], [dict(name="cli::unit", kind="run", target="cli::unit")]]), \
             patch.object(module.native, "configure") as configured, \
             patch.object(module.native, "build", return_value={}) as built, \
             patch.object(module.native, "run_tests") as tested, \
             patch.object(module.shutil, "which", return_value="/literal tools Ω/valgrind"):
            module.qualify(self.directory, "cli", "valgrind", dict(targets=["cli::cli"], examples=True, tests=False), 1)
        self.assertEqual([call.args[1] for call in built.call_args_list], ["cli::cli"])
        self.assertTrue(all(call.kwargs["test_prefix"] is None for call in configured.call_args_list))
        self.assertEqual(tested.call_args.args[1], "cli::native-qualification-")
        import tomllib
        registrations = tomllib.loads(path.read_text())["tests"]
        self.assertTrue(all(entry["runner"][0] == "/literal tools Ω/valgrind" for entry in registrations))

    def test_configuration_campaign_restores_engine_projected_defaults_between_cases(self):
        baseline = self.source / "vix.toml"
        original = b'format=2\n# canonical declaration fixture\n'
        baseline.write_bytes(original)
        frontend = self.source / ".vix/frontend"
        frontend.parent.mkdir()
        frontend.write_bytes(b"current host frontend")
        seen = []
        def qualify(directory, member, mode, configuration, jobs, retained):
            seen.append(baseline.read_bytes())
            baseline.write_text('format=2\n# preceding explicit OFF or runner policy\n')
            module.native.sources.write_json(self.directory / "evidence/module-qualification.json", dict(status="PASS"))
        arguments = ["native_module_qualification.py", "--directory", str(self.directory), "--member", "json", "--mode", "build",
                     "--policies", '[{"examples":false},{"examples":true}]']
        with patch.object(sys, "argv", arguments), \
             patch.object(module.native, "context", return_value=(self.source, self.directory / "seed")), \
             patch.object(module.native, "build", return_value=dict(artifacts={"cli::cli": str(frontend)})), \
             patch.object(module.native, "configure", return_value={"vix.toml": original}), \
             patch.object(module, "qualify", side_effect=qualify):
            module.main()
        self.assertEqual(seen, [original, original])


class ExactModuleIntegration(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="exact native gitlinks Ω ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "root"
        self.root.mkdir()
        self.module = self.root / "modules/json"
        self.module.mkdir(parents=True)
        for directory in (self.root, self.module):
            self.git(directory, "init", "-q")
            self.git(directory, "config", "user.name", "Integration fixture")
            self.git(directory, "config", "user.email", "fixture@example.invalid")
        (self.module / "vix.toml").write_text('format=2\n')
        self.git(self.module, "add", "vix.toml")
        self.git(self.module, "commit", "-qm", "Record original fixture")
        self.before = self.git(self.module, "rev-parse", "HEAD")
        self.git(self.module, "remote", "add", "origin", "https://github.com/vixcpp/json.git")
        self.git(self.root, "update-index", "--add", "--cacheinfo", "160000," + self.before + ",modules/json")
        (self.root / "maintainer.txt").write_text("preserve source\n")
        self.git(self.root, "add", "maintainer.txt")
        self.git(self.root, "commit", "-qm", "Record pinned integration fixture")
        (self.module / "vix.toml").write_text('format=2\n# requested fixture revision\n')
        self.git(self.module, "add", "vix.toml")
        self.git(self.module, "commit", "-qm", "Record requested fixture revision")
        self.requested = self.git(self.module, "rev-parse", "HEAD")
        self.git(self.module, "checkout", "-q", "--detach", self.before)

    @staticmethod
    def git(directory, *arguments):
        return subprocess.check_output(["git", "-C", str(directory), *arguments], text=True).strip()

    def test_exact_gitlink_snapshot_without_network_or_push(self):
        original = subprocess.run
        commands = []
        def execute(command, *arguments, **keywords):
            commands.append(command)
            if len(command) > 3 and command[3] == "fetch":
                self.assertEqual(command[-2:], ["origin", self.requested])
                return subprocess.CompletedProcess(command, 0)
            return original(command, *arguments, **keywords)
        with patch.dict(os.environ, GITHUB_ACTIONS="true", GITHUB_WORKSPACE=str(self.root)), \
             patch.object(integration.subprocess, "run", side_effect=execute):
            revision = integration.integrate(self.root, "json", "vixcpp/json", self.requested)
        self.assertEqual(self.git(self.root, "rev-parse", "HEAD"), revision)
        self.assertEqual(self.git(self.root, "ls-tree", "HEAD", "modules/json").split()[2], self.requested)
        self.assertEqual(self.git(self.root, "status", "--porcelain"), "")
        self.assertFalse(any("push" in command for command in commands))

    def test_dirty_checkout_and_repository_mismatch_remain_untouched(self):
        original = self.git(self.root, "rev-parse", "HEAD")
        marker = self.root / "maintainer.txt"
        marker.write_text("preserve modified source\n")
        with patch.dict(os.environ, GITHUB_ACTIONS="true", GITHUB_WORKSPACE=str(self.root)):
            for repository, reason in (("vixcpp/json", "clean"), ("vixcpp/other", "identity")):
                with self.assertRaisesRegex(ValueError, reason):
                    integration.integrate(self.root, "json", repository, self.requested)
        self.assertEqual(self.git(self.root, "rev-parse", "HEAD"), original)
        self.assertEqual(marker.read_text(), "preserve modified source\n")


if __name__ == "__main__":
    unittest.main()
