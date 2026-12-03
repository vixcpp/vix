# Vix 3 Phase 6 — Platform qualification status

## Scope and revision

Admission baseline: `3492e67fda661afb732e055887923fc29bf91e01`, branch `integration/http-tls-release`. This report records work on the existing Phase 6 tree, later consolidated into canonical branch `next` at `/home/softadastra/vixcpp/vix`. Prior Phase 2B, 3B, 4, and 5 evidence remains applicable where noted; this phase does not rerun the HTTP fuzz campaign or TLS authentication matrix.

Linux x86_64 is the only platform runtime-qualified in this continuation. The canonical workflow already declares Linux x86_64/ARM64, macOS x86_64/ARM64, and Windows x86_64 foundation jobs. Those matrix entries are execution plans, not results obtained in this environment. Native Windows and macOS execution, Android device/emulator execution, and WASI host execution remain open.

### Consolidation and portability amendment — 2026-12-03

The experimental HTTP/TLS CMake options now permit Linux, macOS, and Windows configurations. `TlsConfig.cpp` uses `InetPtonA` with Winsock headers on Windows and `inet_pton` on POSIX for IP identity parsing. A private cross-platform temporary-file fixture replaces POSIX-only certificate file setup in the public HTTPS test. The interop harness now locates curl portably, avoids `select()` on Windows subprocess pipes, configures platform library search paths, and creates a temporary OpenSSL configuration file. The POSIX socketpair-based private TLS driver remains limited to Linux/macOS, and the POSIX HTTP public API and private TLS exchange fixtures remain excluded on Windows. These are build-enablement changes; there is still no native Windows, macOS, or Linux ARM64 runtime result.

The workflow push trigger recognizes `integration/http-tls-release`, but no native TLS/HTTP matrix job was executed by hosted CI during consolidation. The existing native foundation matrix is not evidence for TLS or HTTP. Do not interpret CMake availability as platform qualification.

## Background-provider LeakSanitizer investigation

The reproduced report was `10,832 byte(s) leaked in 50 allocation(s)` in a standalone background-provider HTTPS process. The allocation stacks included OpenSSL error-queue storage allocated by `ERR_clear_error()` in `OpenSslDriver::invoke()` on Network continuation workers, alongside OpenSSL provider/cipher allocations. The workers belonged to a process-global pool and previously remained alive until its static destructor. OpenSSL had been initialized later than the pool, so process exit ran OpenSSL cleanup while those worker threads still existed. Thread-local OpenSSL state was therefore still reachable only from workers that exited too late.

The cooperative provider has no continuation worker pool; its operations run and retire on the driving thread. Its standalone leak-detection run did not reproduce the background report. A diagnostic-only early OpenSSL initialization changed static cleanup registration order and made the same background test pass. That experiment, together with allocation stacks and the absence of growth in the 2,000-operation probe, identifies shutdown ordering and worker thread-local lifetime as the cause; it was not retained as a production workaround.

Network continuation workers now have provider leases. Background provider creation acquires a lease; explicit shutdown or final core destruction releases it. The last release drains queued callbacks, waits for active work, then stops and joins the workers before process teardown. Provider startup failures release the lease as well. If the final release occurs from a continuation worker, that worker marks the pool for retirement and returns without self-joining. Both worker functions drain and exit; a subsequent provider creation reaps their thread objects before starting a fresh pool. This also covers the otherwise exceptional callback-owned-last-provider case without adding a reaper thread or global OpenSSL cleanup.

