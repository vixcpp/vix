"""Targeted native source projection and external CMake provider consumers."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import native_package_preparation as fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_native_cmake as preparation
import native_qualification as native

parser = argparse.ArgumentParser()
parser.add_argument("--tool", required=True, type=Path)
parser.add_argument("--cmake", type=Path)
options, remaining = parser.parse_known_args()
TOOL = options.tool.resolve(strict=True)
CMAKE = options.cmake or os.environ.get("VIX_TEST_CMAKE_EXECUTABLE")
if not CMAKE:
    print("NOT RUN: explicitly configure the external CMake consumer tool", file=sys.stderr)
    raise SystemExit(77)
CMAKE = Path(CMAKE).resolve(strict=True)


class ExternalSourceCompatibility(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture.NativePackagePreparation("test_pinned_sources_licenses_and_private_files")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.source = self.fixture.repository
        self.output = self.fixture.root / "external package Ω"
        self.fixture.write("packages/cmake/compatibility.toml", '''format=1
[packages.core]
name="fixture_cmake"
version="1.2.3"
[packages.core.exports]
core={target="core",alias="fixture::core"}
''')
        self.fixture.write("CMakeLists.txt", 'message(FATAL_ERROR "Owner CMake rules must never execute")\n')

    def prepare(self):
        return preparation.prepare(self.source, TOOL, "core", self.output)

    def run_tool(self, *arguments, expected=0):
        native.resource_check(1)
        environment = dict(os.environ, CMAKE_BUILD_PARALLEL_LEVEL="1")
        for name in ("CFLAGS", "CXXFLAGS", "CPPFLAGS", "LDFLAGS", "CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH"):
            environment.pop(name, None)
        result = subprocess.run(list(map(str, arguments)), env=environment, text=True, capture_output=True, timeout=120)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def test_explicit_provider_build_install_and_relocated_consumer(self):
        self.fixture.write("provider/vix.toml", '''format=2
[project]
name="provider"
[[targets]]
name="headers"
kind="interface"
definitions={interface=["PROVIDED_VALUE=41"]}
''')
        with (self.source / "vix.toml").open("a") as stream:
            stream.write('[[targets.local-uses]]\nmember="provider"\ntarget="headers"\nvisibility="private"\n'
                         '[[workspace.members]]\nname="provider"\npath="provider"\n')
        with (self.source / "packages/cmake/compatibility.toml").open("a") as stream:
            stream.write('[packages.core.providers]\n"provider::headers"={alias="Provider::Headers",package="Provider",minimum="1.0.0"}\n')
        self.fixture.write("src/detail/value.hpp", '#pragma once\ninline constexpr int adjustment=0;\n')
        self.fixture.write("src/core.cpp", '#include <core.hpp>\n#include "detail/value.hpp"\nint value(){return PROVIDED_VALUE+adjustment;}\n')
        receipt = self.prepare()
        self.assertEqual(receipt["external_packages"], {"Provider": "1.0.0"})
        self.assertFalse((self.output / "vix.package.toml").exists())
        self.assertFalse((self.output / "vix.toml").exists())
        self.assertFalse((self.output / "sources/CMakeLists.txt").exists())
        self.assertFalse((self.output / "sources/provider").exists())
        self.assertTrue((self.output / "sources/src/detail/value.hpp").is_file())
        self.assertTrue((self.output / "sources/LICENSE").is_file())
        provider = self.fixture.root / "explicit provider Ω"
        provider.mkdir()
        (provider / "ProviderConfig.cmake").write_text('if(NOT TARGET Provider::Headers)\n'
            'add_library(Provider::Headers INTERFACE IMPORTED)\n'
            'set_target_properties(Provider::Headers PROPERTIES INTERFACE_COMPILE_DEFINITIONS "PROVIDED_VALUE=41")\nendif()\n')
        (provider / "ProviderConfigVersion.cmake").write_text('set(PACKAGE_VERSION "1.0.0")\nset(PACKAGE_VERSION_COMPATIBLE TRUE)\n')
        build, prefix = self.fixture.root / "build", self.fixture.root / "prefix"
        missing = self.run_tool(CMAKE, "-S", self.output, "-B", self.fixture.root / "missing provider", expected=1)
        self.assertIn("Provider", missing.stdout + missing.stderr)
        self.run_tool(CMAKE, "-S", self.output, "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
                      "-DCMAKE_PREFIX_PATH=" + str(provider), "-DCMAKE_INSTALL_PREFIX=" + str(prefix))
        self.run_tool(CMAKE, "--build", build, "--parallel", "1")
        self.run_tool(CMAKE, "--install", build)
        self.assertTrue((prefix / "share/licenses/fixture_cmake/sources/LICENSE").is_file())
        relocated = self.fixture.root / "relocated prefix Ω"
        prefix.rename(relocated)
        self.output.rename(self.fixture.root / "retired compatibility source")
        consumer = self.fixture.root / "consumer"
        consumer.mkdir()
        (consumer / "main.cpp").write_text('#include <core.hpp>\nint main(){return value()-41;}\n')
        (consumer / "CMakeLists.txt").write_text('cmake_minimum_required(VERSION 3.20)\nproject(Consumer LANGUAGES CXX)\n'
            'find_package(fixture_cmake 1.2.3 EXACT CONFIG REQUIRED)\nadd_executable(consumer main.cpp)\n'
            'target_link_libraries(consumer PRIVATE fixture::core)\n')
        output = self.fixture.root / "consumer build"
        self.run_tool(CMAKE, "-S", consumer, "-B", output, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
                      "-DCMAKE_PREFIX_PATH=" + str(relocated) + ";" + str(provider))
        self.run_tool(CMAKE, "--build", output, "--parallel", "1")
        self.run_tool(output / ("consumer.exe" if os.name == "nt" else "consumer"))

    def test_missing_license_preserves_sources_and_does_not_publish(self):
        (self.source / "LICENSE").unlink()
        original = (self.source / "src/core.cpp").read_bytes()
        with self.assertRaisesRegex(ValueError, "license"):
            self.prepare()
        self.assertFalse(self.output.exists())
        self.assertEqual((self.source / "src/core.cpp").read_bytes(), original)

    def test_input_mutation_during_materialization_cannot_publish(self):
        original = preparation.packages.generated
        def mutate(stage, relative, data, records):
            if relative == "sources/src/core.cpp":
                source = self.source / "src/core.cpp"
                observed = source.stat()
                source.write_bytes(source.read_bytes().replace(b"41", b"42"))
                os.utime(source, ns=(observed.st_atime_ns, observed.st_mtime_ns))
            return original(stage, relative, data, records)
        with patch.object(preparation.packages, "generated", side_effect=mutate), self.assertRaisesRegex(ValueError, "changed"):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_malformed_boundaries_do_not_start_the_metadata_tool(self):
        file = self.source / "packages/cmake/compatibility.toml"
        for content in ('format=true\n[packages]\n', 'format=1\n[packages.core]\nname="bad)command"\nversion="1.0.0"\nexports={}\n'):
            file.write_text(content)
            with patch.object(preparation.subprocess, "run") as execute, self.assertRaises(ValueError):
                self.prepare()
            execute.assert_not_called()
            self.assertFalse(self.output.exists())

    def test_private_tracking_cannot_enter_a_compatibility_candidate(self):
        self.fixture.write("notes/private.md", "Private fixture tracking must remain local\n")
        file = self.source / "packages/cmake/compatibility.toml"
        file.write_text(file.read_text().replace('version="1.2.3"', 'version="1.2.3"\nnotices=["notes/private.md"]'))
        with self.assertRaisesRegex(ValueError, "unsafe committed source path.*notes/private"):
            self.prepare()
        self.assertFalse(self.output.exists())
        self.assertEqual((self.source / "notes/private.md").read_text(), "Private fixture tracking must remain local\n")


if __name__ == "__main__":
    unittest.main(argv=[__file__, *remaining])
