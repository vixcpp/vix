#!/usr/bin/env python3
"""Keep the superseded publication verifiable and its sequence monotonic."""

from __future__ import annotations

import os
from pathlib import Path
import sys


def main() -> None:
    root = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(root / 'scripts'))
    from next_release_sequence import next_sequence

    record = root / '.github/release-history/v3.0.0-initial'
    manifest = (record / 'release-manifest.toml').read_bytes()
    signature = (record / 'release-signature.toml').read_bytes()
    public_key = '1deb80c4346d314805a785126b99471caacd1d052860dd1b21d34bce265a32eb'
    openssl = os.environ.get('VIX_TEST_OPENSSL', 'openssl')
    assert next_sequence(manifest, signature, 'vix-release-2026-01', public_key, openssl) == 193
    for tampered_manifest, tampered_signature in (
            (manifest.replace(b'sequence = 192', b'sequence = 191'), signature),
            (manifest, signature.replace(b'key-id = "vix-release-2026-01"', b'key-id = "unknown"'))):
        try:
            next_sequence(tampered_manifest, tampered_signature,
                          'vix-release-2026-01', public_key, openssl)
        except ValueError:
            pass
        else:
            raise AssertionError('tampered release history was accepted')


if __name__ == '__main__':
    main()
