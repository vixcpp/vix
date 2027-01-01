#!/usr/bin/env python3
"""Bind an exact module revision into a disposable CI integration checkout.

The resulting local Git commit supplies the normal pinned-source reader with
one coherent identity. Nothing is pushed, no branch is created, and no build
graph or module dependency list is reimplemented here.
"""

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys


def git(directory: Path, *arguments: str) -> str:
    return subprocess.check_output(["git", "-C", str(directory), *arguments],
                                   text=True, encoding="utf-8").strip()


def integrate(root: Path, member: str, repository: str, revision: str) -> str:
    root = root.resolve(strict=True)
    # This is intentionally unavailable as a maintainer working-tree updater.
    if os.environ.get("GITHUB_ACTIONS") != "true" or root != Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True):
        raise ValueError("module integration requires a disposable GitHub Actions checkout")
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", member) or repository != "vixcpp/" + member:
        raise ValueError("module repository identity differs from its explicit member")
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("module integration requires an exact source revision")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("module integration checkout must be clean")
    relative = "modules/" + member
    entry = git(root, "ls-files", "--stage", "--", relative).split()
    if len(entry) != 4 or entry[0] != "160000" or entry[3] != relative:
        raise ValueError("module integration requires an existing root gitlink")
    module = root / relative
    if module.is_symlink() or not module.resolve(strict=True).is_relative_to(root):
        raise ValueError("module integration locator escapes its checkout")
    remote = git(module, "remote", "get-url", "origin").removesuffix(".git")
    if remote not in ("https://github.com/" + repository, "git@github.com:" + repository):
        raise ValueError("module remote differs from the triggering repository")
    subprocess.run(["git", "-C", str(module), "fetch", "--no-tags", "origin", revision], check=True)
    if git(module, "rev-parse", revision + "^{commit}") != revision:
        raise ValueError("module revision did not resolve to the requested commit")
    subprocess.run(["git", "-C", str(module), "checkout", "--detach", revision], check=True)
    subprocess.run(["git", "-C", str(module), "submodule", "update", "--init", "--recursive"], check=True)
    if entry[1] != revision:
        subprocess.run(["git", "-C", str(root), "-c", "user.name=Vix qualification",
                        "-c", "user.email=qualification@vixcpp.com", "commit", "--only", "-m",
                        "Qualify exact " + member + " revision " + revision, "--", relative], check=True)
    if git(root, "ls-tree", "HEAD", "--", relative).split()[2] != revision:
        raise ValueError("integration gitlink does not identify the requested module")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("module integration did not produce a clean source snapshot")
    return git(root, "rev-parse", "HEAD")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--member", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--revision", required=True)
    options = parser.parse_args()
    value = integrate(options.root, options.member, options.repository, options.revision)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        stream.write("revision=" + value + "\n")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("native module integration: " + str(error), file=sys.stderr)
        raise SystemExit(1)
