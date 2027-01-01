"""Preserve frozen migration scenarios independently of retired CMake files.

The fixture is a regression expectation, not an input to any native build.
Actual compilation/execution remains registered in vix.toml and phase 12.
"""

import json
from pathlib import Path
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HistoricalDeclarations(unittest.TestCase):
    def test_core_scenarios_preserve_native_registration_and_execution_policy(self):
        fixture = json.loads((ROOT / "tests/fixtures/native-migration/historical-declarations.json").read_text())
        self.assertEqual(fixture["format"], 1)
        source = ROOT / "modules/core"
        model = tomllib.loads((source / "vix.toml").read_text())
        targets = {path: target for target in model["targets"] for path in target.get("sources", [])}
        tests = {test.get("target"): test for test in model["tests"]}
        for _, relative in fixture["core_regular"]:
            with self.subTest(source=relative):
                target = targets["tests/" + relative]
                self.assertIn(target["name"], tests)
                self.assertTrue(target["compile"]["private"]["assertions"])
                self.assertFalse(target["default-build"])
                self.assertTrue((source / "tests" / relative).is_file())
        for _, port, relative in fixture["core_network"]:
            with self.subTest(network=relative):
                target = targets["tests/" + relative]
                self.assertTrue(target["compile"]["private"]["assertions"])
                self.assertFalse(target["default-build"])
                test = tests[target["name"]]
                self.assertEqual(test["timeout-ms"], 20000)
                self.assertEqual(test["skip-exit-code"], 77)
                self.assertTrue(test["run-serial"])
                self.assertEqual(test["environment"], {"SERVER_PORT": port})
        for name, relative in fixture["core_benchmarks"]:
            with self.subTest(benchmark=relative):
                target = targets["benchmarks/" + relative]
                self.assertEqual(target["output-name"], name)
                self.assertEqual(target["includes"]["private"], ["benchmarks"])
                self.assertFalse(target["default-build"])
                self.assertNotIn(target["name"], tests)
                self.assertTrue((source / "benchmarks" / relative).is_file())

    def test_crypto_examples_preserve_historical_sources(self):
        fixture = json.loads((ROOT / "tests/fixtures/native-migration/historical-declarations.json").read_text())
        source = ROOT / "modules/crypto"
        model = tomllib.loads((source / "vix.toml").read_text())
        actual = {Path(path).stem for target in model["targets"] for path in target.get("sources", []) if path.startswith("examples/")}
        self.assertEqual(actual, set(fixture["crypto_examples"]))
        self.assertTrue(all((source / "examples" / (name + ".cpp")).is_file() for name in actual))


if __name__ == "__main__":
    unittest.main()
