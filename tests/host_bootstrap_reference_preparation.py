"""Check host preparation orchestration; actual compiler runs are separate."""

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_host_bootstrap_reference as preparation


class HostPreparation(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="host reference Ω ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repository = self.root / "repository"
        self.repository.mkdir()
        self.output = self.root / "accepted reference"
        self.cmake = self.root / "cmake"
        self.cmake.write_bytes(b"fixture, never executed\n")
        self.revision = "a" * 40
        self.events = []
        self.patch(preparation.native.sources, "git", side_effect=lambda *args: self.revision.encode())
        self.patch(preparation.native, "resource_check", side_effect=lambda jobs: jobs)
        self.extractor = self.patch(preparation.consumers, "extract_candidates", return_value=({}, {"engine": self.root}))
        self.patch(preparation.consumers, "install_candidates", side_effect=self.install)
        self.patch(preparation.native.sources, "snapshot", side_effect=self.snapshot)
        self.executor = self.patch(preparation.native, "execute", side_effect=self.execute)
        self.patch(preparation.native, "build", side_effect=self.build)
        self.patch(preparation.native.sources, "verify_sources", side_effect=lambda *args: self.events.append("verify"))
        self.exporter = self.patch(preparation.references, "prepare", side_effect=lambda *args: self.events.append("export"))
        self.patch(preparation.references, "read_reference", return_value={"variant": "fixture-host"})

    def patch(self, target, name, **kwargs):
        item = patch.object(target, name, **kwargs)
        result = item.start()
        self.addCleanup(item.stop)
        return result

    def snapshot(self, repository, revision, source):
        self.assertEqual((repository, revision), (self.repository, self.revision))
        source.mkdir()
        return {"revision": revision, "repositories": [{"path": ".", "revision": revision}]}

    def install(self, roots, member, prefix, cmake, work, profile, jobs):
        self.events.append("external-packages")
        self.assertEqual((member, profile, jobs), ("engine", "release", 2))
        return ["diagnostics", "engine"]

    def execute(self, arguments, work, log, jobs):
        self.events.append("external-consumer")
        if "--build" in arguments:
            external = work / "external-seed"
            external.mkdir()
            (external / ("seed_consumer.exe" if os.name == "nt" else "seed_consumer")).write_bytes(b"fixture seed")

    def build(self, directory, target, profile, jobs):
        self.events.append(target)
        self.assertEqual((profile, jobs), ("release", 2))
        executable = directory / target.split("::")[1]
        executable.write_bytes(b"fixture native output")
        return {"artifacts": {target: str(executable)}}

    def prepare(self, **changes):
        arguments = dict(repository=self.repository, revision="HEAD", archive=self.root / "packages.tar",
                         identity="b" * 64, output=self.output, variant="fixture-host", roots=["system=/explicit SDK"],
                         cmake=self.cmake, jobs=2)
        arguments.update(changes)
        return preparation.prepare(**arguments)

    def test_only_engine_owns_native_builds_and_recipe_export(self):
        result = self.prepare()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(self.events, ["external-packages", "external-consumer", "external-consumer",
                                      "bootstrap::seed", "bootstrap::launcher", "verify", "export"])
        self.assertEqual(self.exporter.call_args.args[-3:], (["system=/explicit SDK"], "fixture-host", 2))
        self.assertEqual(self.extractor.call_args.args[-1], self.revision)
        commands = [call.args[0] for call in self.executor.call_args_list]
        self.assertIn("-DVIX_SOURCE_ROOT=" + str(Path(result["evidence"]) / "sources"), commands[0])
        self.assertEqual(commands[1][-2:], ["--parallel", 2])

    def test_transport_rejection_cannot_build_or_publish(self):
        self.extractor.side_effect = ValueError("source package transport SHA-256 differs")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.prepare()
        self.executor.assert_not_called()
        self.exporter.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_invalid_variant_existing_output_and_source_output_are_rejected(self):
        self.output.mkdir()
        for changes in ({"variant": "../escape"}, {}, {"output": self.repository / "reference"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.prepare(**changes)
        self.executor.assert_not_called()

    def test_native_failure_never_exports_a_reference(self):
        with patch.object(preparation.native, "build", side_effect=ValueError("native compilation failed")):
            with self.assertRaisesRegex(ValueError, "native compilation failed"):
                self.prepare()
        self.exporter.assert_not_called()
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
