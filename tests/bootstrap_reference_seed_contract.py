"""Reference Seed orchestration guards; these units never invoke a compiler."""

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import bootstrap_reference_preparation as fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bootstrap_reference_seed as bootstrap


class ReferenceSeed(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.ReferencePreparation()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.prepare()
        self.output = self.fixture.root / "reference Seed output Ω"
        self.tool_root = self.fixture.root / "selected tool root"
        self.tool_root.mkdir()
        self.calls = []
        self.fail_resolve = False
        self.mutate_source = False
        self.mutate_candidate = False
        self.interrupt = False
        self.launcher_name = "vix-bootstrap.exe" if os.name == "nt" else "vix-bootstrap"
        self.seed_name = "vix-seed.exe" if os.name == "nt" else "vix-seed"
        snapshot = self.fixture.snapshot
        def reference_snapshot(repository, revision, source):
            self.assertEqual(revision, "a" * 40)
            self.source = source
            return snapshot(repository, "HEAD", source)
        self.patch(bootstrap.sources, "snapshot", reference_snapshot)
        self.patch(bootstrap.sources, "run_bootstrap_tool", self.execute)
        self.patch(bootstrap.shutil, "which", lambda name: "/explicit/entrypoint-shell")

    def patch(self, target, name, value):
        item = patch.object(target, name, value)
        item.start()
        self.addCleanup(item.stop)

    def write(self, path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        path.chmod(0o755)

    def execute(self, arguments):
        self.calls.append(arguments)
        if self.interrupt:
            raise KeyboardInterrupt()
        if arguments[0] == "/explicit/entrypoint-shell":
            index = next(index for index, argument in enumerate(arguments)
                         if Path(argument).name.startswith("stage0-"))
            self.assertEqual(Path(arguments[index + 1]), self.source)
            self.assertEqual(arguments[index + 3:], [str(self.tool_root)])
            self.write(Path(arguments[index + 2]) / "stage0-owned" / self.launcher_name, b"launcher fixture")
        elif arguments[1] == "resolve":
            if self.fail_resolve:
                raise subprocess.CalledProcessError(1, arguments)
            self.assertEqual(arguments[-2:], ["--root", "system=" + str(self.tool_root)])
            self.write(Path(arguments[4]) / "resolve-owned/bootstrap.plan", b"plan fixture")
        elif arguments[1] == "--help":
            if self.mutate_candidate:
                file = Path(arguments[0])
                file.write_bytes(b"X" + file.read_bytes()[1:])
        else:
            operation = Path(arguments[3]) / "bootstrap-owned"
            self.write(operation / ".bootstrap-complete", b"completion fixture")
            self.write(operation / "output/backend" / self.seed_name, b"completed Seed fixture")
            if self.mutate_source:
                (self.source / "code.cpp").write_text("mutated source")

    def build(self, **changes):
        values = dict(repository=self.fixture.repository, reference_directory=self.fixture.output,
                      output=self.output, tool_roots=["system=" + str(self.tool_root)])
        values.update(changes)
        return bootstrap.build(**values)

    def test_success_publishes_only_seed_and_bound_local_evidence(self):
        seed = self.build()
        self.assertEqual(seed, self.output / self.seed_name)
        self.assertEqual(seed.read_bytes(), b"completed Seed fixture")
        self.assertEqual({file.name for file in self.output.iterdir()}, {self.seed_name, "reference-build.json"})
        evidence = json.loads((self.output / "reference-build.json").read_text())
        self.assertEqual(evidence["reference_revision"], "a" * 40)
        self.assertEqual(evidence["root_order"], ["system"])
        self.assertEqual(evidence["seed_sha256"], bootstrap.sources.digest(seed))
        self.assertEqual(len(self.calls), 4)
        self.assertFalse(self.source.exists(), "temporary reference sources must be retired")
        self.assertEqual((self.fixture.repository / "code.cpp").read_text(), "unchanged source\n")

    def test_existing_output_is_preserved(self):
        self.output.mkdir()
        (self.output / "marker").write_text("preserve")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.build()
        self.assertEqual((self.output / "marker").read_text(), "preserve")
        self.assertFalse(self.calls)

    def test_invalid_bindings_and_output_execute_no_bootstrap(self):
        for changes in ({"tool_roots": []}, {"tool_roots": ["system="]},
                        {"tool_roots": ["other=" + str(self.tool_root)]},
                        {"tool_roots": ["system=" + str(self.tool_root)] * 2},
                        {"output": self.fixture.repository / "output"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.build(**changes)
        self.assertFalse(self.calls)

    def test_failed_resolution_has_no_candidate_and_retry_is_independent(self):
        self.fail_resolve = True
        with self.assertRaises(subprocess.CalledProcessError):
            self.build()
        old_source = self.source
        self.assertFalse(self.output.exists())
        self.assertFalse(old_source.exists())
        self.fail_resolve = False
        self.build()
        self.assertNotEqual(self.source, old_source)

    def test_source_mutation_does_not_publish(self):
        self.mutate_source = True
        with self.assertRaisesRegex(ValueError, "source content changed"):
            self.build()
        self.assertFalse(self.output.exists())
        self.assertEqual((self.fixture.repository / "code.cpp").read_text(), "unchanged source\n")

    def test_candidate_mutation_does_not_publish(self):
        self.mutate_candidate = True
        with self.assertRaisesRegex(ValueError, "candidate validation"):
            self.build()
        self.assertFalse(self.output.exists())

    def test_interrupted_tool_has_no_candidate(self):
        self.interrupt = True
        with self.assertRaises(KeyboardInterrupt):
            self.build()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.source.exists())

    def test_output_identity_requires_one_regular_result(self):
        root = self.fixture.root / "output inspection"
        root.mkdir()
        with self.assertRaisesRegex(ValueError, "exactly one"):
            bootstrap.unique_output(root, self.seed_name)
        for directory in ("one", "two"):
            self.write(root / directory / self.seed_name, b"candidate")
        with self.assertRaisesRegex(ValueError, "exactly one"):
            bootstrap.unique_output(root, self.seed_name)

    def test_seed_must_belong_to_the_completed_operation(self):
        def misplaced(arguments):
            self.execute(arguments)
            if len(arguments) == 4 and Path(arguments[1]).name == "bootstrap.plan":
                state = Path(arguments[3])
                seed = state / "bootstrap-owned/output/backend" / self.seed_name
                other = state / "uncompleted" / self.seed_name
                other.parent.mkdir()
                seed.rename(other)
        with patch.object(bootstrap.sources, "run_bootstrap_tool", misplaced):
            with self.assertRaisesRegex(ValueError, "completed bootstrap operation"):
                self.build()
        self.assertFalse(self.output.exists())

    def test_repository_identity_mismatch_stops_before_stage0(self):
        snapshot = bootstrap.sources.snapshot
        def different(repository, revision, destination):
            value = snapshot(repository, revision, destination)
            value["repositories"].append({"path": "unexpected", "revision": "b" * 40})
            return value
        with patch.object(bootstrap.sources, "snapshot", different):
            with self.assertRaisesRegex(ValueError, "repository revisions differ"):
                self.build()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.calls)


if __name__ == "__main__":
    unittest.main()
