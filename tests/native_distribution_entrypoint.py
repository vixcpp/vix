"""Distribution preparation accepts native evidence without a CMake fallback."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_complete_host as preparation
import native_cli_installation as installation


class NativeDistributionEntrypoint(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="native distribution entrypoint Ω ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.definitions = self.root / "definitions.json"
        self.definitions.write_text(json.dumps(dict(hosts=[dict(host="x86_64-linux-gnu", executable="vix",
                                                               archive="tar.gz")], target_sdks=[])))
        self.output = self.root / "candidate"
        self.arguments = ["build_complete_host.py", "--definitions", str(self.definitions),
            "--host", "x86_64-linux-gnu", "--version", "1.2.3", "--source-sha", "a" * 40,
            "--cli-sha", "b" * 40, "--source-ref", "refs/heads/next", "--cli", str(self.root / "cli"),
            "--sdk", str(self.root / "sdk"), "--targets", str(self.root / "targets"),
            "--trust", str(self.root / "trust.toml"), "--source-config", str(self.root / "source.toml"),
            "--openssl-license", str(self.root / "openssl.txt"), "--output", str(self.output)]

    def invoke(self, usage, extra=()):
        with patch.object(sys, "argv", [*self.arguments, *extra]), \
             patch.object(preparation, "native_host", return_value="x86_64-linux-gnu"), \
             patch.object(preparation, "read_sdk_usage", return_value=usage):
            return preparation.main()

    def test_legacy_sdk_does_not_reactivate_internal_cmake(self):
        with patch.object(preparation, "run", side_effect=AssertionError("unexpected tool")) as execute:
            with self.assertRaisesRegex(ValueError, "native build publication evidence"):
                self.invoke(dict(format=2))
        execute.assert_not_called()
        self.assertFalse((self.output / "tree").exists())
        self.assertEqual(list(self.output.glob("*.tar.gz")), [])

    def test_cmake_build_directory_cannot_replace_native_evidence(self):
        with patch.object(preparation, "run", side_effect=AssertionError("unexpected tool")) as execute:
            with self.assertRaisesRegex(ValueError, "--sdk-build is obsolete"):
                self.invoke(dict(format=3), ["--sdk-build", "legacy-build"])
        execute.assert_not_called()
        self.assertFalse((self.output / "tree").exists())

    def test_existing_candidate_is_preserved_before_any_preparation(self):
        self.output.mkdir()
        marker = self.output / "candidate.json"
        marker.write_text("existing qualified content\n")
        with patch.object(preparation, "run", side_effect=AssertionError("unexpected tool")):
            with self.assertRaisesRegex(ValueError, "must not already exist"):
                self.invoke(dict(format=3))
        self.assertEqual(marker.read_text(), "existing qualified content\n")

    def test_missing_runtime_preparation_tool_cannot_start_a_build(self):
        with patch.object(installation.native, "context", return_value=(self.root, self.root / "seed")), \
             patch.object(installation.platform, "system", return_value="Linux"), \
             patch.object(installation.shutil, "which", return_value=None), \
             patch.object(installation.native, "prepare_sdk") as build, \
             self.assertRaisesRegex(ValueError, "explicit host runtime tool: patchelf"):
            installation.qualify(self.root, 1)
        build.assert_not_called()


if __name__ == "__main__":
    unittest.main()
