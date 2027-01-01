"""Qualify release copying against a real native SDK publication inventory."""

import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import native_sdk_payload as payload
import build_complete_host as host_preparation
from write_complete_candidate import inventory

TOOL = None


class NativeSdkPayload(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = tempfile.TemporaryDirectory(prefix="vix native SDK inventory ")
        cls.base = Path(cls.reference.name)
        source = cls.base / "sources"
        (source / "include").mkdir(parents=True)
        (source / "include/api.h").write_text("int value();\n", encoding="utf-8")
        (source / "api.cpp").write_text("#include <api.h>\nint value(){return 42;}\n", encoding="utf-8")
        (source / "vix.toml").write_text('''format=2
[project]
name='native-sdk-inventory-fixture'
[[targets]]
name='api'
kind='static'
sources=['api.cpp']
includes={public=['include']}
[[targets.public-headers]]
root='include'
files=['api.h']
[[targets]]
name='sdk'
kind='interface'
uses={interface=['api']}
''', encoding="utf-8")
        (cls.base / "sdk.toml").write_text('''format=1
project-root='sources'
state-directory='build-state'
output-prefix='sdk'
target='sdk'
profile='release'
version='1.2.3'
revision='aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
jobs=1
[components]
Standard='api'
''', encoding="utf-8")
        environment = dict(os.environ)
        for name in ("VIX_RELEASE_SIGNING_KEY_HEX", "VIX_RELEASE_KEY_ID", "VIX_RELEASE_TRUST_FILE",
                     "CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH", "CPPFLAGS", "CFLAGS", "CXXFLAGS", "LDFLAGS"):
            environment.pop(name, None)
        for name in ("HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
            location = cls.base / name.lower()
            location.mkdir()
            environment[name] = str(location)
        result = subprocess.run([str(TOOL), "--sdk-spec", str(cls.base / "sdk.toml")],
                                env=environment, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        if result.returncode:
            raise RuntimeError("real SDK fixture preparation failed: " + result.stderr)
        cls.original = cls.base / "sdk"
        cls.provenance = json.loads((cls.original / payload.PROVENANCE).read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.reference.cleanup()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="vix SDK finite copy ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "SDK source é"
        shutil.copytree(self.original, self.source)
        self.destination = self.root / "SDK output é"

    def parse(self, value):
        return payload.parse_native_sdk_inventory(json.dumps(value).encode(), "a" * 40, "1.2.3")

    def test_actual_publication_copy_excludes_unlisted_source_files(self):
        (self.source / "include/unlisted-secret.h").write_text("not public\n")
        files = payload.copy_native_sdk_payload(self.source, self.destination, "a" * 40, "1.2.3")
        actual = {item.relative_to(self.destination).as_posix() for item in self.destination.rglob("*") if item.is_file()}
        self.assertEqual(actual, set(files))
        self.assertNotIn("include/unlisted-secret.h", files)
        for name, record in files.items():
            self.assertEqual(payload.file_digest(self.destination / name, record["bytes"]), record["sha256"])

    def test_invalid_publication_identity_and_schema(self):
        for field, value in (("format", True), ("format", 2), ("version", "1.2.4"),
                             ("distribution", "b" * 40), ("files", []), ("manifests", {}),
                             ("toolchain_identity_sha256", "missing")):
            with self.subTest(field=field, value=value):
                changed = copy.deepcopy(self.provenance)
                changed[field] = value
                with self.assertRaisesRegex(ValueError, "versioned finite|source revision or version|build evidence|manifest evidence|payload inventory"):
                    self.parse(changed)
        changed = copy.deepcopy(self.provenance)
        changed["unknown"] = "unsupported"
        with self.assertRaisesRegex(ValueError, "versioned finite"):
            self.parse(changed)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            payload.parse_native_sdk_inventory(b'{"format":1,"format":1}', "a" * 40, "1.2.3")

    def test_unsafe_paths_and_internal_apis_are_rejected(self):
        record = {"bytes": 0, "sha256": "a" * 64}
        for name in ("../outside", "/absolute", "C:/outside", "include/../outside", "include/CON.h",
                     "include/name:stream", "include/back\\slash", ".vix/object", "notes/private",
                     "include/vix/engine/Engine.hpp", "include/vix/diagnostics/Diagnostics.hpp",
                     "include/system/provider/vix/engine/Engine.hpp", "include/provider/vix/diagnostics/Diagnostics.hpp",
                     "bin/vix", payload.PROVENANCE):
            with self.subTest(name=name):
                changed = copy.deepcopy(self.provenance)
                changed["files"][name] = record
                with self.assertRaisesRegex(ValueError, "unsafe committed source path|incompatible with Windows|outside the public library payload|independent Engine or Diagnostics|self-digest cycle"):
                    self.parse(changed)

    def test_collisions_invalid_sizes_and_digest_limits(self):
        for name in ("include/API.h", "include/api.h/child"):
            changed = copy.deepcopy(self.provenance)
            changed["files"][name] = {"bytes": 0, "sha256": "a" * 64}
            with self.assertRaisesRegex(ValueError, "colli"):
                self.parse(changed)
        for key, value in (("bytes", True), ("bytes", -1), ("bytes", 1.5),
                           ("bytes", 256 * 1024 * 1024 + 1), ("sha256", "wrong"), ("extra", 1)):
            changed = copy.deepcopy(self.provenance)
            changed["files"]["include/api.h"][key] = value
            with self.assertRaisesRegex(ValueError, "invalid size or SHA-256"):
                self.parse(changed)
        changed = copy.deepcopy(self.provenance)
        del changed["files"]["vix.toml"]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.parse(changed)

    def test_corruption_is_rejected_before_output_creation(self):
        header = self.source / "include/api.h"
        header.write_bytes(b"X" + header.read_bytes()[1:])
        with self.assertRaisesRegex(ValueError, "differs from"):
            payload.copy_native_sdk_payload(self.source, self.destination, "a" * 40, "1.2.3")
        self.assertFalse(self.destination.exists())

    @unittest.skipIf(os.name == "nt", "symlink creation needs a separately qualified Windows environment")
    def test_source_alias_escape_is_rejected(self):
        header = self.source / "include/api.h"
        outside = self.root / "outside.h"
        outside.write_bytes(header.read_bytes())
        header.unlink()
        header.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "differs from"):
            payload.copy_native_sdk_payload(self.source, self.destination, "a" * 40, "1.2.3")
        self.assertFalse(self.destination.exists())

    def test_copy_mutation_does_not_produce_a_successful_inventory(self):
        original = shutil.copyfile

        def corrupt(source, destination):
            result = original(source, destination)
            content = Path(destination).read_bytes()
            if content:
                Path(destination).write_bytes(bytes([content[0] ^ 1]) + content[1:])
            return result

        with patch.object(payload.shutil, "copyfile", corrupt):
            with self.assertRaisesRegex(ValueError, "changed while being copied"):
                payload.copy_native_sdk_payload(self.source, self.destination, "a" * 40, "1.2.3")
        self.assertEqual((self.source / "include/api.h").read_bytes(), b"int value();\n")

    def test_existing_output_is_preserved(self):
        self.destination.mkdir()
        (self.destination / "owned").write_bytes(b"preserve")
        with self.assertRaises(FileExistsError):
            payload.copy_native_sdk_payload(self.source, self.destination, "a" * 40, "1.2.3")
        self.assertEqual((self.destination / "owned").read_bytes(), b"preserve")

    def test_output_cannot_pollute_immutable_source(self):
        with self.assertRaisesRegex(ValueError, "outside its immutable source prefix"):
            payload.copy_native_sdk_payload(self.source, self.source / "output", "a" * 40, "1.2.3")
        self.assertFalse((self.source / "output").exists())

    def test_native_host_tree_and_archive_use_publication_evidence(self):
        # The SDK is real; CLI bytes are explicitly a nonexecuted assembly
        # fixture. This tests packaging, never CLI or platform qualification.
        binary = self.root / "inputs" / ("vix.exe" if os.name == "nt" else "vix")
        binary.parent.mkdir()
        binary.write_bytes(b"nonexecuted CLI assembly fixture\n")
        (binary.parent / "vix-ubsan-report-hook.so").write_bytes(b"hook assembly fixture\n")
        trust = self.root / "trust.toml"
        trust.write_text("public trust fixture\n")
        source_config = self.root / "source.toml"
        source_config.write_text("public source fixture\n")
        repository = Path(__file__).resolve().parents[1]
        host = host_preparation.native_host()
        with patch.object(host_preparation, "run", side_effect=RuntimeError("unexpected tool execution")):
            host_preparation.assemble_native_host_tree(repository, self.source, binary, self.destination,
                host, binary.name, "1.2.3", "a" * 40, trust, source_config, [], [], self.root / "targets", [])
        self.assertEqual((self.destination / "bin" / binary.name).read_bytes(), binary.read_bytes())
        self.assertTrue((self.destination / "share/licenses/third-party/openssl.txt").is_file())
        self.assertFalse((self.destination / "notes").exists())
        self.assertFalse((self.destination / "bootstrap").exists())
        self.assertFalse((self.destination / "bin/vix-seed").exists())
        build = self.destination / "share/vix/release-build-info.toml"
        build.write_text('format = 1\nsource_sha = "' + 'a' * 40 + '"\nroot = "' + 'a' * 40 +
                         '"\nhost = "' + host + '"\ncli_version = "1.2.3"\nsdk = "1.2.3"\n')
        archive = self.root / "native-host.tar.gz"
        host_preparation.archive_tree(self.destination, archive, 1700000000)
        result = inventory(archive, host, "1.2.3", "a" * 40, binary.name, [])
        self.assertEqual(result["host"], host)
        header = self.destination / "include/api.h"
        header.write_bytes(b"X" + header.read_bytes()[1:])
        corrupt = self.root / "corrupt-native-host.tar.gz"
        host_preparation.archive_tree(self.destination, corrupt, 1700000000)
        with self.assertRaisesRegex(ValueError, "archived native SDK differs"):
            inventory(corrupt, host, "1.2.3", "a" * 40, binary.name, [])
        # Prebuilt target-prefix data fixture, not a WASI compilation or run.
        targets = self.root / "targets"
        target = targets / "wasm32-wasip2"
        for name, content in (("include/vix/target.hpp", "target header fixture\n"),
                              ("lib/cmake/Vix/VixConfig.cmake", "target metadata fixture\n"),
                              ("share/vix/target-sdk.toml", "format=1\nversion='1.2.3'\ntarget='wasm32-wasip2'\n")):
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        complete = self.root / "with-target-prefix"
        host_preparation.assemble_native_host_tree(repository, self.source, binary, complete,
            host, binary.name, "1.2.3", "a" * 40, trust, source_config, [], [], targets, ["wasm32-wasip2"])
        self.assertEqual(host_preparation.tree_digest(target),
                         host_preparation.tree_digest(complete / "target-sdks/wasm32-wasip2"))
        previous = host_preparation.tree_digest(complete)
        (target / "share/vix/target-sdk.toml").write_text("format=1\nversion='1.2.4'\ntarget='wasm32-wasip2'\n")
        with self.assertRaisesRegex(ValueError, "target SDK identity differs"):
            host_preparation.assemble_native_host_tree(repository, self.source, binary, self.root / "wrong-target-version",
                host, binary.name, "1.2.3", "a" * 40, trust, source_config, [], [], targets, ["wasm32-wasip2"])
        self.assertEqual(host_preparation.tree_digest(complete), previous)
        (target / "share/vix/target-sdk.toml").write_text("format=1\nversion='1.2.3'\ntarget='wasm32-wasip2'\n")
        for namespace in ("engine", "diagnostics"):
            internal = target / "include/vix" / namespace / "PrivateFromOfficialSdk.hpp"
            internal.parent.mkdir(parents=True, exist_ok=True)
            internal.write_text("independent Registry API fixture\n")
            destination = self.root / ("leaked-" + namespace)
            with self.assertRaisesRegex(ValueError, "independent Engine or Diagnostics APIs"):
                host_preparation.assemble_native_host_tree(repository, self.source, binary, destination,
                    host, binary.name, "1.2.3", "a" * 40, trust, source_config, [], [], targets, ["wasm32-wasip2"])
            self.assertFalse((destination / "target-sdks/wasm32-wasip2").exists())
            internal.unlink()

    def test_contradictory_sdk_host_observations_are_rejected(self):
        usage = host_preparation.read_sdk_usage(self.source)
        host = host_preparation.native_host()
        for field, changed in (("platform", "Android"), ("architecture", "incompatible"), ("binary_abi", "unknown")):
            with self.subTest(field=field):
                altered = dict(usage)
                altered[field] = changed
                with self.assertRaisesRegex(ValueError, "observed SDK target facts differ"):
                    host_preparation.validate_host_sdk(altered, host)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tool", required=True, type=Path)
    arguments, remaining = parser.parse_known_args()
    TOOL = arguments.tool.resolve()
    unittest.main(argv=[sys.argv[0], *remaining])
