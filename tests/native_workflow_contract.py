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
