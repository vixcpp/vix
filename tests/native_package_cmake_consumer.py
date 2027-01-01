"""Build and relocate a source package's generated external CMake exports."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import unittest

import native_package_preparation as fixture

parser = argparse.ArgumentParser()
parser.add_argument("--tool", required=True, type=Path)
parser.add_argument("--cmake", type=Path)
options, remaining = parser.parse_known_args()
TOOL = options.tool.resolve(strict=True)
configured = options.cmake or os.environ.get("VIX_TEST_CMAKE_EXECUTABLE")
if not configured:
    print("NOT RUN: configure VIX_TEST_CMAKE_EXECUTABLE for external CMake compatibility", file=sys.stderr)
    raise SystemExit(77)
CMAKE = Path(configured).resolve(strict=True)
fixture.TOOL = TOOL


class NativeCmakeConsumer(unittest.TestCase):
    def test_mixed_sources_install_and_relocated_consumer_without_owner_cmake(self):
        source = fixture.NativePackagePreparation("test_pinned_sources_licenses_and_private_files")
        source.setUp()
        self.addCleanup(source.doCleanups)
        source.write("CMakeLists.txt", 'message(FATAL_ERROR "Handwritten source rules must not execute")\n')
        manifest = (source.repository / "vix.toml").read_text().replace(
            'sources=["src/core.cpp"]', 'sources=["src/core.cpp", "src/value.c"]')
        manifest += '\ndefinitions={public=[\'VIX_LITERAL_TEXT="literal $HOME;quote"\']}\n'
        manifest += 'compile={public={rtti=true}}\n'
        manifest += 'system={private=["threads"]}\n'
        manifest += '\n[[targets.source-groups]]\nwhen={os=["windows"]}\nsources=["src/windows.cpp"]\n'
        source.write("vix.toml", manifest)
        source.write("src/core.cpp", '#include <core.hpp>\nextern "C" int c_value(void);\n'
                     'template<class T> concept Addable=requires(T value){value+value;};\n'
                     'static_assert(Addable<int>);\nint value(){return 40+c_value();}\n')
        source.write("src/value.c", 'int c_value(void){return 1;}\n')
        source.write("src/windows.cpp", '#ifndef _WIN32\n#error incorrect source platform\n#endif\n'
                     'int windows_provider(){return 0;}\n')
        with (source.repository / "recipes/core.toml").open("a") as stream:
            stream.write('\n[cmake]\npackage="fixture_source"\n[cmake.exports]\ncore="fixture::core"\n')
        source.git("add", ".")
        source.git("commit", "-qm", "Exercise native source compatibility and conditional providers")
        source.revision = source.git("rev-parse", "HEAD").decode().strip()
        package = source.root / "package.tar"
        source.prepare(package)
        extracted = source.root / "extracted source Ω"
        with tarfile.open(package) as archive:
            for member in archive:
                destination = extracted.joinpath(*fixture.preparation.sources.source_path(member.name).parts)
                if member.isdir():
                    destination.mkdir(parents=True, exist_ok=True)
                else:
                    self.assertTrue(member.isfile(), member.name)
                    self.assertLessEqual(member.size, fixture.preparation.sources.MAX_FILE_BYTES)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(archive.extractfile(member).read())
        root = extracted / "sources/fixture/source-package/0.1.0"
        self.assertTrue((root / "NativeSourceTargets.cmake").is_file())
        self.assertFalse((root / "sources/CMakeLists.txt").exists())
        self.assertNotIn("add_subdirectory", (root / "CMakeLists.txt").read_text())
        environment = dict(os.environ, CMAKE_BUILD_PARALLEL_LEVEL="1")
        for name in ("CXXFLAGS", "CFLAGS", "CPPFLAGS", "LDFLAGS", "CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH"):
            environment.pop(name, None)
        def run(*arguments, cwd=None):
            result = subprocess.run(list(map(str, arguments)), cwd=cwd, env=environment,
                                    text=True, capture_output=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result
        build = source.root / "package build Ω"
        installed = source.root / "installed prefix Ω"
        run(CMAKE, "-S", root, "-B", build, "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_INSTALL_PREFIX=" + str(installed))
        run(CMAKE, "--build", build, "--config", "Release", "--parallel", "1")
        run(CMAKE, "--install", build, "--config", "Release")
        relocated = source.root / "relocated prefix Ω"
        installed.rename(relocated)
        extracted.rename(source.root / "retired source")
        for file in relocated.rglob("*.cmake"):
            self.assertNotIn(str(extracted), file.read_text(), str(file))
            self.assertNotIn(str(installed), file.read_text(), str(file))
        consumer = source.root / "independent consumer Ω"
        consumer.mkdir()
        (consumer / "main.cpp").write_text('#include <core.hpp>\n#include <string_view>\n'
            'static_assert(std::string_view{VIX_LITERAL_TEXT}=="literal $HOME;quote");\n'
            'int main(){return value()-41;}\n')
        (consumer / "CMakeLists.txt").write_text('cmake_minimum_required(VERSION 3.20)\n'
            'project(SourceConsumer LANGUAGES CXX)\n'
            'find_package(fixture_source 0.1.0 EXACT CONFIG REQUIRED)\n'
            'find_package(fixture_source 0.1.0 EXACT CONFIG REQUIRED)\n'
            'add_executable(consumer main.cpp)\ntarget_link_libraries(consumer PRIVATE fixture::core)\n')
        output = source.root / "consumer build Ω"
        run(CMAKE, "-S", consumer, "-B", output, "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_PREFIX_PATH=" + str(relocated))
        run(CMAKE, "--build", output, "--config", "Release", "--parallel", "1")
        suffix = ".exe" if os.name == "nt" else ""
        executable = next((path for path in (output / ("consumer" + suffix), output / "Release" / ("consumer" + suffix))
                           if path.is_file()), None)
        self.assertIsNotNone(executable)
        run(executable)
        with (consumer / "CMakeLists.txt").open("a") as stream:
            stream.write('set_property(TARGET consumer PROPERTY VIX_NATIVE_RTTI FALSE)\n')
        rejected = subprocess.run([str(CMAKE), "-S", str(consumer), "-B", str(source.root / "incompatible consumer"),
                                   "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_PREFIX_PATH=" + str(relocated)],
                                  env=environment, text=True, capture_output=True, timeout=60)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("VIX_NATIVE_RTTI", rejected.stdout + rejected.stderr)


if __name__ == "__main__":
    unittest.main(argv=[__file__, *remaining])
