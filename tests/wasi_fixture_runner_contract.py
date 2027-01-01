"""Check the host adapter without claiming a Wasmtime execution qualification."""

import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("wasi_fixture_runner", Path(__file__).with_name("WasiFixtureRunner.py"))
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class Adapter(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="WASI runner contract Ω ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.artifact = self.root / "module with spaces.wasm"
        self.artifact.write_bytes(b"\0asm\1\0\0\0")
        self.environment = patch.dict(os.environ, {"VIX_WASMTIME_EXECUTABLE": "configured runtime Ω"})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_literal_arguments_and_observed_status(self):
        with patch.object(runner.subprocess, "run", return_value=subprocess.CompletedProcess([], 17)) as execute:
            status = runner.run(["--runtime-argument=-S", "--runtime-argument=tcp=y", "--", str(self.artifact),
                                 "denied", "$HOME;not a shell", ""])
        self.assertEqual(status, 17)
        self.assertEqual(execute.call_args.args[0], ["configured runtime Ω", "run", "-S", "tcp=y",
                                                   str(self.artifact), "denied", "$HOME;not a shell", ""])
        self.assertNotIn("shell", execute.call_args.kwargs)
        self.assertNotIn("start_new_session", execute.call_args.kwargs)
        self.assertNotIn("capture_output", execute.call_args.kwargs)

    def test_preopen_is_private_and_cleaned_on_success_or_failure(self):
        opened = []
        def execute(command, **_):
            self.assertEqual(command[:3], ["configured runtime Ω", "run", "--dir"])
            host, guest = command[3].split("::")
            self.assertEqual(guest, "/workspace")
            host = Path(host)
            self.assertTrue(host.is_dir())
            self.assertNotEqual(host, self.root)
            self.assertFalse((host / "private").exists())
            (host / "private").write_text("owned by one invocation")
            opened.append(host)
            if len(opened) == 2:
                raise OSError("runtime could not start")
            return subprocess.CompletedProcess(command, 0)
        with patch.object(runner.subprocess, "run", side_effect=execute):
            self.assertEqual(runner.run(["--preopen-workspace", "--", str(self.artifact)]), 0)
            with self.assertRaisesRegex(OSError, "could not start"):
                runner.run(["--preopen-workspace", "--", str(self.artifact)])
        self.assertEqual(len(set(opened)), 2)
        self.assertTrue(all(not path.exists() for path in opened))
        self.assertTrue(self.artifact.exists())

    def test_required_version_precedes_execution(self):
        with patch.object(runner.subprocess, "run", side_effect=[
                subprocess.CompletedProcess([], 0, "wasmtime 49.0.3 (verified fixture)\n", ""),
                subprocess.CompletedProcess([], 0)]) as execute:
            self.assertEqual(runner.run(["--require-version=49.0.3", "--", str(self.artifact)]), 0)
        self.assertEqual(execute.call_count, 2)
        self.assertEqual(execute.call_args_list[0].args[0], ["configured runtime Ω", "--version"])

    def test_incompatible_versions_never_execute_the_artifact(self):
        for status, text in ((0, "wasmtime 49.0.30"), (0, "wasmtime 50.0.0"), (1, "wasmtime 49.0.3")):
            with self.subTest(status=status, text=text), patch.object(runner.subprocess, "run",
                    return_value=subprocess.CompletedProcess([], status, text, "")) as execute:
                with self.assertRaisesRegex(ValueError, "requires Wasmtime 49.0.3"):
                    runner.run(["--require-version=49.0.3", "--", str(self.artifact)])
                self.assertEqual(execute.call_count, 1)

    def test_missing_artifact_or_invalid_configuration_never_starts_a_process(self):
        with patch.object(runner.subprocess, "run") as execute:
            for arguments in (["--", str(self.root / "missing")],
                              ["--require-version=latest", "--", str(self.artifact)]):
                with self.assertRaises(ValueError):
                    runner.run(arguments)
            with patch.dict(os.environ, {"VIX_WASMTIME_EXECUTABLE": ""}):
                with self.assertRaisesRegex(ValueError, "available host runtime"):
                    runner.run(["--", str(self.artifact)])
        execute.assert_not_called()

    def test_signal_status_is_not_reported_as_a_pass(self):
        with patch.object(runner.subprocess, "run", return_value=subprocess.CompletedProcess([], -15)):
            self.assertEqual(runner.run(["--", str(self.artifact)]), 143)


if __name__ == "__main__":
    unittest.main()
