"""Targeted orchestration contracts; these tests do not claim a Tidy run."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import native_static_analysis as analysis


class NativeAnalysisContract(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="native analysis evidence Ω ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "sources"
        self.source.mkdir()
        (self.root / "evidence").mkdir()
        self.tidy = self.root / "clang-tidy"
        self.tidy.write_text("fixture identity")
        self.sources = [self.source / name for name in ("domains/files/api.cpp", "modules/cli/src/CLI.cpp",
                        "modules/cli/tools/installer/main.cpp", "modules/cli/tools/release/main.cpp")]
        for file in self.sources:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("int value();\n")
        self.databases = [[dict(file=str(file))] for file in self.sources]
        self.calls = []
        self.output = ""

    def execute(self, command, directory, log, jobs):
        self.calls.append(command)
        log.write_text("fixture observation")
        if "--compilation-database" in command:
            database = Path(command[-1])
            database.write_text(json.dumps(self.databases.pop(0)))
        return self.output

    def invoke(self):
        with patch.object(analysis.native, "context", return_value=(self.source, self.root / "reference-seed")), \
             patch.object(analysis.native, "build", return_value=dict(artifacts={"bootstrap::seed": "/current/seed"})), \
             patch.object(analysis.native, "execute", side_effect=self.execute), \
             patch.object(analysis.native, "resource_check", return_value=1):
            analysis.analyze(self.root, self.tidy, 2)

    def test_current_seed_evidence_and_each_target_are_required(self):
        self.invoke()
        builds = [command for command in self.calls if "--compilation-database" in command]
        self.assertEqual(len(builds), 4)
        self.assertTrue(all(command[0] == "/current/seed" for command in builds))
        tidy = [command for command in self.calls if command[0] == self.tidy]
        self.assertEqual(len(tidy), 4)
        self.assertIn("--warnings-as-errors=*", tidy[0])
        self.assertNotIn("--warnings-as-errors=*", tidy[1])
        result = json.loads((self.root / "evidence/static-analysis/results.json").read_text())
        self.assertEqual(result["status"], "PASS")

    def test_empty_evidence_and_unrelated_units_cannot_pass(self):
        for data in ([], [dict(file=str(self.tidy))]):
            with self.subTest(data=data):
                self.databases = [data]
                with self.assertRaisesRegex(ValueError, "nonempty|escapes"):
                    self.invoke()
                import shutil
                shutil.rmtree(self.root / "evidence/static-analysis")

    def test_first_party_warning_does_not_publish_success(self):
        self.output = str(self.sources[0]) + ":4:2: warning: qualification fixture"
        with self.assertRaisesRegex(ValueError, "first-party diagnostic"):
            self.invoke()
        self.assertFalse((self.root / "evidence/static-analysis/results.json").exists())


if __name__ == "__main__":
    unittest.main()
