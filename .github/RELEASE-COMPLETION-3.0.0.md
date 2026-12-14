# Vix 3.0.0 complete distribution revision

Status: preparation only. No complete archive has been published. The owner must review the exact candidate inventory and hosted qualification before dispatching `.github/workflows/release.yml` from `next`.

## Existing public release

The published `v3.0.0` tag points to `fa7bbb0153c202f32dbd1630473c537d0ac762c8`. The public release was published on 2026-12-14. Its signed manifest has sequence 192 and identifies one Linux x86_64 GNU host archive plus three separate target SDK archives. The original host archive has SHA-256 `20871d7d4c9bff404e77bd2e18520cfb778785a870cf4e5076a74f9fe62bd260`. The signed manifest and signature have SHA-256 values `81a09b94a052e02a3ff76818ad484e05f504ef0e5281d4aa536caa507ad3a342` and `4e62b3ff2655f6fa215b5072bd64fdddf39546a4a74af64df77c325a998ae3c2` respectively.

These files and the release tag must remain unchanged. Previously downloaded content and verification metadata retain their original meaning.

## Distinct completion assets

The complete release definition requires five native host archives: Linux GNU x86_64 and ARM64, Windows x86_64 MSVC, and macOS x86_64 and ARM64. Each archive contains the matching CLI and native SDK plus the independently qualified Android ARM64 API 21, Android x86_64 API 21 and WASI Preview 2 target SDKs. The target SDKs remain isolated under `target-sdks/<target>` and are not linked into native programs by default.

Each archive filename includes `distribution-<root source SHA prefix>`. The embedded `release-build-info.toml` records the full root and CLI revisions. This distinguishes new bytes and source provenance from the original Linux archive while retaining the 3.0.0 software version. The additional signed metadata is `release-manifest-complete.toml` and `release-signature-complete.toml`, with a sequence greater than the original 192. The new manifest covers all five complete archives and has no separate downloadable target SDK components. A `SHA256SUMS-COMPLETE` inventory accompanies it.

Complete-archive builds explicitly generate native SDK usage metadata after placing the required OpenSSL libraries inside the archive prefix. Ordinary CMake SDK installs may use OpenSSL from a separate prefix and retain their CMake export contract without claiming that the external library is packaged. The archive build and independent consumer gate require the generated, hash-checked metadata.

The existing native Alpine musl x86_64 and ARM64 jobs qualify focused Standard behavior, but the inspected release contracts do not define them as complete native host distributions. Android and WASI are target SDKs, not host CLIs. Windows ARM64 appears in the host tuple parser but has no mandatory native release runner or approved 3.0.0 host archive requirement. None of these environments is silently treated as one of the five complete hosts.

The protected publication workflow is manual. It requires complete native qualification, independent archive extraction and relocation, SDK consumers, target cross-compilation, candidate inventory validation, GitHub provenance verification, the existing public metadata hashes above, a maintainer-entered approval phrase, and the protected signing environment. It rejects collisions with existing release asset names and never uses `--clobber`. It uploads the signed manifest last, so the new complete channel is not advertised by its distribution source until the asset set has been uploaded.

Uploading to an existing public GitHub release is not atomic. A failed upload could leave some new assets visible without the complete manifest. Such a failure must be repaired without overwriting old assets and reviewed before retry. The workflow does not edit the original tag, original release metadata, old assets, or original release notes.

## Review and publication boundary

Before publication, review the exact five archive filenames, byte sizes, SHA-256 values, source revision, pinned submodule revisions, independent runner results and provenance attestations. Confirm that the production signing key remains available only to the protected release environment. Check whether the existing GitHub release permits additional assets under its current settings. The owner must then decide whether to append the distinct assets to `v3.0.0` using the manual workflow and how to explain the distribution revision in the release notes.

The protected `vix-production-release` environment currently requires reviewers and permits deployments only from `v3.0.0`. The complete distribution workflow must run from the reviewed `next` source revision, because the historical tag cannot be moved. After reviewing the exact candidates and before dispatch, the maintainer must explicitly allow `next` in that environment's deployment branch policy while keeping required review and secret isolation. Remove that temporary branch allowance after publication. Do not dispatch from the old tag or bypass the environment protection.

