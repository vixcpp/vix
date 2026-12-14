#!/usr/bin/env python3
"""Verify the previous signed manifest and return its successor sequence."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
import tempfile


def field(data: bytes, name: str) -> str:
    matches = re.findall(rb"^" + name.encode() + rb' = "?([A-Za-z0-9._-]+)"?$', data, re.M)
    if len(matches) != 1:
        raise ValueError(f"missing or duplicated {name}")
    return matches[0].decode("ascii")


def next_sequence(manifest: bytes, envelope: bytes, key_id: str, public_key: str,
                  openssl: str = "openssl") -> int:
    if field(envelope, "format") != "1" or field(envelope, "algorithm") != "ed25519":
        raise ValueError("unsupported release signature format")
    if field(envelope, "key-id") != key_id:
        raise ValueError("release signature authority differs")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", public_key):
        raise ValueError("invalid public release authority")
    signature = bytes.fromhex(field(envelope, "signature"))
    if len(signature) != 64:
        raise ValueError("invalid Ed25519 signature length")
    if field(manifest, "format") != "1" or field(manifest, "generation") != "current":
        raise ValueError("unsupported previous release manifest")
    sequence = int(field(manifest, "sequence"))
    if sequence < 0 or sequence >= 2**63 - 1:
        raise ValueError("previous sequence is out of range")
    with tempfile.TemporaryDirectory(prefix="vix-release-sequence-") as temporary:
        root = Path(temporary)
        # SubjectPublicKeyInfo DER prefix for an Ed25519 public key.
        (root / "key.der").write_bytes(bytes.fromhex("302a300506032b6570032100" + public_key))
        (root / "signature").write_bytes(signature)
        (root / "payload").write_bytes(b"VIX-RELEASE-MANIFEST-v1\n" + manifest)
        result = subprocess.run([openssl, "pkeyutl", "-verify", "-rawin", "-pubin",
                                 "-inkey", str(root / "key.der"), "-keyform", "DER",
                                 "-sigfile", str(root / "signature"), "-in", str(root / "payload")],
                                capture_output=True, text=True, check=False)
        if result.returncode:
            raise ValueError("previous release signature verification failed")
    return sequence + 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--signature", type=Path, required=True)
    parser.add_argument("--key-id", required=True)
    parser.add_argument("--public-key", required=True)
    parser.add_argument("--openssl", default="openssl")
    args = parser.parse_args()
    print(next_sequence(args.manifest.read_bytes(), args.signature.read_bytes(),
                        args.key_id, args.public_key, args.openssl))


if __name__ == "__main__":
    main()
