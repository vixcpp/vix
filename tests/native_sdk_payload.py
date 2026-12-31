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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tool", required=True, type=Path)
    arguments, remaining = parser.parse_known_args()
    TOOL = arguments.tool.resolve()
    unittest.main(argv=[sys.argv[0], *remaining])
