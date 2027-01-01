"""Targeted installer payload assembly; data fixtures do not qualify hosts."""

import os
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

if sys.version_info < (3, 11):
    raise SystemExit("Native installer payload tests require Python 3.11 or newer")

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
import build_complete_host as assembly
from write_complete_candidate import archive_members


class InstallerPayload(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="native installer payload Ω ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.installer = self.root / "qualified installer"
        self.installer.write_bytes(b"installer byte fixture\n")
        self.runtime = self.root / "libruntime.so"
        self.runtime.write_bytes(b"runtime byte fixture\n")
        self.notice = self.root / "runtime.copyright"
        self.notice.write_bytes(b"upstream runtime license fixture\n")
        self.trust = self.root / "trust.toml"
        self.trust.write_text('format=1\n')
        self.source = self.root / "source.toml"
        self.source.write_text('manifest="https://example.invalid/release.toml"\n')
        (self.root / "unrelated-source.cpp").write_text("do not sweep input directories\n")

    def assemble(self, tree, host="x86_64-linux-gnu", libraries=None):
        assembly.assemble_native_installer_tree(ROOT, self.installer, tree, host,
            self.trust, self.source, [self.runtime] if libraries is None else libraries, [self.notice])

    def test_only_installer_runtime_and_legal_inputs_are_packaged(self):
        tree = self.root / "tree"
        self.assemble(tree)
        self.assertEqual((tree / "bin/vix-installer").read_bytes(), self.installer.read_bytes())
        if os.name != "nt":
            self.assertTrue((tree / "bin/vix-installer").stat().st_mode & 0o111)
        self.assertEqual((tree / "lib/libruntime.so").read_bytes(), self.runtime.read_bytes())
        self.assertEqual((tree / "share/licenses/runtime/runtime.copyright").read_bytes(), self.notice.read_bytes())
        for output, source in {
            "share/doc/vix/LICENSE": ROOT / "LICENSE",
            "share/doc/vix/CLI-LICENSE": ROOT / "modules/cli/LICENSE",
            "share/licenses/vix/engine.txt": ROOT / "modules/engine/LICENSE",
            "share/licenses/third-party/openssl.txt": ROOT / "third_party/openssl/LICENSE.txt",
        }.items():
            self.assertEqual((tree / output).read_bytes(), source.read_bytes())
        archive = self.root / "installer.tar.gz"
        assembly.archive_tree(tree, archive, 1700000000)
        entries = archive_members(archive)
        self.assertIn("bin/vix-installer", entries)
        self.assertIn("share/vix/trust/releases.toml", entries)
        self.assertFalse(any(name.startswith(("include/", "target-sdks/", "bootstrap/", "src/"))
                             or name.endswith((".cpp", ".hpp", "bootstrap.plan", "bootstrap.recipe"))
                             or Path(name).name in ("vix", "vix-seed", "vix-bootstrap") for name in entries))

    def test_host_layouts_are_data_contracts(self):
        for host, executable, directory, runtime_name in [
            ("aarch64-linux-gnu", "vix-installer", "lib", "libruntime.so"),
            ("x86_64-macos", "vix-installer", "lib", "libruntime.dylib"),
            ("aarch64-macos", "vix-installer", "lib", "libruntime.dylib"),
            ("x86_64-windows-msvc", "vix-installer.exe", "bin", "runtime.dll"),
            ("aarch64-windows-msvc", "vix-installer.exe", "bin", "runtime.dll"),
        ]:
            with self.subTest(host=host):
                tree = self.root / host
                runtime = self.root / runtime_name
                runtime.write_bytes(self.runtime.read_bytes())
                self.assemble(tree, host, [runtime])
                self.assertTrue((tree / "bin" / executable).is_file())
                self.assertTrue((tree / directory / runtime_name).is_file())

    def test_existing_destination_and_unknown_host_are_preserved(self):
        tree = self.root / "existing"
        tree.mkdir()
        marker = tree / "maintainer-file"
        marker.write_text("preserved")
        with self.assertRaisesRegex(ValueError, "new owned tree"):
            self.assemble(tree)
        self.assertEqual(marker.read_text(), "preserved")
        absent = self.root / "unsupported"
        with self.assertRaisesRegex(ValueError, "unsupported installer distribution host"):
            self.assemble(absent, "wasm32-wasip2")
        self.assertFalse(absent.exists())

    def test_case_folded_collisions_reject_before_writing(self):
        first, second = self.root / "Runtime.dll", self.root / "runtime.dll"
        first.write_bytes(b"first")
        second.write_bytes(b"second")
        tree = self.root / "collision"
        with self.assertRaisesRegex(ValueError, "inputs collide"):
            self.assemble(tree, "x86_64-windows-msvc", [first, second])
        self.assertFalse(tree.exists())

    def test_corrupted_copy_is_not_accepted(self):
        copy = assembly.shutil.copyfile

        def corrupt(source, output):
            result = copy(source, output)
            if Path(output).name == "vix-installer":
                data = Path(output).read_bytes()
                Path(output).write_bytes(b"X" + data[1:])
            return result

        with patch.object(assembly.shutil, "copyfile", side_effect=corrupt):
            with self.assertRaisesRegex(ValueError, "changed while being copied"):
                self.assemble(self.root / "corrupt")
        self.assertEqual(self.installer.read_bytes(), b"installer byte fixture\n")

    def prepare(self, output):
        return assembly.prepare_installer_candidate(ROOT, self.installer, output,
            "x86_64-linux-gnu", "tar.gz", "3.0.2-dev.fixture", "a" * 40,
            self.root / "sdk", self.trust, self.source, self.notice, None, 1700000000)

    def preparation_mocks(self):
        from contextlib import ExitStack
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(assembly, "native_host", return_value="x86_64-linux-gnu"))
        stack.enter_context(patch.object(assembly.platform, "system", return_value="Linux"))
        stack.enter_context(patch.object(assembly, "read_sdk_usage", return_value={
            "format": 3, "platform": "Linux", "architecture": "x86_64", "binary_abi": "ELF"}))
        stack.enter_context(patch.object(assembly, "linux_runtime", return_value=[self.runtime]))
        stack.enter_context(patch.object(assembly, "runtime_licenses", return_value=[self.notice]))
        return stack.enter_context(patch.object(assembly, "run", return_value="provisioned\n"))

    def test_candidate_inventory_follows_relocation_and_provisioning(self):
        run = self.preparation_mocks()
        output = self.root / "candidate"
        result = self.prepare(output)
        self.assertEqual(json.loads((output / "candidate.json").read_text()), result)
        self.assertEqual(result["source_sha"], "a" * 40)
        archive = output / result["file"]
        self.assertEqual(assembly.file_digest(archive, archive.stat().st_size), result["sha256"])
        self.assertIn("bin/vix-installer", result["files"])
        calls = [call.args for call in run.call_args_list]
        self.assertEqual(calls[0], ("patchelf", "--set-rpath", "$ORIGIN/../lib",
                                    str(output / "tree/bin/vix-installer")))
        self.assertEqual(calls[-1], (str(output / "tree/bin/vix-installer"), "--validate-provisioning"))
        self.assertFalse((output / "tree/bin/vix").exists())

    def test_failed_provisioning_does_not_certify_or_archive_candidate(self):
        import subprocess
        run = self.preparation_mocks()
        def execute(*arguments):
            if arguments[-1] == "--validate-provisioning":
                raise subprocess.CalledProcessError(1, arguments)
            return ""
        run.side_effect = execute
        output = self.root / "failed"
        with self.assertRaises(subprocess.CalledProcessError):
            self.prepare(output)
        self.assertFalse((output / "candidate.json").exists())
        self.assertFalse(list(output.glob("*.tar.gz")))
        with self.assertRaisesRegex(ValueError, "must not already exist"):
            self.prepare(output)

    def test_archive_corruption_does_not_certify_candidate(self):
        self.preparation_mocks()
        archive = assembly.archive_tree
        def corrupt(tree, destination, epoch):
            # Produce a valid archive with the wrong executable bytes, so the
            # content comparison must fail rather than only the archive parser.
            original = (tree / "bin/vix-installer").read_bytes()
            (tree / "bin/vix-installer").write_bytes(b"wrong bytes")
            archive(tree, destination, epoch)
            (tree / "bin/vix-installer").write_bytes(original)
        output = self.root / "bad archive"
        with patch.object(assembly, "archive_tree", side_effect=corrupt):
            with self.assertRaisesRegex(ValueError, "archive content differs|size"):
                self.prepare(output)
        self.assertFalse((output / "candidate.json").exists())

    def test_runtime_license_deduplication_and_conflicts(self):
        staged = assembly.stage_runtime_licenses([self.notice, self.notice], self.notice,
                                                 self.root / "notices")
        self.assertEqual(len(staged), 1)
        one, two = self.root / "one/pkg/copyright", self.root / "two/pkg/copyright"
        for path, content in ((one, "first"), (two, "second")):
            path.parent.mkdir(parents=True)
            path.write_text(content)
        with self.assertRaisesRegex(ValueError, "name collides"):
            assembly.stage_runtime_licenses([one, two], self.notice, self.root / "conflict notices")

    def test_invalid_preparation_identity_is_rejected_before_staging(self):
        self.preparation_mocks()
        output = self.root / "invalid"
        for version, revision in (("../escape", "a" * 40), ("3.1.0", "unknown")):
            with self.subTest(version=version, revision=revision):
                with self.assertRaisesRegex(ValueError, "portable version and exact source"):
                    assembly.prepare_installer_candidate(ROOT, self.installer, output,
                        "x86_64-linux-gnu", "tar.gz", version, revision, self.root / "sdk",
                        self.trust, self.source, self.notice, None, 1700000000)
                self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
