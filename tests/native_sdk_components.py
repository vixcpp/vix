"""Real external CMake consumers of optional native SDK component closures."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

parser = argparse.ArgumentParser()
parser.add_argument("--tool", required=True, type=Path)
parser.add_argument("--cmake", type=Path)
options, remaining = parser.parse_known_args()
TOOL = options.tool.resolve(strict=True)
configured = options.cmake or os.environ.get("VIX_TEST_CMAKE_EXECUTABLE")
if not configured:
    print("NOT RUN: configure VIX_TEST_CMAKE_EXECUTABLE for external SDK consumers", file=sys.stderr)
    raise SystemExit(77)
CMAKE = Path(configured).resolve(strict=True)


class OptionalComponents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="native SDK component closure Ω ")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name)
        source = cls.root / "source"
        (source / "include").mkdir(parents=True)
        (source / "include/api.h").write_text("int value();\n")
        (source / "api.cpp").write_text("int value(){return 41;}\n")
        (source / "vix.toml").write_text('''format=2
[project]
name="sdk-component-closure"
cxx-standard="c++20"
[[targets]]
name="core"
kind="static"
sources=["api.cpp"]
includes={public=["include"]}
[[targets.public-headers]]
root="include"
files=["api.h"]
[[targets]]
name="tls"
kind="interface"
uses={interface=["core"]}
[[targets]]
name="http"
kind="interface"
uses={interface=["core"]}
[[targets]]
name="https"
kind="interface"
uses={interface=["http","tls"]}
[[targets]]
name="sdk"
kind="interface"
uses={interface=["https"]}
''')
        spec = cls.root / "sdk.toml"
        spec.write_text('''format=1
project-root="source"
state-directory="state"
output-prefix="prefix"
target="sdk"
profile="release"
version="1.2.3"
revision="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
jobs=1
[components]
Standard="core"
TLS="tls"
HTTP="http"
HTTPS="https"
[compatibility-targets]
"Provider::Core"="core"
''')
        cls.environment = dict(os.environ, CMAKE_BUILD_PARALLEL_LEVEL="1")
        for name in ("CXXFLAGS", "CFLAGS", "CPPFLAGS", "LDFLAGS", "CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH",
                     "VIX_RELEASE_SIGNING_KEY_HEX", "VIX_RELEASE_TRUST_FILE"):
            cls.environment.pop(name, None)
        result = subprocess.run([str(TOOL), "--sdk-spec", str(spec)], env=cls.environment,
                                text=True, capture_output=True, timeout=120)
        if result.returncode:
            raise RuntimeError("native SDK fixture did not build: " + result.stdout + result.stderr)
        cls.prefix = cls.root / "relocated prefix Ω"
        (cls.root / "prefix").rename(cls.prefix)
        source.rename(cls.root / "retired source")
        metadata = json.loads((cls.prefix / "share/vix/native-sdk-usage.json").read_text())
        if set(metadata["components"]) != {"Standard", "TLS", "HTTP", "HTTPS"}:
            raise RuntimeError("native SDK fixture lost its declared component inventory")

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def configure(self, body, expected=None, build=False):
        case = Path(tempfile.mkdtemp(prefix="consumer Ω ", dir=self.root))
        (case / "CMakeLists.txt").write_text('cmake_minimum_required(VERSION 3.23)\n'
            'project(OptionalSdkConsumer LANGUAGES CXX)\n' + body)
        if build:
            (case / "main.cpp").write_text('#include <api.h>\nint main(){return value()-41;}\n')
        arguments = [str(CMAKE), "-S", str(case), "-B", str(case / "build"),
                     "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_PREFIX_PATH=" + str(self.prefix),
                     "-DCMAKE_DISABLE_FIND_PACKAGE_OpenSSL=TRUE"]
        if os.name == "nt":
            arguments.append("-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreadedDLL")
        result = subprocess.run(arguments, env=self.environment, text=True, capture_output=True, timeout=60)
        if expected is not None:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(expected, result.stdout + result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        if build:
            result = subprocess.run([str(CMAKE), "--build", str(case / "build"), "--config", "Release", "--parallel", "1"],
                                    env=self.environment, text=True, capture_output=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            name = "consumer.exe" if os.name == "nt" else "consumer"
            executable = next(path for path in (case / "build" / name, case / "build/Release" / name) if path.is_file())
            result = subprocess.run([str(executable)], env=self.environment, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_default_lookup_does_not_load_optional_components(self):
        self.configure('find_package(Vix REQUIRED)\nfind_package(Vix REQUIRED COMPONENTS Standard)\n'
            'if(TARGET vix::tls_experimental OR TARGET vix::http_experimental OR TARGET vix::http_tls_experimental)\n'
            'message(FATAL_ERROR "Optional component loaded without an explicit request")\nendif()\n'
            'if(NOT TARGET Provider::Core)\nmessage(FATAL_ERROR "Declared provider compatibility alias is missing")\nendif()\n'
            'add_executable(consumer main.cpp)\ntarget_link_libraries(consumer PRIVATE vix::vix_standard)\n', build=True)

    def test_incremental_requests_load_exact_transitive_closures_once(self):
        self.configure('''find_package(Vix REQUIRED COMPONENTS HTTPExperimental)
if(NOT TARGET vix::http_experimental OR TARGET vix::tls_experimental OR TARGET vix::http_tls_experimental)
  message(FATAL_ERROR "HTTP request loaded an unrelated TLS closure")
endif()
find_package(Vix REQUIRED COMPONENTS TLSExperimental)
find_package(Vix REQUIRED COMPONENTS HTTPSTLSExperimental)
get_target_property(original_links vix::http_tls_experimental INTERFACE_LINK_LIBRARIES)
find_package(Vix REQUIRED COMPONENTS HTTPSTLSExperimental)
if(NOT TARGET vix::tls_experimental OR NOT TARGET vix::http_tls_experimental)
  message(FATAL_ERROR "Explicit component request lost transitive targets")
endif()
get_target_property(links vix::http_tls_experimental INTERFACE_LINK_LIBRARIES)
if(NOT links STREQUAL original_links)
  message(FATAL_ERROR "Repeated optional lookup duplicated its linkage requirements")
endif()
add_executable(consumer main.cpp)
target_link_libraries(consumer PRIVATE vix::http_tls_experimental)
''', build=True)

    def test_compatibility_entrypoint_loads_its_component(self):
        self.configure('find_package(Vix REQUIRED)\ninclude("${Vix_DIR}/VixTlsTargets.cmake")\n'
            'if(NOT TARGET vix::tls_experimental OR TARGET vix::http_experimental)\n'
            'message(FATAL_ERROR "Explicit TLS compatibility entrypoint lost component isolation")\nendif()\n')

    def test_missing_component_is_rejected_with_its_name(self):
        self.configure('find_package(Vix REQUIRED COMPONENTS Network)\n', expected="Network")

    def test_provider_name_conflicts_are_rejected(self):
        self.configure('add_library(Provider::Core INTERFACE IMPORTED)\nfind_package(Vix REQUIRED)\n',
                       expected="alias already belongs to another provider")

    def test_independent_apis_cannot_enter_the_official_sdk(self):
        manifest = self.root / "retired source/vix.toml"
        original = manifest.read_bytes()
        spec = self.root / "excluded-api.toml"
        for namespace in ("engine", "diagnostics"):
            with self.subTest(namespace=namespace):
                header = self.root / "retired source/include/vix" / namespace / "Interface.hpp"
                header.parent.mkdir(parents=True, exist_ok=True)
                header.write_text("// Explicit excluded-API fixture.\n")
                output = "excluded-" + namespace
                spec.write_text((self.root / "sdk.toml").read_text().replace('project-root="source"',
                    'project-root="retired source"').replace('output-prefix="prefix"', 'output-prefix=' + json.dumps(output)))
                try:
                    manifest.write_text(original.decode().replace('files=["api.h"]',
                        'files=["api.h",' + json.dumps("vix/" + namespace + "/Interface.hpp") + ']'))
                    result = subprocess.run([str(TOOL), "--sdk-spec", str(spec)], env=self.environment,
                                            text=True, capture_output=True, timeout=120)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("independent Engine or Diagnostics APIs cannot enter", result.stdout + result.stderr)
                    self.assertFalse((self.root / output).exists())
                finally:
                    manifest.write_bytes(original)
                    header.unlink()

    def test_unsafe_or_unrelated_compatibility_bindings_are_rejected(self):
        original = (self.root / "sdk.toml").read_text().replace('project-root="source"', 'project-root="retired source"')
        for name, target, expected in (("vix::invented", "core", "qualified external name"),
                ("Provider:::Invalid", "core", "qualified external name"),
                ("Provider::Missing", "missing", "outside the selected SDK closure")):
            with self.subTest(name=name):
                candidate = self.root / "invalid.toml"
                candidate.write_text(original.replace('"Provider::Core"="core"', json.dumps(name) + '=' + json.dumps(target)))
                result = subprocess.run([str(TOOL), "--sdk-spec", str(candidate)], env=self.environment,
                                        text=True, capture_output=True, timeout=120)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(expected, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main(argv=[__file__, *remaining])
