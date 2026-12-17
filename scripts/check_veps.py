#!/usr/bin/env python3
"""Validate the canonical VEP index, records and permanent identifiers."""
import argparse
import datetime
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATES = {"Draft", "Under Review", "Accepted", "Rejected", "Withdrawn", "Superseded"}
IMPLEMENTATION = {"Not started", "In progress", "Implemented", "Qualified", "Released"}
ID = re.compile(r"VEP-(\d{4})\Z")
DISCUSSION = re.compile(r"https://github\.com/vixcpp/vix/discussions/[1-9]\d*\Z")


def valid_date(value):
    try:
        return datetime.date.fromisoformat(value).isoformat() == value
    except (ValueError, TypeError):
        return False


def validate(data, root=ROOT, baseline=None):
    assert isinstance(data, dict) and set(data) == {"version", "next_id", "proposals"}
    assert data["version"] == 1 and isinstance(data["next_id"], int) and data["next_id"] >= 1
    assert isinstance(data["proposals"], list)
    seen = set()
    for item in data["proposals"]:
        assert isinstance(item, dict)
        assert set(item) == {"id", "title", "authors", "status", "created", "revised", "discussion", "decision", "implementation", "standard_revision", "release", "path", "superseded_by"}, item
        match = ID.fullmatch(item["id"])
        assert match and 0 < int(match[1]) < data["next_id"] and item["id"] not in seen
        seen.add(item["id"])
        assert item["path"] == f'veps/{item["id"]}.md'
        assert (root / item["path"]).is_file()
        body = (root / item["path"]).read_text()
        assert body.startswith(f'# {item["id"]}: {item["title"]}\n')
        fields = {
            "Authors": ", ".join(item["authors"]),
            "Status": item["status"],
            "Created": item["created"],
            "Last substantive revision": item["revised"],
            "Public discussion": item["discussion"],
            "Decision": item["decision"],
            "Implementation": item["implementation"],
            "Standard revision": item["standard_revision"],
            "Release applicability": item["release"],
        }
        for label, value in fields.items():
            assert f"- {label}: {value}\n" in body, f"{item['id']}: {label} differs from index"
        assert isinstance(item["title"], str) and item["title"].strip()
        assert isinstance(item["authors"], list) and item["authors"] and all(isinstance(x, str) and x.strip() for x in item["authors"])
        assert item["status"] in STATES and item["implementation"] in IMPLEMENTATION
        assert valid_date(item["created"]) and valid_date(item["revised"]) and item["revised"] >= item["created"]
        assert DISCUSSION.fullmatch(item["discussion"])
        assert isinstance(item["decision"], str) and item["decision"].strip()
        assert isinstance(item["standard_revision"], str) and item["standard_revision"].strip()
        assert isinstance(item["release"], str) and item["release"].strip()
        assert item["superseded_by"] is None or ID.fullmatch(item["superseded_by"])
        if item["status"] == "Superseded":
            assert item["superseded_by"] and item["superseded_by"] != item["id"]
            assert item["superseded_by"] in body
        else:
            assert item["superseded_by"] is None
        if item["status"] in {"Accepted", "Rejected", "Superseded"}:
            assert item["decision"] != "Pending"
        if item["implementation"] == "Released":
            assert item["status"] == "Accepted" and re.fullmatch(r"v\d+\.\d+\.\d+", item["release"])
    assert sorted(int(ID.fullmatch(x)[1]) for x in seen) == list(range(1, data["next_id"]))
    files = {p.name for p in (root / "veps").glob("VEP-*.md")}
    assert files == {f"{x}.md" for x in seen}, "unindexed or missing VEP file"
    if baseline:
        old = {x["id"]: x for x in baseline["proposals"]}
        now = {x["id"]: x for x in data["proposals"]}
        assert data["next_id"] >= baseline["next_id"]
        assert old.keys() <= now.keys(), "previously allocated VEP removed"
        for key, item in old.items():
            assert now[key]["path"] == item["path"] and now[key]["created"] == item["created"]
            allowed = {
                "Draft": {"Draft", "Under Review", "Withdrawn"},
                "Under Review": {"Under Review", "Draft", "Accepted", "Rejected", "Withdrawn"},
                "Accepted": {"Accepted", "Superseded"},
                "Rejected": {"Rejected"},
                "Withdrawn": {"Withdrawn"},
                "Superseded": {"Superseded"},
            }
            assert now[key]["status"] in allowed[item["status"]], f"invalid VEP transition: {key}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline-ref")
    args = parser.parse_args()
    data = json.loads((ROOT / "veps/index.json").read_text())
    baseline = json.loads(subprocess.check_output(["git", "show", f"{args.baseline_ref}:veps/index.json"], cwd=ROOT)) if args.baseline_ref else None
    validate(data, baseline=baseline)
    print(f'Verified {len(data["proposals"])} indexed VEPs; next identifier VEP-{data["next_id"]:04d}')
