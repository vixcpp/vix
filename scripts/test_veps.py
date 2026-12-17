#!/usr/bin/env python3
"""Exercise VEP identity, state and baseline rejection with disposable records."""
import copy
import tempfile
import unittest
from pathlib import Path
from check_veps import validate


def sample():
    return {
        "version": 1, "next_id": 2, "proposals": [{
            "id": "VEP-0001", "title": "Example ownership rule", "authors": ["example"],
            "status": "Draft", "created": "2026-12-17", "revised": "2026-12-17",
            "discussion": "https://github.com/vixcpp/vix/discussions/1",
            "decision": "Pending", "implementation": "Not started",
            "standard_revision": "Pending", "release": "Not released",
            "path": "veps/VEP-0001.md", "superseded_by": None,
        }],
    }


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "veps").mkdir()
        item = sample()["proposals"][0]
        (self.root / "veps/VEP-0001.md").write_text(
            "# VEP-0001: Example ownership rule\n\n" +
            "\n".join(f"- {label}: {value}" for label, value in [
                ("Authors", "example"), ("Status", item["status"]), ("Created", item["created"]),
                ("Last substantive revision", item["revised"]), ("Public discussion", item["discussion"]),
                ("Decision", item["decision"]), ("Implementation", item["implementation"]),
                ("Standard revision", item["standard_revision"]), ("Release applicability", item["release"]),
            ]) + "\n")

    def test_valid_draft_and_unchanged_baseline(self):
        data = sample()
        validate(data, root=self.root, baseline=copy.deepcopy(data))

    def test_identifier_cannot_be_reused_or_removed(self):
        data = sample()
        data["proposals"].append(copy.deepcopy(data["proposals"][0]))
        with self.assertRaises(AssertionError): validate(data, root=self.root)
        new = {"version": 1, "next_id": 1, "proposals": []}
        with self.assertRaises(AssertionError): validate(new, root=self.root, baseline=sample())

    def test_unindexed_file_and_invalid_state_fail(self):
        data = sample()
        data["proposals"][0]["status"] = "Released"
        with self.assertRaises(AssertionError): validate(data, root=self.root)
        data["proposals"][0]["status"] = "Draft"
        (self.root / "veps/VEP-0002.md").write_text("# VEP-0002: Other\n")
        with self.assertRaises(AssertionError): validate(data, root=self.root)

    def test_released_requires_accepted_decision_and_release(self):
        data = sample()
        data["proposals"][0]["implementation"] = "Released"
        with self.assertRaises(AssertionError): validate(data, root=self.root)
        item = data["proposals"][0]
        item["status"] = "Accepted"
        item["decision"] = "Accepted after review on 2026-12-17"
        item["release"] = "v3.1.0"
        path = self.root / "veps/VEP-0001.md"
        path.write_text(path.read_text().replace("- Status: Draft", "- Status: Accepted")
                        .replace("- Decision: Pending", "- Decision: Accepted after review on 2026-12-17")
                        .replace("- Release applicability: Not released", "- Release applicability: v3.1.0")
                        .replace("- Implementation: Not started", "- Implementation: Released"))
        validate(data, root=self.root)


if __name__ == "__main__":
    unittest.main()
