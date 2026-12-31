"""Small real bootstrap graphs and bounded plan/launcher admission checks."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

parser = argparse.ArgumentParser()
parser.add_argument("--seed", type=Path, required=True)
parser.add_argument("--launcher", type=Path, required=True)
parser.add_argument("--compiler", type=Path, required=True)
options, remaining = parser.parse_known_args()
SEED = options.seed.resolve(strict=True)
LAUNCHER = options.launcher.resolve(strict=True)
COMPILER = options.compiler.absolute()
if not COMPILER.is_file():
    raise SystemExit("selected compiler does not exist")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unpack(data):
    """Test-only wire inspection; no manifest knowledge or execution."""
    position = len(b"VIX-BOOTSTRAP-PLAN\n")

    def number():
        nonlocal position
        end = data.index(b"\n", position)
        result = int(data[position:end])
        position = end + 1
        return result

    def text():
        nonlocal position
        size = number()
        result = data[position:position + size].decode("utf-8")
        position += size + 1
        return result

    def strings():
        return [text() for _ in range(number())]

    plan = dict(format=number(), host=text(), configuration=text())
    plan["inputs"] = [(text(), text()) for _ in range(number())]
    plan["directories"] = [(text(), text()) for _ in range(number())]
    plan["environment"] = [(text(), text()) for _ in range(number())]
    if plan["format"] >= 2:
        plan["lookup_access"] = text()
        plan["lookup_directories"] = [(text(), text()) for _ in range(number())]
    plan["steps"] = []
    for _ in range(number()):
        step = dict(id=text(), arguments=strings(), directory=text(), outputs=strings(), dependencies=strings())
        step["environment"] = [(text(), text()) for _ in range(number())]
        step["inherit"] = number()
        step["msvc"] = number()
        step["machine"] = number()
        step["archive"] = number()
        step["linked"] = number()
        step["shared"] = number()
        if plan["format"] >= 3:
            step["compile_evidence"] = dict(format=number(), source=text(), report=text()) if number() else None
        plan["steps"].append(step)
    plan["artifacts"] = strings()
    if position != len(data):
        raise ValueError("unexpected trailing data in test plan")
    return plan


def pack(plan):
    chunks = [b"VIX-BOOTSTRAP-PLAN\n"]

    def number(value):
        chunks.append(f"{value}\n".encode("ascii"))

    def text(value):
        value = value.encode("utf-8")
        number(len(value))
        chunks.extend((value, b"\n"))

    def strings(values):
        number(len(values))
        for value in values:
            text(value)

    number(plan["format"])
    text(plan["host"])
    text(plan["configuration"])
    for key in ("inputs", "directories", "environment"):
        number(len(plan[key]))
        for path, hash_value in plan[key]:
            text(path)
            text(hash_value)
    if plan["format"] >= 2:
        text(plan["lookup_access"])
        number(len(plan["lookup_directories"]))
        for path, hash_value in plan["lookup_directories"]:
            text(path)
            text(hash_value)
    number(len(plan["steps"]))
    for step in plan["steps"]:
        text(step["id"])
        strings(step["arguments"])
        text(step["directory"])
        strings(step["outputs"])
        strings(step["dependencies"])
        number(len(step["environment"]))
        for name, value in step["environment"]:
            text(name)
            text(value)
        number(step["inherit"])
        number(step["msvc"])
        for key in ("machine", "archive", "linked", "shared"):
            number(step[key])
        if plan["format"] >= 3:
            evidence = step.get("compile_evidence")
            number(int(evidence is not None))
            if evidence:
                number(evidence["format"])
                text(evidence["source"])
                text(evidence["report"])
    strings(plan["artifacts"])
    return b"".join(chunks)


class Bootstrap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="vix-bootstrap @ \u03a9 ")
        cls.root = Path(cls.temporary.name)
        cls.source = cls.root / "original source"
        cls.source.mkdir()
        (cls.source / "vix.toml").write_text('''format=2
[project]
name="bootstrap-fixture"
[[targets]]
name="core"
kind="static"
sources=["core.cpp"]
includes={private=["include"]}
[[targets]]
name="app"
kind="executable"
sources=["main.cpp"]
uses={private=["core"]}
''', encoding="utf-8")
        manifest = cls.source / "vix.toml"
        root_macro = 'LITERAL_ROOT="' + str(cls.source) + '"'
        manifest.write_text(manifest.read_text(encoding="utf-8").replace('sources=["core.cpp"]',
            'sources=["core.cpp"]\ndefinitions={private=[' + json.dumps(root_macro) + ']}'), encoding="utf-8")
        (cls.source / "include").mkdir()
        (cls.source / "include/nested").mkdir()
        (cls.source / "include/value.hpp").write_text("inline constexpr int value=41;\n", encoding="ascii")
        (cls.source / "core.cpp").write_text('#include "nested/../value.hpp"\n#include <string>\nint core(){std::string text=LITERAL_ROOT;return text==' +
            json.dumps(str(cls.source), ensure_ascii=False) + '?value:0;}\n', encoding="utf-8")
        (cls.source / "main.cpp").write_text("int core(); int main(){return core();}\n", encoding="ascii")
        cls.environment = os.environ.copy()
        for name in ("VIX_ROOT", "VIX_HOME", "VIX_SDK_ROOT", "VIX_REGISTRY_TOKEN", "CXXFLAGS", "CFLAGS", "LDFLAGS"):
            cls.environment.pop(name, None)
        cls.environment["CXX"] = str(COMPILER)
        if os.name != "nt":
            cls.environment["PATH"] = os.pathsep.join(dict.fromkeys((str(COMPILER.parent), "/usr/bin", "/bin")))
            if shutil.which("vix", path=cls.environment["PATH"]):
                raise AssertionError("bootstrap test must not expose a Vix CLI")
        cls.plan = cls.root / "bootstrap.plan"
        built = subprocess.run([str(SEED), str(cls.source), "-j", "1", "--bootstrap-plan", str(cls.plan)],
                               env=cls.environment, capture_output=True, text=True, timeout=60)
        if built.returncode:
            raise AssertionError(built.stdout + built.stderr)
        cls.original = cls.plan.read_bytes()
        cls.model = unpack(cls.original)
        if pack(cls.model) != cls.original:
            raise AssertionError("test wire inspection did not preserve exported plan bytes")
        if (cls.source / ".vix").exists():
            raise AssertionError("plan export contaminated the immutable source root")

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        self.state = self.root / self.id().split(".")[-1]

    def launch(self, plan=None, source=None, success=True):
        result = subprocess.run([str(LAUNCHER), str(plan or self.plan), str(source or self.source), str(self.state)],
                                env=self.environment, capture_output=True, text=True, timeout=40)
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def altered(self, name, change):
        model = unpack(self.original)
        change(model)
        plan = self.root / name
        plan.write_bytes(pack(model))
        return plan

    def no_receipt(self):
        self.assertEqual(list(self.state.glob("*/.bootstrap-complete")), [])

    def test_real_graph_and_relocation(self):
        relocated = self.root / "relocated source \u00e9"
        shutil.copytree(self.source, relocated)
        result = self.launch(source=relocated)
        artifacts = [Path(line.removeprefix("Artifact: ")) for line in result.stdout.splitlines() if line.startswith("Artifact: ")]
        executable = next(path for path in artifacts if path.name in ("app", "app.exe"))
        self.assertEqual(subprocess.run([str(executable)], timeout=10).returncode, 41)
        self.assertEqual(len(list(self.state.glob("*/.bootstrap-complete"))), 1)
        self.assertEqual(pack(self.model), self.original)
        self.assertFalse((relocated / ".vix").exists())

    @unittest.skipIf(os.name == "nt", "Directory symlinks require runner privileges; real Windows admission is deferred")
    def test_aliased_source_root_and_relocation(self):
        alias = self.root / "original source-alias"
        alias.symlink_to(self.source, target_is_directory=True)
        plan = self.root / "aliased-root.plan"
        exported = subprocess.run([str(SEED), str(alias), "-j", "1", "--bootstrap-plan", str(plan)],
                                  env=self.environment, capture_output=True, text=True, timeout=40)
        self.assertEqual(exported.returncode, 0, exported.stdout + exported.stderr)
        relocated = self.root / "aliased source relocated"
        shutil.copytree(self.source, relocated)
        result = self.launch(plan=plan, source=relocated)
        executable = next(Path(line.removeprefix("Artifact: ")) for line in result.stdout.splitlines()
                          if line.startswith("Artifact: ") and Path(line.removeprefix("Artifact: ")).name in ("app", "app.exe"))
        self.assertEqual(subprocess.run([str(executable)], timeout=10).returncode, 41)
        (relocated / "include/new.hpp").write_text("// namespace mutation\n", encoding="ascii")
        self.assertIn("namespace changed", self.launch(plan=plan, source=relocated, success=False).stderr)
        self.assertEqual(len(list(self.state.glob("*/.bootstrap-complete"))), 1)

    def test_source_mutation_rejected(self):
        source = self.root / "mutated source"
        shutil.copytree(self.source, source)
        header = source / "include/value.hpp"
        old = header.stat()
        header.write_text("inline constexpr int value=42;\n", encoding="ascii")
        os.utime(header, ns=(old.st_atime_ns, old.st_mtime_ns))
        self.assertIn("input identity mismatch", self.launch(source=source, success=False).stderr)
        self.no_receipt()

    @unittest.skipIf(os.name == "nt", "Executable script relay fixture; real Windows execution is deferred to phase 12")
    def test_source_restored_during_compilation_has_no_receipt(self):
        header = self.source / "include/value.hpp"
        wrapper = self.root / "A-B-A compiler relay"
        wrapper.write_text(
            f"#!{sys.executable}\n"
            "import os, subprocess, sys\n"
            "from pathlib import Path\n"
            f"header = Path({str(header)!r})\n"
            "metadata = header.stat()\n"
            "original = header.read_bytes()\n"
            "assert b'value=41' in original\n"
            "header.write_bytes(original.replace(b'value=41', b'value=42'))\n"
            "try:\n"
            f"    status = subprocess.run([{str(COMPILER)!r}, *sys.argv[1:]]).returncode\n"
            "finally:\n"
            "    header.write_bytes(original)\n"
            "    os.utime(header, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))\n"
            "sys.exit(status)\n", encoding="utf-8")
        wrapper.chmod(0o700)
        model = unpack(self.original)
        locator = str(wrapper).replace("@", "@@")
        model["inputs"].append((locator, digest(wrapper)))
        selected = [step for step in model["steps"] if "-c" in step["arguments"] and
                    any(argument.endswith("/core.cpp") for argument in step["arguments"])]
        self.assertEqual(len(selected), 1, "the fixture must intercept the actual core compilation")
        real_driver = selected[0]["arguments"][0]
        selected[0]["arguments"][0] = locator
        plan = self.root / "source-transition.plan"
        plan.write_bytes(pack(model))
        result = subprocess.run([str(LAUNCHER), str(plan), str(self.source), str(self.state)],
                                env=self.environment, capture_output=True, text=True, timeout=40)
        self.assertEqual(header.read_bytes(), b"inline constexpr int value=41;\n")
        if result.returncode == 0:
            executable = next(Path(line.removeprefix("Artifact: ")) for line in result.stdout.splitlines()
                              if line.startswith("Artifact: ") and Path(line.removeprefix("Artifact: ")).name == "app")
            self.assertEqual(subprocess.run([str(executable)], timeout=10).returncode, 42,
                             "the reference failure must expose the mismatching compiled source state")
            self.fail("bootstrap certified an A-B-A source transition: source is 41 but the executable returns 42")
        self.assertIn("input observation changed", result.stderr)
        self.no_receipt()
        selected[0]["arguments"][0] = real_driver
        plan.write_bytes(pack(model))
        recovered = self.launch(plan=plan)
        executable = next(Path(line.removeprefix("Artifact: ")) for line in recovered.stdout.splitlines()
                          if line.startswith("Artifact: ") and Path(line.removeprefix("Artifact: ")).name == "app")
        self.assertEqual(subprocess.run([str(executable)], timeout=10).returncode, 41)
        self.assertEqual(len(list(self.state.glob("*/.bootstrap-complete"))), 1,
                         "only the new correctly compiled operation may publish completion")

    def test_source_parent_escape_rejected(self):
        outside = self.root / "outside.h"
        outside.write_text("// outside the prepared source root\n", encoding="ascii")
        plan = self.altered("source-parent-escape.plan", lambda model: model["inputs"].append(
            ("@source@/include/../../outside.h", digest(outside))))
        self.assertIn("source input escapes", self.launch(plan=plan, success=False).stderr)
        self.no_receipt()

    def test_namespace_mutation_rejected(self):
        source = self.root / "namespace source"
        shutil.copytree(self.source, source)
        (source / "include/unexpected.hpp").write_text("// added\n", encoding="ascii")
        self.assertIn("namespace changed", self.launch(source=source, success=False).stderr)
        self.no_receipt()

    def test_missing_output_and_retry(self):
        plan = self.altered("missing-output.plan", lambda model: model["steps"][0]["outputs"].append("never-produced"))
        self.assertIn("complete declared outputs", self.launch(plan=plan, success=False).stderr)
        self.no_receipt()
        self.launch()
        self.assertEqual(len(list(self.state.glob("*/.bootstrap-complete"))), 1)

    def test_failed_tool_has_no_receipt(self):
        plan = self.altered("failing-tool.plan", lambda model: model["steps"][0]["arguments"].append("--vix-intentionally-invalid-tool-option"))
        self.assertIn("step failed", self.launch(plan=plan, success=False).stderr)
        self.no_receipt()

    def test_empty_machine_output_has_no_receipt(self):
        helper = self.root / "empty-output.py"
        helper.write_text('import pathlib, sys\npathlib.Path(sys.argv[1]).write_bytes(b"")\n', encoding="ascii")
        model = unpack(self.original)
        python = str(Path(sys.executable).resolve())
        model["inputs"].extend(((python.replace("@", "@@"), digest(Path(python))), (str(helper).replace("@", "@@"), digest(helper))))
        model["steps"] = [dict(id="empty-machine", arguments=[python.replace("@", "@@"), str(helper).replace("@", "@@"), "@build@/fake.exe"],
                              directory="@source@", outputs=["fake.exe"], dependencies=[], environment=[], inherit=1, msvc=0,
                              machine=1, archive=0, linked=1, shared=0)]
        model["artifacts"] = ["fake.exe"]
        plan = self.root / "empty-machine.plan"
        plan.write_bytes(pack(model))
        self.assertIn("machine output is incompatible", self.launch(plan=plan, success=False).stderr)
        self.no_receipt()

    def test_admission(self):
        cases = (
            ("unknown-format", lambda model: model.update(format=999), "format"),
            ("wrong-host", lambda model: model.update(host="unavailable-host"), "host"),
            ("escaping-output", lambda model: model["steps"][0]["outputs"].append("../escape"), "escape"),
            ("duplicate-output", lambda model: model["steps"][0]["outputs"].append(model["steps"][0]["outputs"][0]), "collide"),
            ("nested-output", lambda model: model["steps"][0]["outputs"].append(model["steps"][0]["outputs"][0] + "/child"), "collide"),
            ("reserved-output", lambda model: model["steps"][0]["outputs"].append("NUL.txt"), "escape"),
            ("trailing-dot-output", lambda model: model["steps"][0]["outputs"].append("ambiguous."), "escape"),
            ("unknown-tool", lambda model: model["steps"][0]["arguments"].__setitem__(0, "/unverified/tool"), "verified input"),
            ("unordered-dependency", lambda model: model["steps"][0]["dependencies"].append(model["steps"][-1]["id"]), "dependency order"),
            ("argument-control", lambda model: model["steps"][0]["arguments"].append("bad\nargument"), "controls"),
        )
        for name, change, expected in cases:
            with self.subTest(name=name):
                self.assertIn(expected, self.launch(plan=self.altered(name + ".plan", change), success=False).stderr)
                self.no_receipt()

    def test_aggregate_field_limit(self):
        import copy
        model = unpack(self.original)
        step = model["steps"][0]
        model["steps"] = []
        for index in range(70):
            item = copy.deepcopy(step)
            item.update(id=f"bounded-{index}", arguments=[step["arguments"][0], *([""] * 3999)],
                        outputs=[f"output-{index}"], dependencies=[], compile_evidence=None,
                        machine=1, archive=0, linked=1, shared=0)
            model["steps"].append(item)
        model["artifacts"] = ["output-69"]
        plan = self.root / "field-limit.plan"
        plan.write_bytes(pack(model))
        self.assertIn("field limit", self.launch(plan=plan, success=False).stderr)
        self.no_receipt()

        for name, content in (("truncated", self.original[:-4]), ("trailing", self.original + b"extra"),
                              ("oversized", self.original + b"x" * (16 * 1024 * 1024))):
            with self.subTest(name=name):
                plan = self.root / (name + ".plan")
                plan.write_bytes(content)
                self.launch(plan=plan, success=False)
                self.no_receipt()

    def test_actual_compilation_evidence_admission(self):
        self.assertEqual(self.model["format"], 3)
        missing = self.altered("missing-evidence.plan", lambda model: model["steps"][0].update(compile_evidence=None))
        self.assertIn("explicit dependency report", self.launch(plan=missing, success=False).stderr)
        self.no_receipt()
        for field, value in (("source", "@source@/unverified.cpp"), ("report", "unlisted.d")):
            plan = self.altered("invalid-" + field + ".plan", lambda model: model["steps"][0]["compile_evidence"].update({field: value}))
            self.assertIn("compilation evidence", self.launch(plan=plan, success=False).stderr)
            self.no_receipt()
        model = unpack(self.original)
        model["format"] = 2
        for step in model["steps"]:
            step["compile_evidence"] = None
        plan = self.root / "legacy-compilation.plan"
        plan.write_bytes(pack(model))
        self.assertIn("regenerate", self.launch(plan=plan, success=False).stderr)
        self.assertFalse(self.state.exists(), "legacy plan created build state before admission")

    def test_changed_inherited_tool_environment(self):
        environment = self.environment.copy()
        environment["CPATH"] = str(self.root / "foreign includes")
        result = subprocess.run([str(LAUNCHER), str(self.plan), str(self.source), str(self.state)],
                                env=environment, capture_output=True, text=True, timeout=20)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("inherited tool environment changed: CPATH", result.stderr)
        self.no_receipt()

    def test_source_local_inherited_search_rejected_at_export(self):
        environment = self.environment.copy()
        environment["CPATH"] = str(self.source / "include")
        plan = self.root / "unrepresentable-environment.plan"
        result = subprocess.run([str(SEED), str(self.source), "-j", "1", "--bootstrap-plan", str(plan)],
                                env=environment, capture_output=True, text=True, timeout=40)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("not inherited tool environment: CPATH", result.stderr)
        self.assertFalse(plan.exists())

    def test_independent_concurrent_operations(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.launch) for _ in range(2)]
            results = [future.result() for future in futures]
        self.assertEqual(len(list(self.state.glob("*/.bootstrap-complete"))), 2)
        self.assertNotEqual(results[0].stdout, results[1].stdout)

    @unittest.skipIf(os.name == "nt", "POSIX signal delivery; Windows console delivery requires a Windows runner")
    def test_interrupted_tool_has_no_receipt(self):
        helper = self.root / "sleeping.py"
        marker = self.root / "bootstrap-started"
        helper.write_text('import pathlib, sys, time\npathlib.Path(sys.argv[1]).write_text("started")\ntime.sleep(30)\n', encoding="ascii")
        model = unpack(self.original)
        python = str(Path(sys.executable).resolve())
        model["inputs"].extend(((python.replace("@", "@@"), digest(Path(python))), (str(helper).replace("@", "@@"), digest(helper))))
        model["steps"] = [dict(id="controlled-interruption", arguments=[value.replace("@", "@@") for value in (python, str(helper), str(marker))],
                              directory="@source@", outputs=["not-produced"], dependencies=[], environment=[], inherit=1, msvc=0,
                              machine=1, archive=0, linked=1, shared=0)]
        model["artifacts"] = ["not-produced"]
        plan = self.root / "interrupt.plan"
        plan.write_bytes(pack(model))
        process = subprocess.Popen([str(LAUNCHER), str(plan), str(self.source), str(self.state)],
                                   env=self.environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 15
            while not marker.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(marker.exists(), "controlled process did not start")
            process.send_signal(signal.SIGINT)
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 130, stdout + stderr)
            self.no_receipt()
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                process.communicate(timeout=10)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *remaining], verbosity=2)