`SSL_CTX` and `SSL` remain owned by existing RAII/context state and `OpenSslDriver`; its destruction frees the session and context. Cooperative execution retains its existing ownership model. No OpenSSL global cleanup call, leak suppression, sanitizer option change, public API change, or worker architecture redesign was added. OpenSSL documents that thread-local resources are normally reclaimed when their owning thread exits; see [OpenSSL initialization and cleanup](https://docs.openssl.org/3.5/man3/OPENSSL_init_crypto/).

### Regression evidence

| Evidence | Result |
| --- | --- |
| Original background standalone HTTPS LSan diagnostic | Reproduced before the retirement correction: 10,832 bytes / 50 allocations. |
| 2,000 sequential background TLS exchanges with memory snapshots | In the Release `mallinfo2` probe, live bytes were 687,376 at startup, 776,000 after 1 exchange, 833,456 after 10, 887,856 after 100, 936,192 after 1,000, and 952,448 after 2,000; after destroying TLS config/provider the reading was 935,216/914,144 bytes. The increase plateaus and largely remains as allocator/OpenSSL process state, rather than scaling by a fixed amount per exchange. `mallinfo2` is allocator accounting, not an object-level leak detector. |
| LeakSanitizer batch at 1 and 2,000 background exchanges | Both final-source runs pass with no leak report. During staged diagnosis, an intermediate worker-originated final-release path left the same 1,808 bytes / two OpenSSL allocations at either count; adding retire-when-idle and callback reacquire coverage removed that residual. ASan's `mallinfo2` values are zero due allocator interception, so LSan result is the relevant sanitizer evidence. |
| ASan/LSan interop process matrix, background provider | **21/21 pass**, no leak report, `ASAN_OPTIONS=detect_leaks=1`; includes DNS/IP identity failure cases and TLS 1.2/1.3 exchanges. |
| Continuation startup failure, concurrent startup, process-exit drain, provider retirement | All pass with leak detection. |
| Provider restart/retirement stress | 32 sequential create/shutdown cycles and 8 concurrent callers × 16 cycles pass. |
| Final worker release from a continuation callback, including pool reaping and restart | Passes ten LeakSanitizer repetitions. |
| Background versus cooperative shutdown | Background provider now drains and joins its leased global continuation workers during last-provider retirement. Cooperative provider remains thread-free and progresses synchronously; its shutdown path does not own or retire the background pool. Existing cooperative TLS tests pass. |

The Network worker lifecycle is now explicitly provider-owned rather than process-exit-owned. The pool's static destructor remains a final process-exit drain for abnormal/unretired infrastructure, not the normal resource retirement path.

## HTTP 204 HTTPS shutdown observation

The Phase 5 curl probe received the complete HTTPS 204 response, after which the Vix server's required TLS close handshake returned `vix.network:31` (`peer_closed`). This separates HTTP response transmission from authenticated bidirectional TLS shutdown. The strict `peer_closed`/`peer_truncated` distinction is preserved. Changing the public server completion contract to report response transmission independently requires a separate contract decision; no such behavior change is included here. A Python TLS client that reciprocates `close_notify` continues to pass the 204 case.

## Cross-platform capability inventory

`Verified` means runtime evidence exists for the named environment and capability. Source presence or cross-compilation is not runtime qualification.

| Domain | Linux x86_64 | Linux ARM64 | Windows x86_64/MSVC | macOS ARM64/x86_64 | Android | WASI Preview 2 |
| --- | --- | --- | --- | --- | --- | --- |
| Standard | Verified by canonical Debug/Release/sanitizer suites | Declared CI matrix; execution not available here | Declared CI matrix; execution not available here | Declared CI matrix; execution not available here | Build/runtime evidence is capability-specific and not established by this continuation | Exception-free portable subset; host runtime evidence pending |
| Files | POSIX provider verified by Linux suites | Native job declared, runtime result pending | Windows provider source and CI job declared; runtime result pending | POSIX provider source and CI job declared; runtime result pending | NDK/POSIX source exists; device permissions/runtime evidence pending | Preopened-resource subset only; host capability tests pending |
| Process | POSIX provider verified by canonical Linux suite | Native job declared, execution pending | Windows source exists; spawn/pipe/handle evidence pending | POSIX source exists; native process evidence pending | API-constrained POSIX source; device runtime evidence pending | Unsupported by current provider |
| Network | Linux epoll provider, background/cooperative lifecycle and HTTP/TLS suites verified | Provider source exists; native execution evidence pending | Winsock/WSAPoll source and foundation job exist; runtime evidence pending | kqueue source and foundation jobs exist; runtime evidence pending | NDK provider source and tests exist; emulator/device evidence pending | Cooperative P2 provider only; host capability execution pending; background mode unsupported |
| Concurrency | Native worker tests verified on Linux | Native implementation; runtime evidence pending | Native implementation; runtime evidence pending | Native implementation; runtime evidence pending | Native implementation; device evidence pending | Execution-resource provider unsupported |
| TLS | OpenSSL 3.5.9 authentication, lifecycle, interop, LSan and HTTP composition verified | CMake opt-in enabled; platform runtime/provider qualification absent | CMake opt-in and Windows IP SAN parsing enabled; Winsock TLS runtime/lifecycle evidence absent | CMake opt-in enabled; kqueue TLS runtime/lifecycle evidence absent | TLS not enabled by current release gate; runtime/certificate-store work pending | Unsupported by current release scope |
| HTTP/HTTPS | HTTP/1.1 and HTTPS subset verified; HTTP-only OpenSSL isolation and package tests pass | CMake opt-in enabled; runtime evidence pending | CMake opt-in enabled; Windows HTTP/HTTPS interop and SDK runtime evidence absent; POSIX-specific test fixtures remain excluded | CMake opt-in enabled; native HTTP/HTTPS runtime and SDK evidence absent | Not qualified; capability-specific tests pending | Unsupported HTTP/HTTPS scope |
| Toolchain / SDK | GNU 13.3, CMake/Ninja, installed/relocated consumers verified | Runner declared; toolchain and artifact execution pending | MSVC foundation runner declared; CLI/install/SDK package qualification pending | Apple Clang foundation runners declared; CLI/install/SDK package qualification pending | NDK package/consumer tests need device execution | WASI SDK/Wasmtime source configuration exists; host runtime and package evidence pending |

The prior IP identity source blocker is corrected in source, but the Windows branch has not been compiled or run by MSVC. The new portable test fixture is Linux-verified only. Native execution remains necessary before claiming Windows/macOS capability.

Linux musl and Windows ARM64 are additional qualification targets where runners/toolchains permit. Android (`arm64-v8a`, `x86_64`) and WASI must advertise capability-specific support; unsupported Process, Concurrency, background WASI Network, and HTTP/TLS capabilities are not implied by successful compilation.

## CI and dependency provisioning

The existing experimental Linux job downloads the pinned upstream OpenSSL 3.5.9 source archive, checks SHA-256 `603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a`, builds a static installation, and passes that root to SDK consumers. The version remains constrained to `>=3.5.9,<3.6`. The local dependency copy was rebuilt with its canonical prefix at `.vix/dependencies/openssl-3.5.9`; its executable now reports that in-root OpenSSL directory. The supported version policy is unchanged. The portability workflow trigger has not run on GitHub, and no native TLS-enabled Windows/macOS/Linux ARM64 jobs have produced results.

Release qualification still needs native Debug/Release, applicable sanitizers, domain runtime suites, HTTP/HTTPS interop, installed/relocated consumers, HTTP-only dependency isolation, CLI/install checks, and retained logs per mandatory OS and architecture. No publication workflow or stable target was enabled.

## Validation performed in this continuation

Toolchain: GNU C++ 13.3.0, Linux x86_64, OpenSSL 3.5.9 at `/home/softadastra/vixcpp/dependencies/openssl-3.5.9`; strict project warnings enabled. Final source revision includes the worker-originated retirement path.

- Debug canonical CTest suite: **46/46 passed**, including installed TLS/HTTP SDK package consumers, TLS lifecycle, HTTP parser/exchange and HTTPS exchange tests.
- Release canonical CTest suite: **46/46 passed**.
- ASan/UBSan canonical CTest suite with `ASAN_OPTIONS=detect_leaks=1`: **46/46 passed**, including installed TLS/HTTP SDK package consumers, TLS private driver, memory qualification, HTTP parser/exchange and HTTPS exchange tests.
- Background standalone HTTP/HTTPS interop under ASan/LSan: **21/21 passed**.
- Background memory probe under ASan/LSan: **1/1 and 2,000/2,000 exchanges passed**, with no leak report after TLS configuration and provider teardown.
- ASan/LSan continuation retirement subset, ten repetitions of each: partial startup, concurrent startup, exit drain, provider retirement, worker retirement, and worker reacquire passed (60 executable runs total).
- Focused TSan subset, five repetitions of each: six continuation startup/retirement cases, transport lease and cooperative progress passed (40 executable runs total; no TSan findings).
- ASan/LSan lifecycle subset: transport lease, cooperative progress, TLS private driver and HTTPS private exchange passed (8/8 distinct CTest cases before the worker-originated branch was added; the earlier report's 45-case statement is stale).
- Repeated 32-provider sequential and 128-provider concurrent create/shutdown cases passed inside each provider-retirement run.
- The new CMake workflow YAML was reviewed but not executed by hosted GitHub Actions. Native Windows/macOS and non-x86_64 Linux remain unexecuted in this environment.

The historical report contains 45/45 Release and ASan/UBSan counts, but the archived Release and ASan CTest logs contain 46 executed test names each. Their generated inventories and the current Linux CTest inventory contain the same 46 names, with no added or missing case. The 45 counts were stale report entries, not an inventory delta; the final 46/46 results supersede them.

After consolidation and rebuilding the in-root OpenSSL copy, canonical Debug and Release were each rebuilt with strict Vix warnings enabled and passed 46/46. A TLS-disabled HTTP-only configure/build and installed consumer passed; its CMake cache contains no OpenSSL discovery entries. These are Linux x86_64 results only.

No compiler warnings appeared in the completed Debug, Release, or ASan/UBSan builds. Exact CTest counts refer to registered CTest executables/cases, not to every individual assertion in their source.

## Remaining release gates

1. Run native Windows x86_64/MSVC, macOS ARM64/x86_64, and Linux ARM64 foundation and TLS/HTTP jobs. Windows ARM64 and Linux musl remain additional targets where runners permit.
2. Resolve the curl HTTPS 204 application-completion contract through explicit API review; retain strict TLS closure identities until that decision.
3. Run the changed workflow on hosted CI and retain its OpenSSL provenance/build logs and SDK relocation results.
4. Obtain formal human security review and platform approval. Stable SDK promotion remains a separate later release gate.

No cross-platform qualification is claimed from the Linux results. Canonical development now continues from `/home/softadastra/vixcpp/vix` on branch `next`; see `vix3-workspace-consolidation.md` for preserved copies and in-root backups.

## Current continuation — physical cleanup and native CI preparation

This section is the current continuation status and supersedes older statements above where they differ. The repository remains on canonical branch `next`, starting from consolidation baseline `f186bd2c12f2b432d0d678d9e1907fbd6627aed3`.

### Consolidated workspace cleanup

- Before cleanup, the integration checkout was at `0c991afe3ea4bed8466ff526a8b5b2bbdfa2062a`; its live binary diff SHA-256 exactly matched `.vix/backups/vix-http-tls-worktree-20261203T052220Z.patch` (`f99d3ac7d287fbd511976a9344fc4d180555749feb9e457a3cf8417d1edb5e1b`). Its untracked test support file is in the verified backup tar (`a5487cfd47c3f1ae1cde39a28017ee1d9b025b87fe18677f9c8490d02de435d1`).
- The canonical root bundle `.vix/backups/vix3-consolidated-next-f186bd2-20261203.bundle` verifies and has SHA-256 `a76e54889ac707f83edfef733400dd727411d8d4fb84124311dea6f6220a9ce6`. All 12 historical phase bundles are byte-identical to their pre-deletion external copies and pass `git bundle verify` inside `.vix/backups/historical-bundles`.
- `/home/softadastra/vixcpp/vix-http-tls-integration`, `/home/softadastra/vixcpp/dependencies`, and 12 external `/home/softadastra/vixcpp/vix-phase*.bundle` files have been removed after verification. The only external project copy intentionally retained is `/home/softadastra/vixcpp/cli` pending its separate history review. No other sibling project was changed.
- `.vix/` remains Git-ignored. The three active consolidated build caches have no references to the removed directories. Other sibling project build/configuration files had no reference to the removed dependency path.

### Fresh consolidated-source sanitizer baseline

The new `.vix/builds/phase6-consolidated-asan` tree used GNU C++ 13.3.0, OpenSSL 3.5.9 from `.vix/dependencies/openssl-3.5.9`, strict Vix warnings, and `VIX_ENABLE_SANITIZERS=ON`. The first sandboxed CTest attempt could not run LeakSanitizer under the environment's ptrace restriction and could not bind test loopback listeners. The unchanged 46-test suite was rerun outside those restrictions with `ASAN_OPTIONS=detect_leaks=1:halt_on_error=1` and `UBSAN_OPTIONS=halt_on_error=1`: **46/46 passed**, no sanitizer findings or compiler warnings.

### Portability corrections and regressions

- `domains/http/tests/public_api_test.cpp` no longer opens a POSIX native socket for its cooperative-client test. It now uses a background Vix Network listener and HTTP session peer, checks the parsed request and response, and still verifies that `network::run` drives the cooperative client. The Windows exclusion was removed from `domains/http/tests/CMakeLists.txt`.
- `tests/sdk_tls_consumer/main.cpp` no longer uses `/tmp`, `mkstemp`, `fdopen`, or `unlink`. It uses the shared private `tests/support/TemporaryFile.hpp` fixture, which uses the Windows temporary-file APIs or POSIX `mkstemp` as appropriate. Provider shutdown remains asserted; diagnostic output reports its exact error identity if it fails.
- `cmake/VixTlsPackageTest.cmake` and `cmake/VixHttpPackageTest.cmake` now pass the selected configuration to consumer builds. This closes the multi-config build/executable-path mismatch for Visual Studio and preserves single-config behavior.
- The portable HTTP API loopback case passed 1/1 in Debug, 1/1 in Release, and 1/1 under ASan/UBSan with leak detection. HTTP package relocation passed in Debug, Release, and ASan/UBSan. TLS package relocation passed 10/10 consecutive Debug repetitions after the test fixture update and passed in Release and ASan/UBSan. The same installed Debug TLS consumer binary then completed 50/50 additional direct executions.
- One earlier TLS SDK consumer invocation failed at the existing `provider.shutdown()` assertion; that run predated diagnostic output and did not retain the identity. The immediate rerun and ten consecutive repetitions passed. This is recorded as an observed transient rather than silently discarded; hosted native repetitions remain important evidence.
- The consolidated CLI Release build completed with its configured `-Werror` diagnostics. `vix --version` and `vix --help` passed on Linux x86_64. `vix-installer` and `vix-release-tool` also built; their `--help` arguments are not supported (they print usage and return 2), so no invalid smoke command is included.

### Native workflow and CLI submodule reachability

- `.github/workflows/canonical-ci.yml` now has an `experimental-http-tls-native` matrix for `ubuntu-24.04-arm`, `macos-15-intel`, macOS 15 ARM64, and `windows-2022` MSVC. Each job verifies the CLI gitlink, provisions OpenSSL 3.5.9 from the pinned upstream archive with SHA-256 `603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a`, builds the CLI and TLS/HTTP SDK in Debug and Release, runs native CTest, runs the independent HTTP/HTTPS interop harness, and checks HTTP-only OpenSSL isolation. The Windows job uses MSVC, Strawberry Perl, NASM, and the OpenSSL `VC-WIN64A` build. The existing canonical matrix's macOS ARM64 label and release-qualification workflow were updated from retired `macos-14` to `macos-15`; the Intel runner remains `macos-15-intel`. GitHub's [runner image inventory](https://github.com/actions/runner-images) documents the macOS 14 retirement and current macOS 15 architecture labels.
- The root-pinned CLI commit is `6295e51b782f8de7275af4c4b2b1f4e3fd42dd5f`; it was not present on any previously advertised CLI branch. To make recursive checkout safe without rewriting existing refs, a new CLI remote branch `integration/phase6-native-qualification` was created at exactly that commit. The workflow fetches this dedicated ref and checks the pin is its ancestor before proceeding. No existing CLI branch or tag was changed.
- YAML syntax parsing and `git diff --check` pass locally. No native Windows, macOS, or ARM64 hosted result is claimed until Actions actually runs.

### Current gate status

Linux x86_64 retains its prior full qualification and has the fresh 46/46 sanitizer baseline plus affected package/public API reruns. The native Windows, macOS, and Linux ARM64 jobs are prepared but pending hosted execution. Android and WASI remain capability-specific as described above. The HTTPS 204 curl observation still reports `vix.network:31 peer_closed` after response transmission; strict TLS shutdown semantics are unchanged. Cross-platform qualification, the curl completion-contract review, and formal human security approval remain open release gates. Stable targets remain experimental.
