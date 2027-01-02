#!/usr/bin/env python3
"""Prepare committed sources and Engine-generated bootstrap inputs offline.

This is a maintainer preparation tool, not part of the prepared bootstrap
execution path. Git, Python 3.11+ and an explicitly supplied Seed are required
here. The extracted bundle uses the generated entrypoint, Launcher and Seed;
it does not execute this script. No source or toolchain is downloaded.
"""

from __future__ import annotations

import argparse
from collections import deque
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile

if sys.version_info < (3, 11):
    raise SystemExit("Python 3.11 or newer is required for source preparation")

import tomllib

MAX_FILE_BYTES = 256 * 1024 * 1024
MAX_SOURCE_BYTES = 2 * 1024 * 1024 * 1024
MAX_FILES = 100_000


def source_git_environment() -> dict[str, str]:
    # A partial clone must fail on unavailable objects, never acquire sources
    # implicitly. The protocol allowlist also covers Git versions predating
    # GIT_NO_LAZY_FETCH. Do not alter the maintainer's process environment.
    return dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="",
                GIT_TERMINAL_PROMPT="0")


def git(repository: Path, *arguments: str) -> bytes:
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(repository), *arguments],
                                   env=source_git_environment())


def source_path(name: str) -> PurePosixPath:
    if not isinstance(name, str):
        raise ValueError("committed source path must be a string")
    path = PurePosixPath(name)
    if (not name or not path.parts or path.is_absolute() or path.as_posix() != name or
            any(part in (".", "..") or part.casefold() in (".git", "notes")
                for part in path.parts) or "\\" in name or ":" in name or
            any(ord(character) < 32 or ord(character) == 127 for character in name)):
        raise ValueError(f"unsafe committed source path: {name!r}")
    for part in path.parts:
        if (part.endswith((".", " ")) or any(character in '<>"|?*' for character in part) or
                re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", part)):
            raise ValueError(f"source path is incompatible with Windows: {name!r}")
    return path


def digest(path: Path, expected_bytes: int | None = None) -> str:
    if expected_bytes is not None:
        observed = path.lstat()
        if (type(expected_bytes) is not int or not 0 <= expected_bytes <= MAX_FILE_BYTES or
                not stat.S_ISREG(observed.st_mode) or observed.st_size != expected_bytes or
                getattr(observed, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
            raise ValueError("source input is nonregular or differs from its bounded size")
    with path.open("rb") as stream:
        if expected_bytes is None:
            return hashlib.file_digest(stream, "sha256").hexdigest()
        identity, total = hashlib.sha256(), 0
        while chunk := stream.read(min(65536, expected_bytes - total + 1)):
            total += len(chunk)
            if total > expected_bytes:
                raise ValueError("source input grew during bounded verification")
            identity.update(chunk)
        if total != expected_bytes:
            raise ValueError("source input was truncated during bounded verification")
        return identity.hexdigest()


def source_link_directories(links: dict[str, str], files: set[str]) -> dict[str, bool]:
    """Resolve link types from the complete pinned namespace, not host paths.

    Windows requires the directory flag even for a not-yet-created target.
    Bound expansion and reject missing, escaping or cyclic targets before any
    link is published. Git's original relative link bytes remain unchanged.
    """
    directories = {""}
    for name in files:
        directories.update(parent.as_posix() for parent in PurePosixPath(name).parents
                           if parent.as_posix() != ".")
    if links.keys() & directories:
        raise ValueError("source symlink collides with a declared directory")
    result = {}
    for name, target in links.items():
        pending = deque((*PurePosixPath(name).parent.parts, *PurePosixPath(target).parts))
        resolved: list[str] = []
        expansions = 0
        while pending:
            part = pending.popleft()
            if part == ".":
                continue
            if part == "..":
                if not resolved:
                    raise ValueError("committed source symlink escapes its source closure")
                resolved.pop()
                continue
            resolved.append(part)
            current = "/".join(resolved)
            if current in links:
                expansions += 1
                if expansions > 128:
                    raise ValueError("committed source symlink is cyclic or exceeds its expansion limit")
                resolved.pop()
                pending.extendleft(reversed(PurePosixPath(links[current]).parts))
            elif pending and current not in directories:
                raise ValueError("committed source symlink traverses a missing or non-directory input")
        final = "/".join(resolved)
        if final not in directories and final not in files:
            raise ValueError("committed source symlink target is missing")
        result[name] = final in directories
    return result


def native_source_link_target(value: str, *, windows: bool | None = None) -> str:
    """Use native separators for Windows relative reparse targets.

    Git source link blobs retain portable forward slashes. Passing those slashes
    directly to CreateSymbolicLinkW can create a link that cannot be resolved.
    This is a reversible spelling conversion, not path normalization.
    """
    windows = os.name == "nt" if windows is None else windows
    return value.replace("/", "\\") if windows else value


def portable_source_link_target(value: str, *, windows: bool | None = None) -> str:
    """Recover Git/archive spelling before checking the original blob digest."""
    windows = os.name == "nt" if windows is None else windows
    return value.replace("\\", "/") if windows else value


def materialize_source_links(destination: Path, aliases: dict[str, str], files: set[str]) -> None:
    """Publish aliases after their complete pinned namespace is available."""
    source = destination.resolve(strict=True)
    kinds = source_link_directories(aliases, files)
    for name, link in aliases.items():
        destination.joinpath(*source_path(name).parts).symlink_to(
            native_source_link_target(link), target_is_directory=kinds[name])
    for name in aliases:
        alias = destination.joinpath(*source_path(name).parts)
        if not alias.resolve(strict=True).is_relative_to(source):
            raise ValueError("committed source symlink escapes its source closure")


def snapshot(repository: Path, revision: str, destination: Path,
             selected: set[str] | None = None) -> dict:
    """Read pinned objects, optionally projecting an exact set of file paths.

    Working files, replacement refs, export substitutions and caches never
    supply source bytes. A selection still retains all content/type checks.
    """
    revision = git(repository, "rev-parse", "--verify", "--end-of-options",
                   revision + "^{commit}").decode("ascii").strip()
    records: list[dict] = []
    repositories: list[dict] = []
    aliases: dict[str, str] = {}
    total = 0
    source = destination.resolve()
    if selected is not None:
        if not selected or len(selected) > MAX_FILES:
            raise ValueError("selected source inventory is empty or excessive")
        selected = {source_path(name).as_posix() for name in selected}
    folded: set[str] = set()
    spellings: dict[str, str] = {}

    def visit(repo: Path, commit: str, target: Path, prefix: PurePosixPath) -> None:
        nonlocal total
        git(repo, "cat-file", "-e", commit + "^{commit}")
        repositories.append({"path": prefix.as_posix(), "revision": commit})
        entries = git(repo, "ls-tree", "-r", "-z", "--full-tree", commit)
        if len(entries) > 64 * 1024 * 1024:
            raise ValueError("committed source listing exceeds its byte limit")
        children: list[tuple[Path, str, Path, PurePosixPath]] = []
        with subprocess.Popen(["git", "--no-replace-objects", "-C", str(repo), "cat-file", "--batch"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              env=source_git_environment()) as reader:
            assert reader.stdin is not None and reader.stdout is not None
            try:
                for entry in entries.split(b"\0"):
                    if not entry:
                        continue
                    header, raw_name = entry.split(b"\t", 1)
                    mode, kind, object_id = header.decode("ascii").split()
                    name = source_path(raw_name.decode("utf-8"))
                    relative = prefix / name
                    if selected is not None and relative.as_posix() not in selected:
                        if mode != "160000" or not any(
                                item.startswith(relative.as_posix() + "/") for item in selected):
                            continue
                    for count in range(1, len(relative.parts) + 1):
                        namespace = PurePosixPath(*relative.parts[:count]).as_posix()
                        previous = spellings.setdefault(namespace.casefold(), namespace)
                        if previous != namespace:
                            raise ValueError(f"case-insensitive source collision: {relative}")
                    if relative.as_posix().casefold() in folded:
                        raise ValueError(f"case-insensitive source collision: {relative}")
                    folded.add(relative.as_posix().casefold())
                    if len(folded) > MAX_FILES:
                        raise ValueError("source file count exceeds its limit")
                    output = target.joinpath(*name.parts)
                    if mode == "160000" and kind == "commit":
                        children.append((repo.joinpath(*name.parts), object_id, output, relative))
                        continue
                    if kind != "blob" or mode not in ("100644", "100755", "120000"):
                        raise ValueError(f"unsupported committed source type: {relative}")
                    output.parent.mkdir(parents=True, exist_ok=True)
                    if (not output.parent.resolve().is_relative_to(source) or
                            output.exists() or output.is_symlink()):
                        raise ValueError(f"source output escapes or collides: {relative}")
                    reader.stdin.write(object_id.encode("ascii") + b"\n")
                    reader.stdin.flush()
                    response = reader.stdout.readline(256).decode("ascii").split()
                    if len(response) != 3 or response[:2] != [object_id, "blob"]:
                        raise ValueError("invalid or incomplete Git object response")
                    size = int(response[2])
                    total += size
                    if size < 0 or size > MAX_FILE_BYTES or total > MAX_SOURCE_BYTES:
                        raise ValueError("committed source byte budget exceeded")
                    value = reader.stdout.read(size)
                    if len(value) != size or reader.stdout.read(1) != b"\n":
                        raise ValueError("incomplete committed source object")
                    if mode == "120000":
                        link = value.decode("utf-8")
                        if (not link or len(link) > 4096 or PurePosixPath(link).is_absolute() or
                                "\\" in link or re.match(r"^[A-Za-z]:", link) or
                                any(ord(character) < 32 or ord(character) == 127 for character in link)):
                            raise ValueError(f"absolute or nonportable source symlink: {relative}")
                        aliases[relative.as_posix()] = link
                    else:
                        output.write_bytes(value)
                        output.chmod(0o755 if mode == "100755" else 0o644)
                    records.append({"path": relative.as_posix(), "mode": mode, "bytes": size,
                                    "sha256": hashlib.sha256(value).hexdigest(), "git_object": object_id})
            finally:
                reader.stdin.close()
                reader.stdout.close()
                if reader.wait() != 0:
                    raise ValueError("Git object reader failed")
        for child, pinned, output, relative in children:
            if not child.is_dir():
                raise ValueError(f"required pinned submodule is not available locally: {relative}")
            output.mkdir(parents=True, exist_ok=False)
            visit(child, pinned, output, relative)

    destination.mkdir()
    visit(repository.resolve(), revision, destination, PurePosixPath("."))
    materialize_source_links(destination, aliases, {record["path"] for record in records})
    if selected is not None and selected != {record["path"] for record in records}:
        raise ValueError("selected source inventory contains missing committed files")
    return {"format": 1, "revision": revision, "bytes": total,
            "repositories": sorted(repositories, key=lambda item: item["path"]),
            "files": sorted(records, key=lambda item: item["path"])}


def verify_sources(source: Path, inventory: dict) -> None:
    for record in inventory["files"]:
        file = source.joinpath(*source_path(record["path"]).parts)
        mode = record["mode"]
        observed = file.lstat()
        if mode == "120000":
            if not stat.S_ISLNK(observed.st_mode):
                raise ValueError(f"source symlink replaced: {record['path']}")
            value = portable_source_link_target(os.readlink(file)).encode("utf-8")
            identity = hashlib.sha256(value).hexdigest()
        else:
            if not stat.S_ISREG(observed.st_mode):
                raise ValueError(f"source file type changed: {record['path']}")
            if os.name != "nt" and bool(observed.st_mode & 0o111) != (mode == "100755"):
                raise ValueError(f"source executable mode changed: {record['path']}")
            identity = digest(file)
        if identity != record["sha256"]:
            raise ValueError(f"committed source content changed: {record['path']}")


def copy_openssl_archive(source: Path, archive: Path, output: Path) -> dict:
    """Keep official source bytes and existing license/provenance, not a host SDK."""
    provider = source / "third_party/openssl"
    with (provider / "provenance.toml").open("rb") as stream:
        provenance = tomllib.load(stream)
    expected = provenance.get("archive-sha256", "")
    if provenance.get("format") != 1 or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("unsupported or incomplete OpenSSL source provenance")
    if not archive.is_file() or archive.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("OpenSSL source archive is absent or exceeds its byte limit")
    licenses = provenance.get("files", [])
    if (not provenance.get("license") or not licenses or
            not any(item.get("path") == provenance.get("license-path") for item in licenses)):
        raise ValueError("OpenSSL source provenance requires its pinned upstream license")
    for item in licenses:
        path = provider.joinpath(*source_path(item["path"]).parts)
        if digest(path) != item["sha256"]:
            raise ValueError("OpenSSL upstream license/provenance file differs")
    # Hash the copy, never trust an earlier observation of a mutable input file.
    output.parent.mkdir()
    with archive.open("rb") as original, output.open("xb") as copied:
        size = 0
        while chunk := original.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                raise ValueError("OpenSSL archive grew beyond its byte limit")
            copied.write(chunk)
    if digest(output) != expected:
        raise ValueError("OpenSSL archive SHA-256 does not match committed provenance")
    return {"name": "openssl", "version": provenance["version"], "file": output.name,
            "sha256": expected, "license": provenance["license"], "url": provenance["archive"],
            "prerequisites": ["compatible system toolchain", "Perl", "Make or platform equivalent"],
            "provider": "sources/third_party/openssl/local",
            "configuration": "Build explicitly for the selected target using the included official sources; generated headers are not universal."}


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run_bootstrap_tool(arguments: list[str], *, stdout=None) -> None:
    # Own only the explicit bootstrap-tool child, never unrelated processes.
    # Engine still owns compilation scheduling, execution and cancellation.
    creation = ({"start_new_session": True} if os.name == "posix" else
                {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP})
    with subprocess.Popen(arguments, stdout=stdout, **creation) as child:
        try:
            if child.wait(timeout=3600) != 0:
                raise subprocess.CalledProcessError(child.returncode, arguments)
        except BaseException:
            if child.poll() is None:
                try:
                    if os.name == "posix":
                        os.killpg(child.pid, signal.SIGTERM)
                    else:
                        child.send_signal(signal.CTRL_BREAK_EVENT)
                except ProcessLookupError:
                    pass
                except OSError:
                    if os.name != "nt":
                        raise
                    # A redirected/non-console Windows caller may be unable to
                    # deliver a console event. Seed's owned process jobs remain
                    # responsible for retiring its children when it exits.
                    child.terminate()
                try:
                    child.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    if os.name == "posix":
                        os.killpg(child.pid, signal.SIGKILL)
                    else:
                        child.kill()
                    child.wait()
            raise


def run_seed(arguments: list[str]) -> None:
    run_bootstrap_tool(arguments)


def bootstrap_input_names(variant: str) -> list[str]:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", variant):
        raise ValueError("invalid explicit bootstrap variant")
    return [f"seed-{variant}.recipe", f"launcher-{variant}.recipe",
            f"stage0-{variant}." + ("ps1" if os.name == "nt" else "sh")]


def export_bootstrap_inputs(source: Path, metadata: Path, seed: Path,
                            roots: list[str], variant: str, jobs: int) -> list[str]:
    names = bootstrap_input_names(variant)
    if type(jobs) is not int or jobs < 1:
        raise ValueError("bootstrap preparation requires a positive worker limit")
    # This is the one preparation sequence for archives and checked-in reference
    # data. Engine owns the manifest parser, graph, policies and cold export.
    common = [str(seed), str(source), "--profile", "release", "--jobs", str(jobs),
              "--bootstrap-variant", variant]
    for binding in roots:
        common += ["--bootstrap-root", binding]
    for target, option, name in (
            ("bootstrap::seed", "--bootstrap-recipe", names[0]),
            ("bootstrap::launcher", "--bootstrap-recipe", names[1]),
            ("bootstrap::launcher", "--bootstrap-entrypoint", names[2])):
        run_seed(common + ["--target", target, option, str(metadata / name)])
    return names


def write_archive(bundle: Path, inventory: dict, members: list[str], archive: Path) -> None:
    expected = {"sources/" + item["path"]: item for item in inventory["files"]}
    for name in members:
        if name not in expected:
            file = bundle / name
            if not stat.S_ISREG(file.lstat().st_mode):
                raise ValueError(f"bootstrap metadata must be a regular file: {name}")
            expected[name] = {"sha256": digest(file), "mode": "100644"}

    class HashedReader:
        def __init__(self, stream):
            self.stream = stream
            self.hash = hashlib.sha256()

        def read(self, size: int) -> bytes:
            chunk = self.stream.read(size)
            self.hash.update(chunk)
            return chunk

    with tarfile.open(archive, "w", format=tarfile.PAX_FORMAT, dereference=False) as stream:
        for name in sorted(members):
            path = bundle / name
            info = stream.gettarinfo(str(path), arcname=name)
            record = expected[name]
            info.uid = info.gid = info.mtime = 0
            info.uname = info.gname = ""
            if info.isfile() and record["mode"] != "120000":
                if name.startswith("sources/") and os.name != "nt" and bool(info.mode & 0o111) != (record["mode"] == "100755"):
                    raise ValueError(f"source executable mode changed during archiving: {name}")
                info.mode = 0o755 if record["mode"] == "100755" else 0o644
                with path.open("rb") as contents:
                    reader = HashedReader(contents)
                    stream.addfile(info, reader)
                observed = reader.hash.hexdigest()
            elif info.issym() and record["mode"] == "120000":
                info.linkname = portable_source_link_target(info.linkname)
                observed = hashlib.sha256(info.linkname.encode("utf-8")).hexdigest()
                stream.addfile(info)
            else:
                raise ValueError(f"source type changed during archiving: {name}")
            if observed != record["sha256"]:
                raise ValueError(f"source content changed during archiving: {name}")


def prepare(repository: Path, revision: str, output: Path, seed: Path,
            openssl: Path, roots: list[str], variant: str, jobs: int,
            version: str | None = None) -> Path:
    # Bind a release label to the committed source authority. Unversioned
    # engineering bootstrap preparation remains compatible with earlier callers.
    if version is not None and (not isinstance(version, str) or len(version) > 128 or
            not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?", version)):
        raise ValueError("source distribution version must be a bounded release identity")
    repository = repository.resolve(strict=True)
    output = output.absolute()
    if output.resolve().is_relative_to(repository) or repository.is_relative_to(output.resolve()):
        raise ValueError("source distribution output must be separate from the repository")
    if output.exists() or output.is_symlink():
        raise ValueError("source distribution output already exists")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", variant):
        raise ValueError("invalid explicit bootstrap variant")
    seed = seed.resolve(strict=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".vix-source-", dir=output.parent) as staging:
        bundle = Path(staging) / "bundle"
        bundle.mkdir()
        source, metadata = bundle / "sources", bundle / "bootstrap"
        inventory = snapshot(repository, revision, source)
        if version is not None:
            authority = source / "VERSION"
            if (authority.is_symlink() or not authority.is_file() or authority.stat().st_size > 256 or
                    authority.read_text(encoding="ascii").strip() != version):
                raise ValueError("source distribution version differs from its committed VERSION authority")
        metadata.mkdir()
        write_json(metadata / "source-inventory.json", inventory)
        dependency = copy_openssl_archive(source, openssl, bundle / "dependencies/openssl.tar.gz")
        write_json(metadata / "dependencies.json", {"format": 1, "dependencies": [dependency]})
        names = export_bootstrap_inputs(source, metadata, seed, roots, variant, jobs)
        verify_sources(source, inventory)
        # Explicit inventory: no recursive archive of build directories, homes,
        # publication receipts or caller credentials next to the chosen files.
        members = ["sources/" + record["path"] for record in inventory["files"]]
        members += ["dependencies/openssl.tar.gz"]
        members += ["bootstrap/" + name for name in (
            "source-inventory.json", "dependencies.json", *names)]
        manifest = {"format": 1, "revision": inventory["revision"], "variant": variant,
                    "files": [{"path": name, "sha256": digest(bundle / name)} for name in members
                              if not (bundle / name).is_symlink()],
                    "system_prerequisites": ["compatible system C/C++ toolchain and SDK",
                                             ("authorized PowerShell 5.1 or newer and a configured MSVC developer environment" if os.name == "nt"
                                              else "POSIX shell/core utilities for this entrypoint"),
                                             "OpenSSL build prerequisites from dependencies.json"],
                    "bootstrap_tools_in_binary_distribution": False}
        if version is not None:
            manifest["version"] = version
        write_json(metadata / "source-bundle.json", manifest)
        members += ["bootstrap/source-bundle.json"]
        archive = bundle / "vix-sources.tar"
        write_archive(bundle, inventory, members, archive)
        identity = {"format": 1, "revision": inventory["revision"], "file": archive.name,
                    "sha256": digest(archive), "bytes": archive.stat().st_size}
        if version is not None:
            identity["version"] = version
        write_json(bundle / "archive.json", identity)
        if output.exists() or output.is_symlink():
            raise ValueError("source distribution destination appeared during preparation")
        bundle.rename(output)
    return output / "vix-sources.tar"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--version", help="explicit release identity for a distribution candidate; omit for unversioned bootstrap preparation")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=Path, required=True)
    parser.add_argument("--openssl-archive", type=Path, required=True)
    parser.add_argument("--tool-root", action="append", required=True)
    parser.add_argument("--variant", required=True)
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=1)
    arguments = parser.parse_args()
    try:
        archive = prepare(arguments.repository, arguments.revision, arguments.output,
                          arguments.seed, arguments.openssl_archive, arguments.tool_root,
                          arguments.variant, arguments.jobs, arguments.version)
        print(f"Prepared source archive: {archive}")
        return 0
    except KeyboardInterrupt:
        print("source preparation interrupted; no complete bundle published", file=sys.stderr)
        return 130
    except (OSError, ValueError, subprocess.SubprocessError, KeyError) as error:
        print(f"source preparation failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