The Downloads catalog must identify the complete archives as primary only after they are actually published and signed. The legacy Linux archive, installer, separate target SDKs, and their verification files must remain available as historical release assets. Existing website source changes are outside this repository and are not performed by this workflow.

Native compilers, system SDKs, Android NDK and WASI SDK are external development prerequisites. Windows managed installation and self-upgrade are not implemented. Automatic upgrade remains experimental; manual extraction does not create a managed installation receipt. No Windows or macOS archive is qualified by local Linux execution alone.

Windows x86_64 qualification uses a Windows Server 2022 runner. The Universal CRT `api-ms-win-crt-*` imports are Windows 10+ API-set contracts, not separately distributed DLL files. Native inspection of the release CLI found imports of `MSVCP140.dll`, `VCRUNTIME140.dll` and `VCRUNTIME140_1.dll`. These must come from the Visual Studio x64 redistributable directory and be placed next to `vix.exe`; the runner's System32 copies are not evidence of a self-contained archive. The copied DLLs remain unmodified, and redistribution is subject to the Visual Studio license terms and [Microsoft's published redistributable list](https://learn.microsoft.com/visualstudio/releases/2022/redistribution). Other non-system imports must resolve from the archive or remain explicit platform prerequisites. No claim about older Windows releases follows from this runner result.

The macOS packaging build links zlib from the Apple SDK, as the native Network/TLS/HTTP qualification does. It rejects a Homebrew zlib runtime reference so an extracted archive does not depend on the runner's Homebrew prefix. OpenSSL is built into the archive prefix and its runtime libraries are relocated with the CLI.

Independent archive qualification inspects the complete Mach-O and PE runtime dependency closure after extraction. Non-system imports must resolve from the archive, including macOS dylibs, Windows zlib and Visual C++ runtime DLLs; the runner's installed copies do not satisfy those requirements.

The macOS relocation pass also visits every packaged SDK dylib, including versionless compatibility aliases. Their own install-name entries are not external dependencies, while their actual imports must be relocated and independently checked.

Native macOS ARM64 inspection also found `libfmt.12.dylib` as a CLI runtime dependency. The archive assembler accepts only the installed Homebrew fmt keg for that library, copies and relocates it with the CLI, and includes the upstream MIT license. Unrelated Homebrew dylibs still fail assembly rather than silently becoming runtime dependencies.

The macOS Intel runner has usable CMake, Ninja, SQLite, Brotli and curl installations, but Homebrew no longer provides current bottles for that runner. An unrestricted `brew install` attempted to rebuild CMake and its dependency tree from source for over 25 minutes. Pinning CMake was not sufficient: the current `fmt` formula required a newer CMake. Skipping Homebrew dependencies made the `fmt` build fail, so the workflow retains installed direct inputs where usable while allowing Homebrew to install or upgrade dependencies required by missing inputs. Intel qualification may therefore take substantially longer than other hosts. Native builds and independent archive tests determine whether the inputs are usable. Windows Git Bash also rewrites `dumpbin /dependents` as a filesystem path unless MSYS path conversion is disabled for that invocation; this affects the dependency inspection command, not the PE binary.

Native Windows candidate metadata uses CRLF line endings. The archive inventory accepts LF and CRLF while still requiring one exact value for each identity field. This prevents a valid Windows ZIP from failing its own inventory after SDK and CLI compilation.

The first five-host independent archive qualification found two further issues after all five candidate archives had assembled. On both macOS runners, the qualification workspace was created under `/var`, which macOS maps through a symbolic link to `/private/var`; the CLI correctly rejects linked ancestors when creating a project. The qualification script now passes the canonical temporary directory, preserving that security check. On Windows MSVC, default development Run enabled GCC/Clang sanitizer flags and failed configuration. The CLI now leaves automatic sanitizers off on Windows while preserving explicit diagnostic requests and their compiler compatibility checks. These corrections require a new, complete qualification run; the first five archives are superseded and must not be published.
