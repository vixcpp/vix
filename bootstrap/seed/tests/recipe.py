"""Small GNU-compatible Engine recipe export/resolution/launcher integration."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from ToolchainFixture import compiler_path

if sys.version_info < (3, 11):
    raise SystemExit("Recipe tests require Python 3.11 or newer")
parser = argparse.ArgumentParser()
parser.add_argument("--seed", type=Path, required=True)
parser.add_argument("--launcher", type=Path, required=True)
parser.add_argument("--compiler", type=Path)
parser.add_argument("--c-compiler", type=Path)
parser.add_argument("--tool-root", type=Path, required=True)
options, remaining = parser.parse_known_args()
SEED, LAUNCHER = options.seed.absolute(), options.launcher.absolute()
options.compiler = compiler_path(options.compiler)
options.c_compiler = compiler_path(options.c_compiler, "CC",
    "clang" if "clang" in options.compiler.name else "gcc")
if not all(path.is_relative_to(options.tool_root.absolute())
           for path in (options.compiler, options.c_compiler)):
    # Preserve the former registration's explicit tool-root eligibility. This
    # is a concrete recipe fixture, not a universal toolchain qualification.
    print("SKIP: selected compilers are outside this recipe fixture's declared tool root")
    raise SystemExit(77)


class RecipeFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="vix recipe @ \u03a9 ")
        cls.root = Path(cls.temporary.name)
        cls.source = cls.root / "original sources"
        cls.source.mkdir()
        cls.home = cls.root / "isolated home"
        cls.home.mkdir()
        cls.environment = os.environ.copy()
        for key in ("VIX_ROOT", "VIX_HOME", "VIX_SDK_ROOT", "VIX_REGISTRY_TOKEN", "CXXFLAGS", "CFLAGS", "LDFLAGS"):
            cls.environment.pop(key, None)
        cls.environment.update(HOME=str(cls.home), USERPROFILE=str(cls.home),
                               XDG_CACHE_HOME=str(cls.home / "cache"), CXX=str(options.compiler), CC=str(options.c_compiler))
        if os.name != "nt":
            cls.environment["PATH"] = os.pathsep.join(dict.fromkeys((str(options.compiler.parent), "/usr/bin", "/bin")))
            if shutil.which("vix", path=cls.environment["PATH"]):
                raise AssertionError("recipe fixture PATH must not expose an installed Vix")
        (cls.source / "vix.toml").write_text('''format=2
[project]
name="recipe-integration"
c-standard="c17"
cxx-standard="c++20"
[[targets]]
name="core"
kind="static"
sources=["core.c"]
[[targets]]
name="app"
kind="executable"
sources=["main.cpp"]
uses={private=["core"]}
''', encoding="utf-8")
        (cls.source / "core.c").write_text('#include "value.h"\nint core(void){return VALUE;}\n', encoding="ascii")
        (cls.source / "value.h").write_text("#define VALUE 41\n", encoding="ascii")
        (cls.source / "main.cpp").write_text('extern "C" int core(void); int main(){return core();}\n', encoding="ascii")
        cls.recipe = cls.root / "portable.recipe"
        cls.export_arguments = [str(SEED), str(cls.source), "--target", "app", "--profile", "release", "-j", "1",
                                "--bootstrap-recipe", str(cls.recipe), "--bootstrap-root", "system=" + str(options.tool_root),
                                "--bootstrap-variant", "local-gnu-mixed-fixture"]
        built = subprocess.run(cls.export_arguments, env=cls.environment, capture_output=True, text=True, timeout=60)
        if built.returncode:
            raise AssertionError(built.stdout + built.stderr)
        cls.bytes = cls.recipe.read_bytes()
        if str(cls.source).encode() in cls.bytes or b"/usr/bin/" in cls.bytes:
            raise AssertionError("recipe retained producer source or tool paths")
        if (cls.source / ".vix").exists():
            raise AssertionError("cold recipe export contaminated its source directory")

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        self.operation = self.root / self.id().split(".")[-1]
        self.operation.mkdir()

    def resolve(self, source, recipe=None, success=True, binding=None):
        state = Path(tempfile.mkdtemp(prefix="resolved-", dir=self.operation))
        argv = [str(LAUNCHER), "resolve", str(recipe or self.recipe), str(source), str(state),
                "--root", "system=" + str(binding or options.tool_root)]
        ran = subprocess.run(argv, env=self.environment, capture_output=True, text=True, timeout=60)
        self.assertEqual(ran.returncode == 0, success, ran.stdout + ran.stderr)
        if not success:
            self.assertFalse(list(state.glob("*/bootstrap.plan")))
            self.assertFalse(list(state.glob("*/.bootstrap-complete")))
            return ran
        paths = [Path(line.removeprefix("Plan: ")) for line in ran.stdout.splitlines() if line.startswith("Plan: ")]
        self.assertEqual(len(paths), 1, ran.stdout)
        self.assertTrue(paths[0].is_file())
        self.assertFalse((paths[0].parent / ".bootstrap-complete").exists())
        return paths[0]

    def build(self, plan, source, expected=41, environment=None):
        environment = self.environment if environment is None else environment
        state = Path(tempfile.mkdtemp(prefix="built-", dir=self.operation))
        ran = subprocess.run([str(LAUNCHER), str(plan), str(source), str(state)], env=environment,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        artifacts = [Path(line.removeprefix("Artifact: ")) for line in ran.stdout.splitlines() if line.startswith("Artifact: ")]
        executable = next(path for path in artifacts if path.name in ("app", "app.exe"))
        self.assertEqual(subprocess.run([str(executable)], env=environment, timeout=10).returncode, expected)
        receipts = list(state.glob("*/.bootstrap-complete"))
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0].read_text().splitlines()[2], hashlib.sha256(plan.read_bytes()).hexdigest())
        self.assertFalse((source / ".vix").exists())
        return executable


class Recipe(RecipeFixture):
    def test_recipe_inspection_is_data_only(self):
        before = self.recipe.read_bytes()
        environment = dict(self.environment, PATH="", CC="/missing/compiler", CXX="/missing/compiler")
        for _ in range(2):
            result = subprocess.run([str(LAUNCHER), "inspect", str(self.recipe)], env=environment,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            value = json.loads(result.stdout)
            self.assertEqual(set(value), {"format", "declared_host", "variant", "manifest_format", "roots"})
            self.assertEqual(value["format"], 1)
            self.assertEqual(value["manifest_format"], 2)
            self.assertEqual(value["variant"], "local-gnu-mixed-fixture")
            self.assertEqual(value["roots"], ["system"])
            self.assertTrue(value["declared_host"])
            self.assertFalse(result.stderr)
        malformed = self.operation / "malformed.recipe"
        malformed.write_text("not a recipe")
        for arguments in (("inspect", str(malformed)), ("inspect", str(self.recipe), "extra")):
            result = subprocess.run([str(LAUNCHER), *arguments], env=environment,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertFalse(result.stdout)
            self.assertTrue(result.stderr)
        self.assertEqual(self.recipe.read_bytes(), before)
        self.assertFalse((self.source / ".vix").exists())

    def test_provisional_entrypoint_export(self):
        script = self.operation / "entrypoint ' @.sh"
        argv = [str(SEED), str(self.source), "--target", "app", "--profile", "release", "--jobs", "1",
                "--bootstrap-entrypoint", str(script), "--bootstrap-root", "system=" + str(options.tool_root),
                "--bootstrap-variant", "local-gnu-mixed-fixture"]
        exported = subprocess.run(argv, env=self.environment, capture_output=True, text=True, timeout=60)
        self.assertEqual(exported.returncode, 0, exported.stdout + exported.stderr)
        self.assertTrue(script.is_file())
        self.assertIn("Bootstrap entrypoint: ", exported.stdout)
        self.assertRegex(script.read_text(), r"recipe SHA-256 [0-9a-f]{64}\n")
        self.assertNotIn(str(self.source), script.read_text())
        state = self.operation / "initial state"
        state.mkdir()
        initial = subprocess.run(["/bin/sh", str(script), str(self.source), str(state), str(options.tool_root)],
                                 env=self.environment, capture_output=True, text=True, timeout=60)
        self.assertEqual(initial.returncode, 0, initial.stdout + initial.stderr)
        paths = [Path(line.removeprefix("Stage 0 executable: ")) for line in initial.stdout.splitlines()
                 if line.startswith("Stage 0 executable: ")]
        self.assertEqual(len(paths), 1, initial.stdout)
        self.assertEqual(subprocess.run([str(paths[0])], env=self.environment, timeout=10).returncode, 41)
        self.assertFalse(list(state.glob("*/.bootstrap-complete")))
        self.assertFalse((self.source / ".vix").exists())
        invalid = argv.copy()
        invalid[invalid.index("--bootstrap-entrypoint") + 1] = str(self.source / "generated.sh")
        rejected = subprocess.run(invalid, env=self.environment, capture_output=True, text=True, timeout=30)
        self.assertEqual(rejected.returncode, 1, rejected.stdout + rejected.stderr)
        self.assertIn("outside its source tree", rejected.stderr)
        self.assertFalse((self.source / "generated.sh").exists())

    def test_export_resolve_and_relocated_archive(self):
        archive = self.operation / "fixture.tar"
        with tarfile.open(archive, "w") as stream:
            stream.add(self.source, arcname="sources")
            stream.add(self.recipe, arcname="bootstrap/portable.recipe")
        extracted = self.operation / "extracted elsewhere"
        # This is our own finite fixture archive, not external acquisition.
        with tarfile.open(archive) as stream:
            members = stream.getmembers()
            self.assertEqual({member.name for member in members}, {
                "sources", "sources/vix.toml", "sources/core.c", "sources/value.h", "sources/main.cpp", "bootstrap/portable.recipe"})
            self.assertTrue(all(member.isfile() or member.isdir() for member in members))
            if hasattr(tarfile, "data_filter"):
                stream.extractall(extracted, filter="data")
            else:
                # Python 3.11 before the filter backport: exact fixture names
                # and regular/directory-only types were checked above.
                stream.extractall(extracted)
        source = extracted / "sources"
        original = self.source.with_name("temporarily unavailable original")
        self.source.rename(original)
        try:
            plan = self.resolve(source, extracted / "bootstrap/portable.recipe")
            self.build(plan, source)
        finally:
            original.rename(self.source)
        self.assertEqual(self.recipe.read_bytes(), self.bytes)

    def test_stale_recipe_and_recovery(self):
        source = self.operation / "sources"
        shutil.copytree(self.source, source)
        header = source / "value.h"
        stamp = header.stat()
        header.write_text("#define VALUE 42\n", encoding="ascii")
        os.utime(header, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.assertIn("input identity mismatch", self.resolve(source, success=False).stderr)
        header.write_text("#define VALUE 41\n", encoding="ascii")
        os.utime(header, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.build(self.resolve(source), source)

    def test_reference_source_changes_and_recipe_regeneration(self):
        source = self.operation / "working sources"
        shutil.copytree(self.source, source)
        outside = source / "outside.cpp"
        outside.write_text("int unrelated(){return 1;}\n", encoding="ascii")
        manifest = (source / "vix.toml").read_text()
        main = (source / "main.cpp").read_text()

        def export(name):
            recipe = self.operation / name
            argv = list(self.export_arguments)
            argv[1] = str(source)
            argv[argv.index("--bootstrap-recipe") + 1] = str(recipe)
            ran = subprocess.run(argv, env=self.environment, capture_output=True, text=True, timeout=60)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
            self.assertTrue(recipe.is_file())
            return recipe

        original = export("original.recipe")
        # Content outside the declared compilation closure is not silently read
        # or made an input just because it shares the project's directory.
        outside.write_text("int unrelated(){return 2;}\n", encoding="ascii")
        self.build(self.resolve(source, original), source)
        added = source / "added.cpp"
        added.write_text("int added(){return 1;}\n", encoding="ascii")
        (source / "main.cpp").write_text(
            'extern "C" int core(void); int added(); int main(){return core()+added();}\n', encoding="ascii")
        (source / "vix.toml").write_text(manifest.replace('sources=["main.cpp"]', 'sources=["main.cpp","added.cpp"]'), encoding="utf-8")
        self.assertRegex(self.resolve(source, original, success=False).stderr,
                         r"bootstrap (?:input identity mismatch|lookup namespace changed)")
        extended = export("added.recipe")
        self.build(self.resolve(source, extended), source, expected=42)
        added.unlink()
        (source / "main.cpp").write_text(main, encoding="ascii")
        (source / "vix.toml").write_text(manifest, encoding="utf-8")
        self.assertRegex(self.resolve(source, extended, success=False).stderr,
                         r"bootstrap (?:input identity mismatch|lookup namespace changed)")
        reduced = export("removed.recipe")
        self.build(self.resolve(source, reduced), source)
        self.assertFalse((source / ".vix").exists())
        self.assertEqual(self.recipe.read_bytes(), self.bytes)

    def test_reference_seed_rejects_future_manifest_format(self):
        source = self.operation / "future sources"
        shutil.copytree(self.source, source)
        manifest = source / "vix.toml"
        manifest.write_text(manifest.read_text().replace("format=2", "format=999"), encoding="utf-8")
        ran = subprocess.run([str(SEED), str(source), "--target", "app"], env=self.environment,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.returncode, 1, ran.stdout + ran.stderr)
        self.assertIn("unsupported format version", ran.stderr.lower())
        self.assertIn("field: format", ran.stderr)
        self.assertIn("vix.toml", ran.stderr)

    def test_invalid_recipe_and_root_rejected(self):
        invalid = self.operation / "invalid.recipe"
        invalid.write_bytes(self.bytes + b"trailing data")
        self.assertIn("trailing", self.resolve(self.source, invalid, success=False).stderr)
        self.assertIn("separate bounded", self.resolve(self.source, binding=self.source, success=False).stderr)

    def test_source_destination_rejected(self):
        destination = self.source / "forbidden.recipe"
        argv = list(self.export_arguments)
        argv[argv.index("--bootstrap-recipe") + 1] = str(destination)
        ran = subprocess.run(argv, env=self.environment, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertIn("outside its immutable source tree", ran.stderr)
        self.assertFalse(destination.exists())
        self.assertEqual(self.recipe.read_bytes(), self.bytes)


class ActualCompilerDependencies(RecipeFixture):
    def test_actual_compiler_dependencies_must_be_verified(self):
        source = self.operation / "sources"
        source.mkdir()
        (source / "vix.toml").write_text('''format=2
[project]
name="actual-dependency-evidence"
cxx-standard="c++20"
[[targets]]
name="app"
kind="executable"
sources=["main.cpp"]
''', encoding="utf-8")
        (source / "main.cpp").write_text('#include "value.h"\nint main(){return VALUE;}\n', encoding="ascii")
        (source / "value.h").write_text("#ifndef VALUE\n#define VALUE 41\n#endif\n", encoding="ascii")
        tools = self.operation / "compiler tools"
        tools.mkdir()
        header = tools / "compilation-only-header.h"
        header.write_text("#define VALUE 42\n", encoding="ascii")
        wrapper = tools / options.compiler.name
        compiler = shlex.quote(str(options.compiler))
        wrapper.write_text('''#!/bin/sh
compile=0
report=''
previous=''
for argument do
  if [ "$argument" = -c ]; then compile=1; fi
  if [ "$previous" = -MF ]; then report=$argument; fi
  previous=$argument
done
if [ "$compile" = 1 ] && [ -n "$report" ] && [ -f "${0%/*}/invalid-report" ]; then
  ''' + compiler + ''' "$@" || exit $?
  printf '%s\\n' 'unrelated.o: unrelated.cpp' > "$report"
  exit 0
fi
if [ "$compile" = 1 ] && [ -f "${0%/*}/enabled" ]; then
  exec ''' + compiler + ''' -include "${0%/*}/compilation-only-header.h" "$@"
fi
exec ''' + compiler + ''' "$@"
''', encoding="utf-8")
        wrapper.chmod(0o755)
        environment = dict(self.environment, CXX=str(wrapper))

        def export(name):
            recipe = self.operation / name
            argv = list(self.export_arguments)
            argv[1] = str(source)
            argv[argv.index("--bootstrap-recipe") + 1] = str(recipe)
            ran = subprocess.run(argv + ["--bootstrap-root", "wrapper=" + str(tools)], env=environment,
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
            return recipe

        def resolve(recipe):
            state = Path(tempfile.mkdtemp(prefix="wrapper-resolve-", dir=self.operation))
            ran = subprocess.run([str(LAUNCHER), "resolve", str(recipe), str(source), str(state),
                                  "--root", "system=" + str(options.tool_root), "--root", "wrapper=" + str(tools)],
                                 env=environment, capture_output=True, text=True, timeout=60)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
            return Path(next(line.removeprefix("Plan: ") for line in ran.stdout.splitlines() if line.startswith("Plan: ")))

        original = export("ordinary.recipe")
        valid = self.build(resolve(original), source, environment=environment)
        (tools / "enabled").write_text("enabled\n", encoding="ascii")
        plan = resolve(original)
        for value in (42, 43):
            stamp = header.stat()
            header.write_text(f"#define VALUE {value}\n", encoding="ascii")
            os.utime(header, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            state = Path(tempfile.mkdtemp(prefix="unverified-input-", dir=self.operation))
            rejected = subprocess.run([str(LAUNCHER), str(plan), str(source), str(state)], env=environment,
                                      capture_output=True, text=True, timeout=60)
            self.assertEqual(rejected.returncode, 1, rejected.stdout + rejected.stderr)
            self.assertIn("compiler dependency is not a verified input", rejected.stderr)
            self.assertNotIn("Artifact: ", rejected.stdout)
            self.assertFalse(list(state.glob("*/.bootstrap-complete")))
            self.assertEqual(subprocess.run([str(valid)], env=environment, timeout=10).returncode, 41)
        # Ordinary native planning sees the actual emitted report. Exporting a
        # new recipe admits that observed header, rather than banning wrappers
        # or accepting an untracked dependency to make the retry succeed.
        updated = export("actual-input.recipe")
        self.build(resolve(updated), source, expected=43, environment=environment)
        (tools / "invalid-report").write_text("enabled\n", encoding="ascii")
        malformed = resolve(updated)
        state = Path(tempfile.mkdtemp(prefix="invalid-report-", dir=self.operation))
        rejected = subprocess.run([str(LAUNCHER), str(malformed), str(source), str(state)], env=environment,
                                  capture_output=True, text=True, timeout=60)
        self.assertEqual(rejected.returncode, 1, rejected.stdout + rejected.stderr)
        self.assertIn("dependency report does not match its compilation", rejected.stderr)
        self.assertFalse(list(state.glob("*/.bootstrap-complete")))

if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *remaining])
