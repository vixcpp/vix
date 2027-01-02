"""Exercise local composite-action boundaries without running GitHub Actions."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import native_qualification as native
import prepare_native_packages


def action_python(name):
    # Extract one explicitly delimited Python heredoc; this is not a YAML
    # parser and does not claim full workflow or foreign-shell qualification.
    lines = (ROOT / ".github/actions" / name / "action.yml").read_text().splitlines()
    starts = [(index, line) for index, line in enumerate(lines)
              if re.fullmatch(r"\s*python3(?: -B)? - <<'PY'", line)]
    if len(starts) != 1:
        raise ValueError("expected one explicit Python action body")
    start, line = starts[0]
    indent = len(line) - len(line.lstrip())
    end = next(index for index in range(start + 1, len(lines)) if lines[index] == " " * indent + "PY")
    body = "\n".join(line[indent:] for line in lines[start + 1:end])
    return compile(body, str(ROOT / ".github/actions" / name / "action.yml"), "exec")


class ActionBoundaries(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="native workflow Ω ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repository = self.root / "checkout"
        self.repository.mkdir()
        (self.repository / "bootstrap/reference/explicit-profile").mkdir(parents=True)
        self.output = self.root / "outputs"
        self.environment = self.root / "environment"
        self.variables = dict(GITHUB_WORKSPACE=str(self.repository), GITHUB_SHA="a" * 40,
            GITHUB_OUTPUT=str(self.output), GITHUB_ENV=str(self.environment),
            VIX_NATIVE_DIRECTORY=str(self.root / "operation Ω"),
            VIX_NATIVE_REFERENCE="bootstrap/reference/explicit-profile",
            VIX_NATIVE_TOOL_ROOTS=json.dumps(["system=/explicit tools Ω"]), VIX_NATIVE_OPENSSL="",
            VIX_NATIVE_VERSION="1.2.3-dev.fixture", VIX_NATIVE_TRUST="", VIX_NATIVE_SOURCE="")

    def workspace(self, changes=None):
        with patch.dict(os.environ, {**self.variables, **(changes or {})}), \
             patch.object(subprocess, "run") as execute:
            exec(action_python("native-workspace"), {"__name__": "__action_contract__"})
        return execute

    def test_reference_preparation_uses_root_revision_in_a_module_workflow(self):
        path = ROOT / ".github/workflows/bootstrap-reference-preparation.yml"
        lines = path.read_text().splitlines()
        step = next(i for i, line in enumerate(lines) if "- name: Prepare pinned source consumers" in line)
        start = next(i for i in range(step, len(lines)) if lines[i].strip() == "python3 -B - <<'PY'")
        indent = len(lines[start]) - len(lines[start].lstrip())
        end = next(i for i in range(start + 1, len(lines)) if lines[i] == " " * indent + "PY")
        code = "\n".join(line[indent:] for line in lines[start + 1:end])
        root_revision, caller_revision = "a" * 40, "b" * 40
        metadata = dict(revision=root_revision, sha256="c" * 64)
        with patch.dict(os.environ, dict(GITHUB_WORKSPACE=str(self.repository),
                GITHUB_REPOSITORY="vixcpp/engine", GITHUB_SHA=caller_revision,
                VIX_SOURCE_REVISION=root_revision, RUNNER_TEMP=str(self.root))), \
             patch.object(native, "build", return_value={"artifacts": {"cli::package-source-tool": str(self.root / "tool")}}), \
             patch.object(prepare_native_packages, "prepare", return_value=metadata) as prepare:
            exec(compile(code, str(path), "exec"), {"__name__": "__reference_preparation_contract__"})
        self.assertEqual(prepare.call_args.args[:2], (self.repository, root_revision))
        self.assertNotEqual(prepare.call_args.args[1], caller_revision)
        self.assertEqual(json.loads((self.root / "reference-packages/packages-identity.json").read_text()), metadata)

    def test_workspace_keeps_literal_roots_and_line_oriented_outputs(self):
        execute = self.workspace()
        command = execute.call_args.args[0]
        self.assertEqual(command[:2], [sys.executable, "-B"])
        self.assertEqual(command[-2:], ["--tool-root", "system=/explicit tools Ω"])
        self.assertNotIn("shell", execute.call_args.kwargs)
        lines = self.output.read_text().splitlines()
        self.assertEqual(lines, ["directory=" + self.variables["VIX_NATIVE_DIRECTORY"],
                                 "source=" + self.variables["VIX_NATIVE_DIRECTORY"] + "/sources"])

    def test_invalid_authorization_or_output_cannot_start_preparation(self):
        for change in ({"VIX_NATIVE_DIRECTORY": "invalid\noutput"}, {"VIX_NATIVE_TOOL_ROOTS": '{"system":"/usr"}'},
                       {"VIX_NATIVE_REFERENCE": "../"}):
            with self.subTest(change=change), patch.dict(os.environ, {**self.variables, **change}), \
                 patch.object(subprocess, "run") as execute, self.assertRaises(SystemExit):
                exec(action_python("native-workspace"), {"__name__": "__action_contract__"})
            execute.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_unprepared_foreign_profile_is_not_a_bootstrap_success(self):
        with patch.dict(os.environ, {**self.variables, "VIX_NATIVE_REFERENCE": "", "RUNNER_OS": "Windows", "RUNNER_ARCH": "X64"}), \
             patch.object(subprocess, "run") as execute, self.assertRaises(FileNotFoundError):
            exec(action_python("native-workspace"), {"__name__": "__action_contract__"})
        execute.assert_not_called()

    def fixture_tools(self):
        tools = self.root / "host tools"
        llvm = self.root / "LLVM tools Ω"
        tools.mkdir()
        llvm.mkdir()
        for name in ("clang", "lld", "llvm-ar", "wasm-ld"):
            path = llvm / name
            path.write_text("qualification fixture, never executed\n")
            path.chmod(0o755)
        (llvm / "clang++").symlink_to("clang")
        (llvm / "ld64.lld").symlink_to("lld")
        (llvm / "lld-link").symlink_to("lld")
        (llvm / "llvm-lib").symlink_to("llvm-ar")
        (tools / "clang++").symlink_to(llvm / "clang++")
        for name in ("g++", "aarch64-linux-gnu-g++", "aarch64-linux-gnu-gcc", "aarch64-linux-gnu-ar"):
            path = tools / name
            path.write_text("qualification fixture, never executed\n")
            path.chmod(0o755)
        android = self.root / "Android SDK Ω"
        ndk = android / "ndk/27.2.12479018/toolchains/llvm/prebuilt/linux-x86_64"
        (ndk / "bin").mkdir(parents=True)
        (ndk / "bin/clang++").write_text("pinned NDK fixture\n")
        return tools, llvm, android, ndk

    @unittest.skipIf(os.name == "nt", "Linux prerequisite action uses executable symlink aliases")
    def test_cli_fixtures_find_matching_llvm_tools_and_keep_invocation_aliases(self):
        tools, llvm, android, ndk = self.fixture_tools()
        environment = {**self.variables, "PATH": str(tools), "ANDROID_HOME": str(android)}
        with patch.dict(os.environ, environment), patch.object(subprocess, "run") as execute:
            exec(action_python("cli-qualification-prerequisites"), {"__name__": "__action_contract__"})
        execute.assert_not_called()
        lines = self.environment.read_text().splitlines()
        self.assertEqual(len(lines), 25)
        values = dict(line.split("=", 1) for line in lines)
        self.assertEqual(values["VIX_CLI_TEST_APPLE_LINKER"], str(llvm / "ld64.lld"))
        self.assertEqual(values["VIX_CLI_TEST_FOREIGN_CLANG"], str(llvm / "clang++"))
        self.assertEqual(values["VIX_CLI_TEST_HOST_CXX"], str(tools / "g++"))
        self.assertEqual(values["VIX_CLI_TEST_ANDROID_TOOLCHAIN"], str(ndk))
        self.assertEqual(values["VIX_ENGINE_TEST_ANDROID_TOOLCHAIN"], str(ndk))
        self.assertEqual(values["VIX_ENGINE_TEST_APPLE_LINKER"], str(llvm / "ld64.lld"))
        self.assertEqual(values["VIX_ENGINE_TEST_LLD_LINK"], str(llvm / "lld-link"))
        self.assertEqual(values["VIX_ENGINE_TEST_LLVM_LIB"], str(llvm / "llvm-lib"))
        self.assertEqual(values["VIX_ENGINE_TEST_WASI_COMPILER"], str(llvm / "clang++"))
        self.assertNotIn("\\n", self.environment.read_text())

    @unittest.skipIf(os.name == "nt", "Linux prerequisite action uses executable symlink aliases")
    def test_incomplete_llvm_fixture_does_not_publish_partial_environment(self):
        tools, llvm, android, _ = self.fixture_tools()
        (llvm / "ld64.lld").unlink()
        with patch.dict(os.environ, {**self.variables, "PATH": str(tools), "ANDROID_HOME": str(android)}), \
             self.assertRaisesRegex(SystemExit, "missing: ld64.lld"):
            exec(action_python("cli-qualification-prerequisites"), {"__name__": "__action_contract__"})
        self.assertFalse(self.environment.exists())

    def binaries(self, observed="vix 1.2.3-dev.fixture"):
        def build(directory, target, profile, jobs):
            return dict(artifacts={target: "/explicit native artifacts Ω/" + target.split("::")[-1]})
        with patch.dict(os.environ, self.variables), patch.object(native, "configure") as configured, \
             patch.object(native, "build", side_effect=build) as built, \
             patch.object(subprocess, "check_output", return_value=observed):
            exec(action_python("native-binaries"), {"__name__": "__action_contract__"})
        return configured, built

    def test_binaries_reuse_native_engine_and_verify_candidate_identity(self):
        configured, built = self.binaries()
        self.assertEqual([call.args[1] for call in built.call_args_list], ["cli::cli", "cli::installer", "cli::release-tool"])
        self.assertTrue(all(call.args[3] == 2 for call in built.call_args_list))
        self.assertEqual(configured.call_args.args[5], "1.2.3-dev.fixture")
        self.assertEqual(len(self.output.read_text().splitlines()), 3)
        self.assertEqual(len(self.environment.read_text().splitlines()), 3)

    def test_wrong_candidate_version_does_not_publish_action_outputs(self):
        with self.assertRaises(SystemExit):
            self.binaries("vix old-distribution")
        self.assertFalse(self.output.exists())
        self.assertFalse(self.environment.exists())


if __name__ == "__main__":
    unittest.main()
