#!/usr/bin/env python3
"""Targeted source candidate preparation with the real Engine metadata tool."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import prepare_native_packages as preparation

TOOL = None


class NativePackagePreparation(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="vix-native-package-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repository = self.root / "sources with spaces"
        self.repository.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Source Package Fixture")
        self.git("config", "user.email", "source-package@example.invalid")
        self.write(".gitignore", "notes/\n.vix/\n")
        self.write("LICENSE", "Minimal source license fixture, not a product license.\n")
        self.write("README.md", "Committed source documentation\n")
        self.write("vix.toml", '''format=2
[project]
name="source-fixture"
cxx-standard="c++20"
[[targets]]
name="core"
kind="static"
sources=["src/core.cpp"]
includes={public=["include"]}
''')
        self.write("src/core.cpp", '#include <core.hpp>\nint value(){return 41;}\n')
        self.write("include/core.hpp", '#pragma once\nint value();\n')
        self.write("CMakeLists.txt", '''cmake_minimum_required(VERSION 3.20)
project(source_fixture LANGUAGES CXX)
add_library(source_core STATIC src/core.cpp)
target_include_directories(source_core PUBLIC include)
''')
        self.write("vix.package.toml", '''format=1
[package]
source="registry"
registry="vix"
publisher="fixture"
name="source-package"
version="0.1.0"
[integration]
type="native-vix"
include-roots=["include"]
[[exports]]
name="core"
project-target="core"
''')
        self.write("recipes/core.toml", '''format=1
contract="vix.package.toml"
primary-member="."
[exports]
core="core"
[headers]
"."=["include"]
''')
        self.git("add", ".")
        self.git("commit", "-qm", "Record source package fixture")
        self.revision = self.git("rev-parse", "HEAD").decode().strip()

    def git(self, *arguments):
        return preparation.sources.git(self.repository, *arguments)

    def write(self, name, text):
        file = self.repository / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def prepare(self, output):
        return preparation.prepare(self.repository, self.revision, TOOL, ["recipes/core.toml"], output)

    def test_pinned_sources_licenses_and_private_files(self):
        self.write("README.md", "Preserve the maintainer's uncommitted changes\n")
        self.write("notes/private.md", "Private tracking must never enter a package\n")
        self.write(".vix/object.o", "Build cache must never enter a package\n")
        output = self.root / "package.tar"
        result = self.prepare(output)
        self.assertEqual(result["revision"], self.revision)
        with tarfile.open(output) as archive:
            names = archive.getnames()
            prefix = "sources/fixture/source-package/0.1.0/"
            self.assertIn(prefix + "vix.toml", names)
            self.assertIn(prefix + "vix.package.toml", names)
            self.assertIn(prefix + "LICENSE", names)
            self.assertEqual(archive.extractfile(prefix + "sources/src/core.cpp").read(),
                             b'#include <core.hpp>\nint value(){return 41;}\n')
            self.assertFalse(any("notes/" in name or "/.git/" in name or "/.vix/" in name for name in names))
            provenance = json.load(archive.extractfile(prefix + "source-provenance.json"))
            self.assertEqual(provenance["repositories"], [{"path": ".", "revision": self.revision}])
            self.assertNotIn(str(self.root), json.dumps(provenance))
        self.assertEqual((self.repository / "README.md").read_text(), "Preserve the maintainer's uncommitted changes\n")

    def test_prepared_identity_is_independent_of_temporary_paths(self):
        first = self.prepare(self.root / "first.tar")
        second = self.prepare(self.root / "second.tar")
        self.assertEqual(first["sha256"], second["sha256"])

    def test_public_directory_alias_keeps_portable_target_and_complete_headers(self):
        self.write("include/detail/value.hpp", "#pragma once\nint alias_value();\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Record target header directory")
        object_id = subprocess.run(["git", "-C", str(self.repository), "hash-object", "-w", "--stdin"],
            input=b"detail", stdout=subprocess.PIPE, check=True).stdout.decode().strip()
        self.git("update-index", "--add", "--cacheinfo", "120000," + object_id + ",include/alias")
        self.git("commit", "-qm", "Record pinned public directory alias")
        self.revision = self.git("rev-parse", "HEAD").decode().strip()
        output = self.root / "alias.tar"
        self.prepare(output)
        with tarfile.open(output) as archive:
            prefix = "sources/fixture/source-package/0.1.0/sources/include/"
            alias = archive.getmember(prefix + "alias")
            self.assertTrue(alias.issym())
            self.assertEqual(alias.linkname, "detail")
            self.assertEqual(archive.extractfile(prefix + "detail/value.hpp").read(),
                             b"#pragma once\nint alias_value();\n")

    def test_existing_output_is_preserved(self):
        output = self.root / "existing.tar"
        output.write_bytes(b"working source artifact")
        with self.assertRaisesRegex(ValueError, "destination must be absent"):
            self.prepare(output)
        self.assertEqual(output.read_bytes(), b"working source artifact")

    def test_corruption_with_restored_timestamps_is_not_published(self):
        original = preparation.sources.write_archive

        def corrupt(bundle, inventory, members, archive):
            file = bundle / "sources/fixture/source-package/0.1.0/sources/src/core.cpp"
            observed = file.stat()
            file.write_bytes(file.read_bytes().replace(b"return 41", b"return 42"))
            os.utime(file, ns=(observed.st_atime_ns, observed.st_mtime_ns))
            return original(bundle, inventory, members, archive)

        output = self.root / "corrupt.tar"
        with patch.object(preparation.sources, "write_archive", side_effect=corrupt):
            with self.assertRaisesRegex(ValueError, "content changed during archiving"):
                self.prepare(output)
        self.assertFalse(output.exists())

    def test_interruption_before_publication_and_retry(self):
        output = self.root / "retry.tar"
        with patch.object(preparation.sources, "write_archive", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.prepare(output)
        self.assertFalse(output.exists())
        self.assertEqual(self.prepare(output)["packages"], 1)

    def test_concurrent_publication_never_overwrites_a_winner(self):
        original = os.link
        barrier = threading.Barrier(2)
        output = self.root / "concurrent.tar"

        def publish(source, destination):
            barrier.wait(timeout=20)
            return original(source, destination)

        def prepare():
            try:
                return self.prepare(output)
            except FileExistsError:
                return None

        with patch.object(preparation.os, "link", side_effect=publish), ThreadPoolExecutor(max_workers=2) as workers:
            futures = [workers.submit(prepare) for _ in range(2)]
            results = [future.result(timeout=30) for future in futures]
        self.assertEqual(sum(value is not None for value in results), 1)
        winner = next(value for value in results if value is not None)
        self.assertEqual(preparation.sources.digest(output), winner["sha256"])

    def test_recipe_fields_and_paths_are_strict(self):
        file = self.root / "invalid.toml"
        for contents in ('format=true\n', 'format=2\n', 'format=1\nunknown=true\n',
                         'format=1\ncontract=42\n'):
            with self.subTest(contents=contents):
                file.write_text(contents)
                with self.assertRaises(ValueError):
                    preparation.recipe(file)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--tool", type=Path, required=True)
    arguments, rest = parser.parse_known_args()
    TOOL = arguments.tool.resolve(strict=True)
    sys.argv = [sys.argv[0], *rest]
    unittest.main()
