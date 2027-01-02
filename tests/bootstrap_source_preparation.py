#!/usr/bin/env python3
"""Targeted source preparation tests; no compiler or upstream build is run."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / "scripts/prepare_bootstrap_sources.py"
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("prepare_bootstrap_sources", MODULE)
preparation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preparation)


class SourcePreparation(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="vix-source-preparation-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repository = self.root / "repository ' Ω"
        self.repository.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Source Preparation Test")
        self.git("config", "user.email", "source-preparation@example.invalid")
        (self.repository / ".gitignore").write_text("notes/\n.vix/\n", encoding="utf-8")
        (self.repository / "README.md").write_bytes(b"committed documentation\r\n")
        (self.repository / "vix.toml").write_text("format = 2\n", encoding="utf-8")
        self.archive = self.root / "official-source.tar.gz"
        # A minimal local dependency fixture, never presented as real OpenSSL.
        license_file = self.root / "LICENSE.txt"
        license_file.write_bytes(b"upstream test license\n")
        with tarfile.open(self.archive, "w:gz") as stream:
            stream.add(license_file, arcname="fixture/LICENSE.txt")
        provider = self.repository / "third_party/openssl"
        provider.mkdir(parents=True)
        (provider / "LICENSE.txt").write_bytes(license_file.read_bytes())
        (provider / "provenance.toml").write_text(
            'format = 1\nversion = "1.2.3"\nlicense = "fixture-license"\n'
            'archive = "https://example.invalid/official-source.tar.gz"\n'
            f'archive-sha256 = "{preparation.digest(self.archive)}"\n'
            'license-path = "LICENSE.txt"\n[[files]]\npath = "LICENSE.txt"\n'
            f'sha256 = "{preparation.digest(license_file)}"\n', encoding="utf-8")
        self.commit()

    def git(self, *arguments):
        return preparation.git(self.repository, *arguments)

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "Record source fixture")
        return self.git("rev-parse", "HEAD").decode().strip()

    def test_committed_bytes_and_ignored_maintainer_files(self):
        (self.repository / "README.md").write_bytes(b"uncommitted maintainer documentation\n")
        (self.repository / "notes").mkdir()
        (self.repository / "notes/private.md").write_text("private\n")
        (self.repository / ".vix").mkdir()
        (self.repository / ".vix/object.o").write_bytes(b"build output")
        (self.repository / "untracked.cpp").write_bytes(b"untracked source")
        source = self.root / "snapshot"
        inventory = preparation.snapshot(self.repository, "HEAD", source)
        self.assertEqual((source / "README.md").read_bytes(), b"committed documentation\r\n")
        self.assertFalse((source / "notes").exists())
        self.assertFalse((source / ".vix").exists())
        self.assertFalse((source / ".git").exists())
        self.assertFalse((source / "untracked.cpp").exists())
        preparation.verify_sources(source, inventory)
        self.assertEqual((self.repository / "README.md").read_bytes(), b"uncommitted maintainer documentation\n")

    def test_gitlinks_use_pinned_commits_without_advancing_checkout(self):
        child = self.repository / "member"
        child.mkdir()
        subprocess.run(["git", "-C", str(child), "init", "-q"], check=True)
        environment = dict(os.environ, GIT_AUTHOR_NAME="Fixture", GIT_COMMITTER_NAME="Fixture",
                           GIT_AUTHOR_EMAIL="fixture@example.invalid", GIT_COMMITTER_EMAIL="fixture@example.invalid")
        (child / "header.hpp").write_bytes(b"41\n")
        subprocess.run(["git", "-C", str(child), "add", "."], check=True)
        subprocess.run(["git", "-C", str(child), "commit", "-qm", "Initial fixture"], env=environment, check=True)
        pinned = preparation.git(child, "rev-parse", "HEAD").decode().strip()
        self.git("update-index", "--add", "--cacheinfo", "160000," + pinned + ",member")
        self.git("commit", "-qm", "Pin fixture member")
        (child / "header.hpp").write_bytes(b"42\n")
        subprocess.run(["git", "-C", str(child), "commit", "-qam", "Advance fixture"], env=environment, check=True)
        head = preparation.git(child, "rev-parse", "HEAD")
        source = self.root / "snapshot"
        inventory = preparation.snapshot(self.repository, "HEAD", source)
        self.assertEqual((source / "member/header.hpp").read_bytes(), b"41\n")
        self.assertIn({"path": "member", "revision": pinned}, inventory["repositories"])
        self.assertEqual(preparation.git(child, "rev-parse", "HEAD"), head)
        self.assertEqual((child / "header.hpp").read_bytes(), b"42\n")
        selected = self.root / "selected-member"
        subset = preparation.snapshot(self.repository, "HEAD", selected, {"member/header.hpp"})
        self.assertEqual([item["path"] for item in subset["files"]], ["member/header.hpp"])
        self.assertEqual((selected / "member/header.hpp").read_bytes(), b"41\n")
        self.assertFalse((selected / "README.md").exists())
        preparation.verify_sources(selected, subset)
        self.assertEqual(preparation.git(child, "rev-parse", "HEAD"), head)

    def test_restored_timestamp_does_not_certify_changed_sources(self):
        source = self.root / "snapshot"
        inventory = preparation.snapshot(self.repository, "HEAD", source)
        file = source / "README.md"
        before = file.stat()
        file.write_bytes(file.read_bytes().replace(b"committed", b"COMMITTED"))
        os.utime(file, ns=(before.st_atime_ns, before.st_mtime_ns))
        with self.assertRaisesRegex(ValueError, "source content changed"):
            preparation.verify_sources(source, inventory)

    def test_selected_files_keep_exact_committed_bytes(self):
        (self.repository / "README.md").write_bytes(b"maintainer changes remain local\n")
        source = self.root / "selected"
        inventory = preparation.snapshot(self.repository, "HEAD", source, {"README.md"})
        self.assertEqual([item["path"] for item in inventory["files"]], ["README.md"])
        self.assertEqual((source / "README.md").read_bytes(), b"committed documentation\r\n")
        self.assertFalse((source / "vix.toml").exists())
        preparation.verify_sources(source, inventory)
        self.assertEqual((self.repository / "README.md").read_bytes(), b"maintainer changes remain local\n")

    def test_selected_inventory_refuses_missing_files(self):
        with self.assertRaisesRegex(ValueError, "missing committed files"):
            preparation.snapshot(self.repository, "HEAD", self.root / "missing", {"absent.hpp"})
        with self.assertRaisesRegex(ValueError, "empty or excessive"):
            preparation.snapshot(self.repository, "HEAD", self.root / "empty", set())

    def test_replacement_refs_cannot_change_a_pinned_revision(self):
        original = self.git("rev-parse", "HEAD").decode().strip()
        (self.repository / "README.md").write_bytes(b"replacement content\n")
        replacement = self.commit()
        self.git("replace", original, replacement)
        source = self.root / "original"
        inventory = preparation.snapshot(self.repository, original, source)
        self.assertEqual(inventory["revision"], original)
        self.assertEqual((source / "README.md").read_bytes(), b"committed documentation\r\n")

    def test_partial_clone_cannot_acquire_missing_source_objects(self):
        self.git("config", "uploadpack.allowFilter", "true")
        clone = self.root / "partial-source"
        subprocess.run(["git", "clone", "--quiet", "--no-checkout", "--filter=blob:none",
                        self.repository.as_uri(), str(clone)],
                       env=dict(os.environ, GIT_ALLOW_PROTOCOL="file", GIT_TERMINAL_PROMPT="0"),
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        blob = self.git("rev-parse", "HEAD:README.md").strip()
        before = preparation.git(clone, "cat-file", "--batch-all-objects", "--batch-check=%(objectname)")
        self.assertNotIn(blob, before.splitlines(), "fixture did not leave the source blob unavailable")
        with self.assertRaisesRegex(ValueError, "Git object"):
            preparation.snapshot(clone, "HEAD", self.root / "incomplete-source", {"README.md"})
        after = preparation.git(clone, "cat-file", "--batch-all-objects", "--batch-check=%(objectname)")
        self.assertEqual(before, after, "source preparation acquired a missing object implicitly")

    def test_invalid_paths(self):
        for name in ("", ".", "../escape", "/absolute", "a/../b", "a//b", "a\\b", ".git/config", "notes/private.md", "control\x1b", "C:input", "aux.hpp", "file."):
            with self.subTest(name=name), self.assertRaises(ValueError):
                preparation.source_path(name)

    @unittest.skipIf(os.name == "nt", "case-insensitive fixture cannot be created on Windows")
    def test_directory_case_collisions_are_rejected(self):
        (self.repository / "Headers").mkdir()
        (self.repository / "headers").mkdir()
        (self.repository / "Headers/one.hpp").write_text("one\n")
        (self.repository / "headers/two.hpp").write_text("two\n")
        self.commit()
        with self.assertRaisesRegex(ValueError, "case-insensitive source collision"):
            preparation.snapshot(self.repository, "HEAD", self.root / "snapshot")

    @unittest.skipIf(os.name == "nt", "symlink creation requires additional Windows privilege")
    def test_internal_symlink_and_executable_mode(self):
        file = self.repository / "tool.sh"
        file.write_bytes(b"#!/bin/sh\nexit 0\n")
        file.chmod(0o755)
        (self.repository / "alias").symlink_to("tool.sh")
        self.commit()
        source = self.root / "snapshot"
        inventory = preparation.snapshot(self.repository, "HEAD", source)
        preparation.verify_sources(source, inventory)
        self.assertEqual(os.readlink(source / "alias"), "tool.sh")
        self.assertTrue((source / "tool.sh").stat().st_mode & 0o111)
        (source / "tool.sh").chmod(0o644)
        with self.assertRaisesRegex(ValueError, "executable mode changed"):
            preparation.verify_sources(source, inventory)

    def test_pinned_directory_alias_retains_directory_type(self):
        headers = self.repository / "include"
        headers.mkdir()
        (headers / "value.hpp").write_bytes(b"verified upstream header\n")
        nested = self.repository / "asio"
        nested.mkdir()
        self.commit()
        # Record the portable Git blob directly: the checkout's symlink spelling
        # and privilege policy must not determine the committed source identity.
        object_id = subprocess.run(["git", "-C", str(self.repository), "hash-object", "-w", "--stdin"],
            input=b"../include", stdout=subprocess.PIPE, check=True).stdout.decode().strip()
        self.git("update-index", "--add", "--cacheinfo", "120000," + object_id + ",asio/include")
        self.git("commit", "-qm", "Record portable directory link")
        bundle = self.root / "bundle"
        bundle.mkdir()
        source = bundle / "sources"
        inventory = preparation.snapshot(self.repository, "HEAD", source)
        self.assertTrue((source / "asio/include").is_symlink())
        self.assertTrue((source / "asio/include").is_dir())
        self.assertEqual((source / "asio/include/value.hpp").read_bytes(), b"verified upstream header\n")
        self.assertEqual(preparation.portable_source_link_target(os.readlink(source / "asio/include")), "../include")
        preparation.verify_sources(source, inventory)
        archive = bundle / "sources.tar"
        preparation.write_archive(bundle, inventory, ["sources/" + item["path"] for item in inventory["files"]], archive)
        with tarfile.open(archive) as stream:
            alias = stream.getmember("sources/asio/include")
            self.assertTrue(alias.issym())
            self.assertEqual(alias.linkname, "../include")
        (source / "asio/include").unlink()
        (source / "asio/include").symlink_to(preparation.native_source_link_target("../different"), target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "source content changed"):
            preparation.verify_sources(source, inventory)

    def test_native_link_separators_preserve_portable_blob_identity(self):
        for value in ("../include", "../headers Ω/file.hpp", "folder/../target", "./same", "a//b"):
            with self.subTest(value=value):
                native = preparation.native_source_link_target(value, windows=True)
                self.assertNotIn("/", native)
                self.assertEqual(preparation.portable_source_link_target(native, windows=True), value)
                self.assertEqual(preparation.native_source_link_target(value, windows=False), value)
        self.assertNotEqual(preparation.portable_source_link_target("..\\different", windows=True), "../include")

    def test_link_types_use_the_complete_pinned_namespace(self):
        links = {"asio/include": "../include", "headers": "asio/include", "file": "headers/value.hpp"}
        files = {*links, "include/value.hpp"}
        self.assertEqual(preparation.source_link_directories(links, files),
                         {"asio/include": True, "headers": True, "file": False})
        for links, files, reason in [
            ({"alias": "../outside"}, {"alias"}, "escapes"),
            ({"alias": "missing"}, {"alias"}, "missing"),
            ({"alias": "file/../file"}, {"alias", "file"}, "non-directory"),
            ({"a": "b", "b": "a"}, {"a", "b"}, "cyclic"),
            ({"alias": "."}, {"alias", "alias/child"}, "collides"),
        ]:
            with self.subTest(links=links), self.assertRaisesRegex(ValueError, reason):
                preparation.source_link_directories(links, files)

    @unittest.skipIf(os.name == "nt", "symlink creation requires additional Windows privilege")
    def test_escaping_symlink_is_rejected(self):
        (self.repository / "outside").symlink_to("../official-source.tar.gz")
        self.commit()
        with self.assertRaisesRegex(ValueError, "escapes its source closure"):
            preparation.snapshot(self.repository, "HEAD", self.root / "snapshot")

    def test_corrupted_dependency_and_license_are_rejected(self):
        source = self.root / "snapshot"
        preparation.snapshot(self.repository, "HEAD", source)
        self.archive.write_bytes(b"corrupted archive")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            preparation.copy_openssl_archive(source, self.archive, self.root / "dependencies/archive.tar.gz")
        (source / "third_party/openssl/LICENSE.txt").write_bytes(b"wrong license")
        with self.assertRaisesRegex(ValueError, "license/provenance"):
            preparation.copy_openssl_archive(source, self.archive, self.root / "other/archive.tar.gz")

    def export_fixture(self, arguments):
        # Only preparation orchestration is mocked. Real recipe/entrypoint
        # analysis and execution have their own independent Engine/Seed tests.
        path = Path(arguments[-1])
        path.write_bytes(b"opaque test export\n")
        (path.parent / "not-for-distribution.receipt").write_bytes(b"private build evidence")

    def prepare(self, destination, version=None):
        return preparation.prepare(self.repository, "HEAD", destination, Path(sys.executable),
                                   self.archive, ["system=/usr"], "fixture-posix", 1, version)

    def test_source_release_identity_is_bound_inside_and_outside_archive(self):
        for version in ("3.0.2-dev.architecture-local", "3.1.0"):
            (self.repository / "VERSION").write_text(version + "\n", encoding="ascii")
            self.commit()
            output = self.root / version
            with patch.object(preparation, "run_seed", side_effect=self.export_fixture):
                archive = self.prepare(output, version)
            identity = json.loads((output / "archive.json").read_text())
            self.assertEqual(identity["version"], version)
            self.assertEqual(identity["sha256"], preparation.digest(archive))
            with tarfile.open(archive) as stream:
                manifest = json.load(stream.extractfile("bootstrap/source-bundle.json"))
            self.assertEqual(manifest["version"], version)
            self.assertEqual(manifest["revision"], identity["revision"])

    def test_release_identity_rejects_missing_stale_or_uncommitted_authority(self):
        authority = self.repository / "VERSION"
        for committed, working in ((None, None), ("3.0.2", "3.1.0")):
            if committed is not None:
                authority.write_text(committed + "\n", encoding="ascii")
                self.commit()
                authority.write_text(working + "\n", encoding="ascii")
            output = self.root / "mismatching-version"
            with patch.object(preparation, "run_seed") as exporter:
                with self.assertRaisesRegex(ValueError, "committed VERSION authority"):
                    self.prepare(output, "3.1.0")
                exporter.assert_not_called()
            self.assertFalse(output.exists())
        self.assertEqual(authority.read_text(), "3.1.0\n")

    def test_invalid_source_release_identity_does_not_execute_or_publish(self):
        for version in ("", "../version", "3.1.0\nother", "3.1.0-", "3.1.0." + "a" * 128, True):
            with self.subTest(version=version), patch.object(preparation, "run_seed") as exporter:
                output = self.root / "invalid-version"
                with self.assertRaisesRegex(ValueError, "bounded release identity"):
                    self.prepare(output, version)
                exporter.assert_not_called()
                self.assertFalse(output.exists())

    def test_orchestration_delegates_all_exports_and_archives_only_inventory(self):
        output = self.root / "distribution"
        with patch.object(preparation, "run_seed", side_effect=self.export_fixture) as exporter:
            archive = self.prepare(output)
        self.assertEqual(exporter.call_count, 3)
        for invocation in exporter.call_args_list:
            self.assertEqual(invocation.args[0][0], str(Path(sys.executable).resolve()))
        with tarfile.open(archive) as stream:
            members = {item.name: item for item in stream}
            self.assertIn("dependencies/openssl.tar.gz", members)
            self.assertIn("bootstrap/source-bundle.json", members)
            self.assertFalse(any("receipt" in name or "/notes/" in name or "/.git/" in name for name in members))
            self.assertEqual(stream.extractfile("sources/README.md").read(), b"committed documentation\r\n")
        identity = json.loads((output / "archive.json").read_text())
        self.assertEqual(identity["sha256"], preparation.digest(archive))

    def test_export_failure_and_interruption_publish_nothing(self):
        for failure in (subprocess.CalledProcessError(1, ["seed"]), KeyboardInterrupt()):
            output = self.root / "distribution"
            with patch.object(preparation, "run_seed", side_effect=failure):
                with self.assertRaises(type(failure)):
                    self.prepare(output)
            self.assertFalse(output.exists())
            self.assertEqual(list(self.root.glob(".vix-source-*")), [])

    def test_existing_output_is_preserved(self):
        destination = self.root / "existing"
        destination.mkdir()
        (destination / "maintainer.txt").write_bytes(b"preserve me")
        with patch.object(preparation, "run_seed") as exporter:
            with self.assertRaisesRegex(ValueError, "already exists"):
                self.prepare(destination)
            exporter.assert_not_called()
        self.assertEqual((destination / "maintainer.txt").read_bytes(), b"preserve me")

    def test_modified_sources_during_export_are_not_archived(self):
        def mutate(arguments):
            self.export_fixture(arguments)
            (Path(arguments[1]) / "README.md").write_bytes(b"changed by an exporter")
        with patch.object(preparation, "run_seed", side_effect=mutate):
            with self.assertRaisesRegex(ValueError, "source content changed"):
                self.prepare(self.root / "invalid")
        self.assertFalse((self.root / "invalid").exists())

    def test_archive_identity_is_independent_of_staging_paths(self):
        with patch.object(preparation, "run_seed", side_effect=self.export_fixture):
            first = self.prepare(self.root / "first")
            second = self.prepare(self.root / "second")
        self.assertEqual(preparation.digest(first), preparation.digest(second))

    def test_archive_refuses_changed_source_content(self):
        bundle = self.root / "bundle"
        bundle.mkdir()
        inventory = preparation.snapshot(self.repository, "HEAD", bundle / "sources")
        (bundle / "sources/README.md").write_bytes(b"different source content\r\n")
        members = ["sources/" + item["path"] for item in inventory["files"]]
        with self.assertRaisesRegex(ValueError, "content changed during archiving"):
            preparation.write_archive(bundle, inventory, members, bundle / "invalid.tar")


if __name__ == "__main__":
    unittest.main()
