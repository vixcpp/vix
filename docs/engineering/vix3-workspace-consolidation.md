# Vix 3 workspace consolidation

Date: 2026-12-03

## Canonical workspace

The canonical Vix 3 development root is `/home/softadastra/vixcpp/vix`, on branch `next`. Consolidation started from root `experimental/http-tls-integration` at `46b71aaa80ed74d5a7da29547a92d0f9a885599a`, its 852-entry dirty worktree, and the separate HTTP/TLS checkout at `0c991afe3ea4bed8466ff526a8b5b2bbdfa2062a` with 13 modified tracked files and its private temporary-file helper.

The root `next` branch was based at `05fc30c9b325cc7dccf24ef4ac05cfb093d47689`. Both development histories are retained. Root checkpoint commit `4c78e38` records the pre-existing canonical source changes (including the existing documentation/example deletions); `459819f` merges the completed HTTP/TLS qualification history; `e92c89f` carries the Phase 6 portability changes and fixes the duplicated TLS install/export block found during the merge; `3dce666` adds the shared temporary-file fixture helper. CLI submodule commits `e551794` and `6295e51` preserve its pre-existing registry tests and merge them with the CLI revision used by the HTTP/TLS history. The resulting development tree was fast-forwarded onto `next`. No force push, tag change, publication, or release operation occurred.

The HTTP/TLS worktree diff and previously ignored helper are now tracked in the canonical tree. The working Phase 6 changes include conditional Windows IP address parsing, cross-platform certificate fixture files, portable interop process startup/library setup, package test executable path handling, and opt-in CMake availability for Linux/macOS/Windows. These changes do not establish native qualification. Windows-specific POSIX fixtures remain excluded, and no native Windows, macOS, or Linux ARM64 run is claimed.

## Backups and retained history

Before changing the root worktree, verified Git bundles and byte-preserving patches/archives were written under `.vix/backups/`:

- `vix-canonical-before-consolidation-20261203T052220Z.bundle` — verified; SHA-256 `dd94b73a388d41c2b5ef17f34856fd326ce77cc93f6adf402a20b690677a42c4`.
- `vix-http-tls-before-consolidation-20261203T052220Z.bundle` — verified; SHA-256 `ecf15e70df94464122533ec586e80f19a7b164c3a0685556edafef510efff75b`.
- Root, integration, and CLI pre-consolidation patches and untracked-file archives have SHA-256 entries in the handoff log and remain in the same directory.
- The 12 previously external `vix-phase*.bundle` files were copied under `.vix/backups/historical-bundles/`; every copied bundle passed `git bundle verify`.
- `.vix/backups/vix-cli-all-local-history-20261203.bundle` captures the canonical CLI submodule refs and the clean external CLI `dev` branch at `b12413aec11536bdd1e3e491c15576ddba6157ce`; SHA-256 `24dc75da92e619c50abc642803dcaf52382ffdf792d44a7fbf45098c2d6aa2bb`. That branch is 13 commits ahead of its `origin/dev` and 1,184 commits ahead of the canonical pinned CLI revision `6295e51`. Its history is available as `refs/remotes/consolidation/external-cli-dev` in the canonical submodule and in the verified bundle. It was not merged into the pinned CLI revision.

The canonical pre-consolidation worktree checkpoint is a local Git commit; the committed history contains both original root and HTTP/TLS qualification commits. A final post-consolidation root bundle is created after this report commit and its path/digest is recorded in the completion handoff.

## Dependencies and build artifacts

The external OpenSSL tree was copied to ignored `.vix/dependencies/`, including source, build source, installation, and archive. The upstream OpenSSL 3.5.9 source archive SHA-256 is `603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a`. The copied source was reconfigured and rebuilt with `.vix/dependencies/openssl-3.5.9` as its install and `OPENSSLDIR` prefix. `openssl version -a` reports OpenSSL 3.5.9 and the canonical in-root paths.

New Debug, Release, and HTTP-only build trees live under `.vix/builds/` and were freshly configured against this source root. Four existing Foundation build trees were moved intact to `.vix/builds/archive-before-consolidation/`. Five Phase 6 `/tmp` build trees and temporary HTTPS key/certificate fixtures were moved into ignored canonical archives. The historical `/tmp` build caches still name the old integration source path and are retained only as evidence; no active canonical build uses those caches.

## Validation

Using GNU C++ 13.3.0, Ninja, Linux x86_64, strict Vix warnings, and the rebuilt local OpenSSL 3.5.9:

- Debug configure and complete build succeeded; canonical CTest: **46/46 passed**.
- Release configure and complete build succeeded; canonical CTest: **46/46 passed**.
- HTTP-only configure and build succeeded with TLS disabled. Its installed HTTP SDK consumer passed, and its CMake cache contains no OpenSSL discovery entries.
- Installed SDK package consumers for the full Debug and Release configurations passed. The Phase 2B–6 historical detailed evidence remains in the imported engineering reports.
- CTest inventory reconciliation: current and archived generated inventories each register the same 46 test names. Archived Release and ASan/UBSan logs contain 46 executions. The older Phase 6 report's 45/45 Release and sanitizer count lines were stale report text; they do not describe a one-test inventory change. Current consolidation reruns pass 46/46.
- The first post-merge CTest attempt had three SDK consumer script failures because ignored `cmake/VixTestExecutable.cmake` had not been transferred. The helper was restored, added to the `.gitignore` allowlist, and the full Debug and Release suites then passed. No assertion was weakened.
- The merge initially duplicated TLS install/export declarations in `CMakeLists.txt`; CMake reproduced the duplicate-target error. The duplicate block was removed and fresh Debug/Release configuration, build, packaging, and tests passed.

No new ASan/UBSan or TSan campaign was run during consolidation; the accepted Phase 6 report retains the prior Linux results. No Windows, macOS, Linux ARM64, Android-device, or WASI-host runtime result is claimed. The HTTP-only check establishes OpenSSL isolation for this Linux build only.

## Remaining boundary and cleanup approval

No directories were deleted. The external integration checkout `/home/softadastra/vixcpp/vix-http-tls-integration`, external dependency tree `/home/softadastra/vixcpp/dependencies`, and original external phase bundles remain in place as recoverable copies until explicit approval to remove them. `/home/softadastra/vixcpp/cli` is a clean separate checkout whose `dev` history is also preserved internally and in the canonical CLI bundle; its cleanup is pending approval. Other sibling repositories, including VixC, documentation, Registry, and the website, were inspected as separate projects and left untouched.

The original Phase 6 curl HTTPS 204 observation remains unchanged: the complete HTTP response was sent, then strict TLS shutdown returned `vix.network:31` (`peer_closed`). No public completion semantics were changed. Native platform execution and Phase 6 CI jobs remain the next engineering work; stable promotion, formal security approval, and cross-platform qualification are not implied by this consolidation.
