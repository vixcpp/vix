"""Validate prepared CMake-consumer transport without building any component."""

import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import native_source_package_qualification as consumer


class SourceConsumers(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="source consumers Ω ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.archive = self.root / "packages.tar"
        self.output = self.root / "extracted"
        self.revision = "a" * 40

    def bundle(self, transform=None, extra=()):
        files = {"sources/engine/include/example.hpp": b"// exact fixture bytes\n",
                 "sources/engine/vix.package.toml": b'format=1\n[package]\nname="engine"\n'}
        summary = dict(format=1, revision=self.revision,
            packages=[dict(path="sources/engine", package=dict(name="engine", version="0.1.0"))],
            files=[dict(path=name, sha256=hashlib.sha256(data).hexdigest(), mode="100644")
                   for name, data in files.items()])
        if transform:
            transform(summary)
        files["packages.json"] = json.dumps(summary).encode()
        with tarfile.open(self.archive, "w") as archive:
            for name, data in files.items():
                entry = tarfile.TarInfo(name)
                entry.size, entry.mode = len(data), 0o644
                archive.addfile(entry, io.BytesIO(data))
            for entry in extra:
                archive.addfile(entry)
        return hashlib.sha256(self.archive.read_bytes()).hexdigest()

    def extract(self, identity):
        return consumer.extract_candidates(self.archive, identity, self.output, self.revision)

    def test_exact_bytes_and_declared_package_root_are_published(self):
        identity = self.bundle()
        summary, roots = self.extract(identity)
        self.assertEqual(summary["revision"], self.revision)
        self.assertEqual(roots, {"engine": self.output / "sources/engine"})
        self.assertEqual((roots["engine"] / "include/example.hpp").read_bytes(), b"// exact fixture bytes\n")

    def test_changed_transport_and_source_revision_are_rejected(self):
        identity = self.bundle()
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.extract("0" * 64)
        self.assertFalse(self.output.exists())
        identity = self.bundle(lambda value: value.update(revision="b" * 40))
        with self.assertRaisesRegex(ValueError, "source inventory"):
            self.extract(identity)
        self.assertFalse(self.output.exists())

    def test_hash_binds_copied_bytes_rather_than_a_separate_path_observation(self):
        identity = self.bundle()
        original = Path.open
        def opened(path, mode="r", *args, **kwargs):
            if path == self.archive and mode == "rb":
                return io.BytesIO(b"different transient bytes")
            return original(path, mode, *args, **kwargs)
        with patch.object(Path, "open", opened), self.assertRaisesRegex(ValueError, "SHA-256"):
            self.extract(identity)
        self.assertEqual(hashlib.sha256(self.archive.read_bytes()).hexdigest(), identity)
        self.assertFalse(self.output.exists())

    def test_traversal_links_and_duplicate_identities_publish_nothing(self):
        traversal = tarfile.TarInfo("../outside")
        link = tarfile.TarInfo("sources/alias")
        link.type, link.linkname = tarfile.SYMTYPE, "engine"
        for entry in (traversal, link):
            with self.subTest(entry=entry.name), self.assertRaises(ValueError):
                self.extract(self.bundle(extra=[entry]))
            self.assertFalse(self.output.exists())
        identity = self.bundle(lambda value: value["packages"].append(value["packages"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.extract(identity)
        self.assertFalse(self.output.exists())

    def test_existing_output_and_file_budgets_are_preserved(self):
        identity = self.bundle()
        self.output.mkdir()
        marker = self.output / "maintainer.txt"
        marker.write_text("preserve\n")
        with self.assertRaisesRegex(ValueError, "new output"):
            self.extract(identity)
        self.assertEqual(marker.read_text(), "preserve\n")
        with patch.object(consumer.packages.sources, "MAX_FILE_BYTES", 1), self.assertRaises(ValueError):
            consumer.extract_candidates(self.archive, identity, self.root / "bounded", self.revision)
        self.assertFalse((self.root / "bounded").exists())

    def test_invalid_tar_is_a_bounded_consumer_error(self):
        self.archive.write_bytes(b"not a tar archive")
        with self.assertRaisesRegex(ValueError, "valid tar"):
            self.extract(hashlib.sha256(self.archive.read_bytes()).hexdigest())
        self.assertFalse(self.output.exists())

    def test_dependency_order_preserves_transitive_installation_and_rejects_cycles(self):
        roots = {}
        for name, dependency in (("base", None), ("middle", "base"), ("app", "middle")):
            root = self.root / name
            root.mkdir()
            roots[name] = root
            (root / "vix.package.toml").write_text('format=1\n' +
                (f'[[packages]]\nname="{dependency}"\n' if dependency else ""))
        self.assertEqual(consumer.dependency_order(roots, "app"), ["base", "middle", "app"])
        (roots["base"] / "vix.package.toml").write_text('[[packages]]\nname="app"\n')
        with self.assertRaisesRegex(ValueError, "cycle"):
            consumer.dependency_order(roots, "app")
        with self.assertRaisesRegex(ValueError, "lacks"):
            consumer.dependency_order(roots, "missing")

    def test_external_installation_reuses_resource_limits_and_preserves_arguments(self):
        root = self.root / "engine source"
        root.mkdir()
        (root / "vix.package.toml").write_text("format=1\n")
        prefix = self.root / "installed prefix Ω"
        with patch.object(consumer.native, "execute", return_value="") as execute, \
             patch.object(consumer.native, "resource_check", return_value=1):
            order = consumer.install_candidates({"engine": root}, "engine", prefix,
                Path("/explicit tools/cmake"), self.root, "release", 2)
        self.assertEqual(order, ["engine"])
        commands = [list(map(str, call.args[0])) for call in execute.call_args_list]
        self.assertEqual(len(commands), 3)
        self.assertIn("-DCMAKE_INSTALL_PREFIX=" + str(prefix), commands[0])
        self.assertEqual(commands[1][-2:], ["--parallel", "1"])
        self.assertTrue(all("shell" not in call.kwargs for call in execute.call_args_list))


if __name__ == "__main__":
    unittest.main()
