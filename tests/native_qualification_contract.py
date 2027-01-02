"""Targeted native qualification orchestration boundaries; no compiler needed."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import native_qualification as qualification


class Qualification(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="native orchestration Ω ")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "sources"
        self.source.mkdir()
        self.seed = self.root / "reference-seed" / ("vix-seed.exe" if qualification.os.name == "nt" else "vix-seed")
        self.seed.parent.mkdir()
        self.seed.write_bytes(b"explicit reference Seed fixture")
        (self.root / "qualification.json").write_text(json.dumps(dict(
            format=1, revision="a" * 40, seed_sha256=hashlib.sha256(self.seed.read_bytes()).hexdigest())))

    def test_context_requires_the_same_reference_seed(self):
        self.assertEqual(qualification.context(self.root), (self.source, self.seed))
        self.seed.write_bytes(b"replaced Seed")
        with self.assertRaisesRegex(ValueError, "verified reference"):
            qualification.context(self.root)

    def test_duplicate_metadata_is_rejected(self):
        path = self.root / "duplicate.json"
        path.write_text('{"format":1,"format":1}')
        with self.assertRaisesRegex(ValueError, "duplicate"):
            qualification.bounded_json(path)

    def test_resource_policy_never_uses_unbounded_parallelism(self):
        for jobs in (0, 3, 32, True):
            with self.subTest(jobs=jobs), self.assertRaisesRegex(ValueError, "one or two"):
                qualification.resource_check(jobs)
        if hasattr(qualification.os, "getloadavg"):
            with patch.object(qualification.os, "getloadavg", return_value=(9, 9, 9)), \
                 patch.object(qualification.Path, "exists", return_value=False):
                self.assertEqual(qualification.resource_check(2), 1)

    def test_build_preserves_target_and_profile_as_literal_arguments(self):
        artifact = self.source / ".vix/build/context/backend/program Ω"
        artifact.parent.mkdir(parents=True)
        artifact.write_bytes(b"published fixture")
        seen = []
        def execute(arguments, directory, log, jobs):
            seen.append(arguments)
            log.write_text("owned log")
            return f"Artifact [member::target]: {artifact}\nTasks executed: 0\n"
        with patch.object(qualification, "execute", side_effect=execute), \
             patch.object(qualification, "resource_check", return_value=1):
            result = qualification.build(self.root, "member::target", "release", 2)
        self.assertEqual(result["tasks"], 0)
        self.assertEqual(seen[0], [self.seed, self.source, "--target", "member::target",
                                   "--profile", "release", "--jobs", 1])
        self.assertTrue(list((self.root / "evidence").glob("*.json")))

    def test_incomplete_build_result_does_not_certify_an_artifact(self):
        artifact = self.source / ".vix/program"
        artifact.parent.mkdir()
        artifact.write_bytes(b"published fixture")
        for output, reason in [
            ("Tasks executed: 0\n", "requested artifact"),
            (f"Artifact [app]: {artifact}\n", "task statistics"),
            (f"Artifact [app]: {self.seed}\nTasks executed: 0\n", "owned context"),
        ]:
            with self.subTest(reason=reason), patch.object(qualification, "execute", return_value=output), \
                 patch.object(qualification, "resource_check", return_value=1), \
                 self.assertRaisesRegex(ValueError, reason):
                qualification.build(self.root, "app", "debug", 1)

    def test_current_seed_is_owned_and_unchanged_during_qualification(self):
        seed = self.source / ".vix/build/context/backend/vix-seed"
        seed.parent.mkdir(parents=True)
        seed.write_bytes(b"current Seed artifact fixture")
        program = seed.with_name("program")
        program.write_bytes(b"published program fixture")
        def execute(arguments, directory, log, jobs):
            self.assertEqual(arguments[0], seed)
            log.write_text("owned current Seed observation")
            return f"Artifact [app]: {program}\nTasks executed: 0\n"
        with patch.object(qualification, "execute", side_effect=execute), \
             patch.object(qualification, "resource_check", return_value=1):
            result = qualification.build(self.root, "app", "release", 1, frontend=seed)
        self.assertEqual(result["frontend_sha256"], hashlib.sha256(seed.read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError, "current artifact"), patch.object(qualification, "execute") as executed:
            qualification.build(self.root, "app", "release", 1, frontend=self.seed)
        executed.assert_not_called()
        def mutate(arguments, directory, log, jobs):
            output = execute(arguments, directory, log, jobs)
            seed.write_bytes(b"replaced during execution")
            return output
        with patch.object(qualification, "execute", side_effect=mutate), \
             patch.object(qualification, "resource_check", return_value=1), \
             self.assertRaisesRegex(ValueError, "changed during execution"):
            qualification.build(self.root, "app", "release", 1, frontend=seed)

    def test_invalid_projection_cannot_partially_replace_manifests(self):
        path = self.source / "vix.toml"
        path.write_text("original declaration")
        tool = dict(artifacts={"cli::qualification-config": "/explicit/private-tool"})
        documents = [dict(path="vix.toml", manifest="changed declaration"),
                     dict(path="../outside/vix.toml", manifest="invalid destination")]
        def process(arguments, **options):
            self.assertIn("--documents", arguments)
            options["stdout"].write(json.dumps(dict(format=1, documents=documents)).encode())
        with patch.object(qualification, "build", return_value=tool), \
             patch.object(qualification.subprocess, "run", side_effect=process), \
             self.assertRaises(ValueError):
            qualification.configure(self.root, ["member=feature"], "compiled", "on", 1)
        self.assertEqual(path.read_text(), "original declaration")
        self.assertFalse((self.root / "projection.json").exists())

    def test_provider_admission_requires_headers_archives_and_license(self):
        prefix = self.root / "provider"
        prefix.mkdir()
        with self.assertRaisesRegex(ValueError, "target headers, static libraries"):
            qualification.copy_provider(prefix, self.source / "provider")
        self.assertFalse((self.source / "provider").exists())

    def test_preparation_refuses_the_maintainer_tree_and_existing_destinations(self):
        for output in (self.root, self.source / "new-output"):
            with self.subTest(output=output), self.assertRaisesRegex(ValueError, "new directory outside"):
                qualification.prepare(self.source, "HEAD", self.root, output, ["system=/usr"], None)

    def test_sdk_uses_canonical_aliases_and_existing_native_release_tool(self):
        spec = self.source / "packages/sdk/prepare.toml"
        spec.parent.mkdir(parents=True)
        spec.write_text('format=2\n[variants.complete]\ntarget="sdk"\n'
                        '[variants.complete.components]\nStandard="standard::standard"\nHTTP="http::http"\n'
                        '[variants.core]\ntarget="sdk-core"\n[variants.core.components]\nStandard="standard::standard"\n'
                        '[variants.core.compatibility-targets]\n"Provider::Api"="provider::api"\n')
        commands = []
        def execute(arguments, directory, log, jobs):
            self.assertEqual(arguments[0:2], ["/explicit/native-release-tool", "--sdk-spec"])
            commands.append(tomllib.loads(Path(arguments[2]).read_text()))
            log.write_text("native SDK publication fixture")
            return ""
        with patch.object(qualification, "build", return_value=dict(artifacts={"cli::release-tool": "/explicit/native-release-tool"})), \
             patch.object(qualification, "execute", side_effect=execute), \
             patch.object(qualification, "resource_check", return_value=1):
            qualification.prepare_sdk(self.root, self.root / "SDK Ω", "release", "3.0.2-dev.fixture", True,
                "/target compiler/clang++", "/target compiler/clang", "wasm32-wasip2", self.root / "sysroot Ω", 1)
        self.assertEqual(commands[0]["target"], "sdk-core")
        self.assertEqual(commands[0]["components"], {"Standard": "standard::standard"})
        self.assertEqual(commands[0]["compatibility-targets"], {"Provider::Api": "provider::api"})
        self.assertEqual(commands[0]["target-triple"], "wasm32-wasip2")
        self.assertEqual(commands[0]["compiler"], "/target compiler/clang++")
        self.assertEqual(commands[0]["revision"], "a" * 40)
        self.assertEqual(commands[0]["sysroot"], str(self.root / "sysroot Ω"))
        self.assertTrue((self.root / "evidence/sdk-preparation.toml").is_file())

    def test_sdk_alias_inventory_cannot_introduce_build_rules(self):
        spec = self.source / "packages/sdk/prepare.toml"
        spec.parent.mkdir(parents=True)
        spec.write_text('format=2\nsources=["invented.cpp"]\n[variants.complete]\ntarget="sdk"\n'
                        '[variants.complete.components]\nStandard="standard::standard"\n')
        with patch.object(qualification, "build", side_effect=AssertionError("invalid metadata must not build")), \
             self.assertRaisesRegex(ValueError, "alias inventory"):
            qualification.prepare_sdk(self.root, self.root / "sdk", "release", "3.0.2", False,
                                      None, None, None, None, 1)

    def test_native_tests_are_serial_and_require_actual_passing_observations(self):
        calls = []
        output = ["Finished 2 passed, 0 failed"]
        def execute(arguments, directory, log, jobs):
            calls.append(arguments)
            self.assertEqual(jobs, 1)
            log.write_text(output[0])
            return output[0]
        with patch.object(qualification, "build", return_value=dict(artifacts={"cli::cli": "/explicit/new-cli"})), \
             patch.object(qualification, "execute", side_effect=execute):
            qualification.run_tests(self.root, "standard::args", "release", None, 2, 2)
            self.assertEqual(len(calls), 2)
            self.assertIn("--fail-fast", calls[0])
            self.assertIn("--diagnostics=off", calls[0])
            self.assertEqual(calls[0][-1], "standard::args")
            for text in ("No tests matched", "Finished 0 passed, 0 failed", "Finished 2 passed, 0 failed, 1 skipped"):
                output[0] = text
                with self.subTest(text=text), self.assertRaisesRegex(ValueError, "executed passing"):
                    qualification.run_tests(self.root, "fixture", "debug", "asan", 1, 1)
            self.assertIn("--asan", calls[-1])
            self.assertEqual(calls[-1][calls[-1].index("--preset") + 1], "dev")

    def test_failed_process_logs_survive_temporary_directory_cleanup(self):
        def execute(arguments, directory, log, jobs):
            log.write_text("specific failed native process")
            raise ValueError("build failed")
        with patch.object(qualification, "execute", side_effect=execute), \
             patch.object(qualification, "resource_check", return_value=1), \
             self.assertRaisesRegex(ValueError, "build failed"):
            qualification.build(self.root, "failed", "debug", 1)
        files = list((self.root / "evidence").glob("*.log"))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].read_text(), "specific failed native process")
        self.assertEqual(list((self.root / "evidence").glob("*.json")), [])

    def test_cross_test_options_do_not_change_the_host_frontend_build_environment(self):
        seen = []
        def execute(arguments, directory, log, jobs, environment=None):
            seen.append((arguments, environment))
            log.write_text("Finished 1 passed, 0 failed")
            return log.read_text()
        with patch.dict(qualification.os.environ, {"CXX": "selected host compiler"}), \
             patch.object(qualification, "build", return_value=dict(artifacts={"cli::cli": "/explicit/host-cli"})), \
             patch.object(qualification, "execute", side_effect=execute):
            qualification.run_tests(self.root, "wasi-args", "release", None, 1, 1,
                "wasm32-wasip2", self.root / "target SDK Ω", "target compiler Ω", "target C compiler")
            self.assertEqual(qualification.os.environ["CXX"], "selected host compiler")
        self.assertIn("wasm32-wasip2", seen[0][0])
        self.assertIn(str(self.root / "target SDK Ω"), seen[0][0])
        self.assertEqual(seen[0][1]["CXX"], "target compiler Ω")
        self.assertEqual(seen[0][1]["CC"], "target C compiler")
        with self.assertRaisesRegex(ValueError, "explicit target triple"):
            qualification.run_tests(self.root, "fixture", "debug", None, 1, 1, compiler="unscoped compiler")


    def test_cross_qualification_builds_each_target_and_never_runs_target_programs(self):
        rows = [dict(name="member::host", target="", kind="run"),
                dict(name="member::first", target="member::program", kind="run"),
                dict(name="member::repeat", target="member::program", kind="run"),
                dict(name="member::negative", target="member::negative", kind="compile-fail")]
        calls = []
        def execute(arguments, directory, log, jobs=1, environment=None):
            calls.append((arguments, environment))
            log.write_text("fixture observation")
            return json.dumps(dict(format=1, tests=rows)) if "--test-inventory=member::" in arguments else "artifact: /owned/published/module.wasm\n"
        def built(directory, target, profile, jobs):
            return dict(artifacts={target: "/current/" + target.split("::")[-1]})
        with patch.object(qualification, "build", side_effect=built), \
             patch.object(qualification, "execute", side_effect=execute), \
             patch.object(qualification, "run_tests") as checks, \
             patch.object(qualification, "resource_check", return_value=1):
            qualification.compile_tests(self.root, "member::", "debug", "wasm32-wasip2",
                                        "/target/c++", "/target/cc", self.root / "sysroot", 2)
        self.assertEqual(len(calls), 2)
        build = calls[1][0]
        self.assertEqual(build[:3], ["/current/cli", "build", "member::program"])
        self.assertEqual(build[-2:], ["--emit", "artifact"])
        self.assertEqual(calls[1][1]["CXX"], "/target/c++")
        checks.assert_called_once_with(self.root, "member::negative", "debug", None, 1, 2, "wasm32-wasip2",
                                       self.root / "sysroot", "/target/c++", "/target/cc")


if __name__ == "__main__":
    unittest.main()
