# Vix 3 Phase 6 — Platform qualification status

## Scope and revision

Admission baseline: `3492e67fda661afb732e055887923fc29bf91e01`, branch `integration/http-tls-release`. This report records work on the existing Phase 6 tree, later consolidated into canonical branch `next` at `/home/softadastra/vixcpp/vix`. Prior Phase 2B, 3B, 4, and 5 evidence remains applicable where noted; this phase does not rerun the HTTP fuzz campaign or TLS authentication matrix.

Current status is determined by the hosted run evidence near the end of this report. Linux x86_64/ARM64 and macOS ARM64/x86_64 have passed native Foundation and experimental Network/TLS/HTTP jobs. Windows x86_64/MSVC Foundation and Debug Network/TLS/HTTP tests have passed, while external interoperability, Release, and HTTP-only isolation remain open after a private test-fixture compile failure. Android device/emulator runtime evidence remains open; Android cross-build results and the WASI capability job are reported separately. Historical pre-CI statements below are retained as findings from their dates, not current status.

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
| Standard | Verified by canonical Debug/Release/sanitizer suites | Native Foundation 37/37 | Native Foundation 33/33 | Native Foundation 33/33 on each architecture | Cross-build only; device runtime pending | Exception-free portable subset only |
| Files | Linux native Foundation suite passed | Native Foundation 37/37 | Windows Foundation 33/33 | Native Foundation 33/33 on each architecture | NDK/POSIX cross-build; device permissions/runtime pending | Preopened-resource subset only |
| Process | Linux native Foundation suite passed | Native Foundation 37/37 | Windows Foundation 33/33 | Native Foundation 33/33 on each architecture | API-constrained POSIX source; device runtime pending | Unsupported by current provider |
| Network | Epoll background/cooperative and TLS composition verified | Native Foundation and 46/46 Debug/Release experimental tests | Winsock/WSAPoll Foundation and 39/39 Debug experimental tests; external interop/Release pending | kqueue Foundation and 41/41 Debug/Release experimental tests on ARM64; x86_64 experimental job passed | NDK cross-build; emulator/device runtime pending | Cooperative P2 capability only; background mode unsupported |
| Concurrency | Native and focused sanitizer worker tests passed | Native Foundation 37/37, including shutdown regression | Native Foundation 33/33 | Native Foundation 33/33 on each architecture | Cross-build only; device runtime pending | Execution-resource provider unsupported |
| TLS | OpenSSL 3.5.9 authentication/lifecycle/interop/LSan verified | 46/46 Debug/Release and 21/21 interop | OpenSSL 3.5.9, 39/39 Debug incl. installed consumers; interop/Release pending | ARM64 and x86_64 experimental jobs passed Debug/Release/interop | Not enabled by current release gate | Unsupported by current release scope |
| HTTP/HTTPS | HTTP/1.1 and HTTPS subset, packages, and HTTP-only isolation verified | 46/46 Debug/Release, 21/21 interop, HTTP-only isolation | 39/39 Debug incl. installed consumers; interop/Release/HTTP-only pending | ARM64 and x86_64 experimental jobs passed Debug/Release/interop/HTTP-only isolation | Not qualified; device runtime pending | Unsupported HTTP/HTTPS scope |
| Toolchain / SDK | GNU 13.3, CMake/Ninja, installed/relocated consumers verified | Hosted native installed SDK, CLI, interop | MSVC Foundation, CLI tools and Debug installed SDK verified; final matrix pending | Apple Clang Foundation, CLI, installed SDK and interop verified | NDK cross-build only; device validation pending | WASI capability job passed; unsupported domains remain excluded |

The prior IP identity and test-fixture blockers were corrected and exercised by native MSVC and Apple Clang jobs. Windows external interoperability, Release, and HTTP-only isolation remain pending the next hosted run. The native results above are engineering evidence for the tested configurations; they do not grant formal security approval or stable SDK status.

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

## Phase 6 continuation — final local lifecycle corrections and hosted run 52

This section supersedes the older “pending hosted execution” statements where this new evidence applies. The canonical source tree is on `next`; the corrected source commit is `5f3a0bf5acf7740f88737703a9d50a80425e5db0`, based on the locally validated integration source at `8fa03b22efb1695ecf046a7925068b43a642944b`. The dedicated hosted branch `integration/phase6-native-qualification` was fast-forwarded to `5f3a0bf`; `next`, release tags, and publication settings were not changed.

### Reproduced runtime defects and corrections

- **Provider reactor use-after-free (ASan).** On the consolidated ASan build, `vix_http_private_exchange_test` reproduced a worker calling `ProviderCore::wake()` after `ProviderCore::shutdown()` had reset the reactor. An accepted command was published under `queue_m`, but its wake occurred after releasing that mutex; shutdown could queue and drain its sentinel, join, and destroy the reactor before the delayed wake dereferenced it. `enqueue()` now keeps command publication and wake under `queue_m`, so shutdown’s `accepting=false` transition cannot overtake an accepted notification. A separate `reactor_m` protects wake access against native reactor destruction. The same lifecycle test and final full ASan/UBSan/LSan suite pass after the correction.
- **Cancellation-registration race (TSan).** Focused TSan `vix_network_operation_runner_test` found a race between `OperationRecord::observe_cancellation()` emplacing a `CancellationRegistration` and terminal cleanup resetting that optional. An already-cancelled token can synchronously post its callback; the reactor may complete the operation before registration publication returns. Registration publication now uses the existing operation mutex and checks that the phase is still live. Terminal cleanup moves the registration out under that mutex and retires it after releasing the lock. This avoids concurrent optional mutation and retaining a registration installed after completion.
- **macOS native reset identity in HTTPS.** Hosted run 51 reproduced failure in case 24, `complete_length_incomplete_tls_close`, on both macOS architectures: the HTTP client had fully parsed the `Content-Length` response, then TLS receive surfaced `vix.network:27` (`connection_reset`) instead of TLS-domain `peer_truncated`. TLS now normalizes `network::peer_closed` and `network::connection_reset` to `tls::peer_truncated` when the TLS layer has not authenticated peer `close_notify`. HTTP continues to accept the already-complete independently framed response, while incomplete response framing remains failure. The Network reset identity remains unchanged outside TLS, and successful TLS shutdown still requires OpenSSL to complete the authenticated bidirectional close before a racing native reset is ignored as cleanup.
- **Windows static OpenSSL link interface.** Hosted run 51’s Windows CLI Release tool failed to link static OpenSSL because `vix::crypto` did not propagate the OpenSSL static library’s Winsock and certificate-store requirements. The `vix::crypto` CMake target now propagates `ws2_32` and `crypt32` for Windows OpenSSL consumers, including static and interface target forms. This correction is in crypto commit `d602f1873e67c634b6fb976090ed02e9fff14f22`, published on the dedicated `integration/windows-openssl-system-libs` submodule branch; the pinned commit was verified remotely before the root gitlink was advanced.

No TLS verification bypass, weaker shutdown semantics, custom cryptography, or public API change was introduced. Cancellation registration and provider wake/reactor retirement remain implementation-private.

### Final local evidence on source commit 5f3a0bf

| Configuration | Result |
| --- | --- |
| Debug canonical CTest, GNU 13.3, OpenSSL 3.5.9 | 46/46 passed. |
| Release canonical CTest, GNU 13.3, OpenSSL 3.5.9 | 46/46 passed. |
| ASan/UBSan/LSan canonical CTest, leak detection enabled, OpenSSL 3.5.9 | 46/46 passed; no sanitizer findings. |
| Focused TSan set: operation runner, transport lease, cooperative progress, TLS driver, HTTP exchange, HTTPS exchange | 6/6 passed with `halt_on_error=1`; no findings after the registration fix. |
| TSan already-cancelled operation runner repetition | 10/10 passed after the fix. |
| HTTP-only canonical subset | 41/41 passed; HTTP/TLS integration and TLS targets are disabled, and the cache has no OpenSSL discovery entries. |
| External HTTP/HTTPS interoperability | 21/21 passed, including 64 KiB fixed/chunked transfers, HEAD/204, DNS/IP identity checks, TLS 1.2/1.3, closure, and incomplete-message rejection. |
| Separate curl HTTPS 204 shutdown probe | Response received; Vix server reports `vix.network:31` (`peer_closed`) for failed authenticated TLS shutdown, consistent with the strict server completion contract. |

Installed and relocated SDK consumers ran inside all three canonical 46-test matrices; the HTTP-only SDK consumer also passed in its 41-test matrix. No compiler warnings were emitted in the final Debug, Release, ASan/UBSan, or focused TSan builds. The full interoperability run was separate from the curl 204 probe; the probe intentionally exits before the 21-case matrix.

### Hosted native qualification status

Hosted run 51 (`47072457338`, source `8fa03b2`) confirmed Linux ARM64 Debug/Release TLS/HTTP, native interoperability, HTTP-only isolation, and Linux/macOS/Windows foundation jobs. It failed Windows before domain tests at the CLI `vix_release_tool` static OpenSSL link and failed macOS ARM64 and x86_64 at the complete-framing HTTPS case described above. Those findings drove the corrections above; run 51 is historical failure evidence, not qualification of the corrected source.

Hosted run 52 (`47081990099`, source `5f3a0bf`) is the current native qualification attempt. It contains 18 jobs across Linux x86_64/ARM64, Windows MSVC, macOS ARM64/x86_64, Alpine musl x86_64/ARM64, Android cross-builds, WASI, foundation sanitizers, CLI contracts, and clang-tidy. At report preparation, those jobs were queued or in progress. No Windows/macOS qualification claim is made until the native TLS/HTTP jobs and their SDK/CLI checks finish. Update this section with each hosted conclusion before closing Phase 6.

The HTTPS 204 curl limitation, Android runtime limitations, WASI capability limits, second-native-platform evidence, formal human security/platform approval, and stable SDK promotion remain distinct release gates. No stable target promotion or Phase 7 work is included.

### Hosted run 52 findings and corrected continuation

Run 52 completed with 15 successful jobs and three failed jobs. Linux x86_64 and ARM64 experimental Network/TLS/HTTP jobs passed their native Debug/Release, interoperability, and HTTP-only checks. Windows and both macOS Foundation jobs passed. macOS x86_64 experimental Network/TLS/HTTP passed. Alpine musl x86_64 and ARM64, both Android cross-builds, WASI Preview 2, Linux Foundation ASan/UBSan, the pinned CLI contracts, and clang-tidy passed within their stated scopes. The failed jobs establish the following gates on source commit `5f3a0bf`:

- Linux ARM64 Foundation: `vix_concurrency_execution_resource_test` timed out after 180 seconds in `notification_reset_self_deactivation_and_shutdown_wait`; 36/37 Foundation executables passed.
- macOS ARM64 experimental HTTP/TLS: 41/41 Debug tests passed, then the standalone `vix_http_interop_peer` failed to compile because its direct `<openssl/ssl.h>` use lacked an `OpenSSL::SSL` include dependency. Release and HTTP-only steps did not run.
- Windows MSVC experimental HTTP/TLS: OpenSSL 3.5.9 and zlib provisioning succeeded; the CLI, installer, and release tool compiled and linked. The job stopped when its Bash script looked for `cli-build/Release/vix.exe`, while MSVC placed that executable at `cli-build/vix.exe`. TLS/HTTP runtime steps did not run.

The local Concurrency stress run reproduced the shutdown hang. The worker exit predicate includes `outstanding_notifications == 0` under `ResourceState::mutex`, but `release_notification_obligation()` previously decremented the count outside that mutex. Notification delivery could set the count to zero and notify between the worker's predicate check and entry into its condition-variable wait. The correction publishes the decrement under `ResourceState::mutex` and notifies after unlocking. The test also now retains the cancellation callback registration in the controlling thread through shutdown; a work-local registration could be retired after cancellation publication but before callback invocation, which made the test wait for a callback that registration reset could validly suppress. Phase markers identify the exact blocking step if a future regression occurs. No public API or timing limit changed.

The interop peer test target now links `OpenSSL::SSL` and `OpenSSL::Crypto` explicitly for its direct OpenSSL API use. Both native CI CLI steps now invoke the MSVC CLI from its observed `cli-build/vix.exe` location. These are test and workflow dependency corrections; the production HTTP-only dependency graph is unchanged.

On the corrected local source, the Concurrency executable passed 120/120 consecutive Debug runs and 40/40 TSan runs with no TSan finding. The complete Debug, Release, and ASan/UBSan/LSan canonical suites each passed 46/46 with local loopback permission, including installed and relocated SDK consumers. Leak detection remained enabled, and no sanitizer finding or compiler warning was reported. The HTTP-only suite passed 41/41; its CMake cache contains no OpenSSL discovery entry. An initial sandboxed Debug run failed because local `socket()` returned `EPERM`; this was a sandbox restriction, and the authorized loopback run passed. A previous authorized Debug run reached 45/46 before an intermittent Network operation-runner timeout; that focused executable subsequently passed 10/10 isolated repetitions and the final Debug suite passed 46/46. The hosted native rerun on these corrections is recorded below.

### Native CI continuation on corrected source

Hosted [run 53](https://github.com/vixcpp/vix/actions/runs/47270922354) used source commit `82ea9b69ba063e72b040966637582e9098159090`. The Linux ARM64 Foundation job passed after the Concurrency lost-wakeup correction. macOS ARM64 built the private interop peer and passed the Debug TLS/HTTP tests, then stopped in the external-client TLS 1.3 case because the runner's curl returned exit 4 (“A requested feature, protocol or option was not found built-in”). This was an external test-tool capability, not a Vix protocol result. The follow-up push cancelled unfinished run-53 jobs; those jobs are not treated as passed.

Private `interop_test.py` now uses Python's standard-library TLS client for the TLS 1.3 external-client cases. That client pins TLS 1.3, verifies the DNS or IP certificate identity using the generated trust root, sends the complete request (including the 64 KiB POST), verifies response status and body length, and sends `close_notify` with `unwrap()`. curl remains the independent TLS 1.2 client. The 204 shutdown probe still uses curl and preserves the reported `peer_closed` limitation. The private interop target now receives OpenSSL headers directly without adding duplicate static OpenSSL libraries to its link line. These changes neither alter production TLS policy nor add a production dependency. The revised matrix passed **21/21 locally in Debug** and **21/21 under ASan/UBSan/LSan with leak detection**. The local shell's default `/opt/lampp/bin/curl` is too old to recognize `--tls-max`; these runs selected the system `/usr/bin/curl` 8.5.0 explicitly through `PATH`. That tool selection is recorded so the local test result is reproducible.

The fixture correction is commit `b570cd92a5bc8a12cf1959e359e8987615329145`, pushed by fast-forward only to the dedicated `integration/phase6-native-qualification` branch. [Hosted run 54](https://github.com/vixcpp/vix/actions/runs/47272510224) completed with **17 successful jobs and one failed job**. The Linux x86_64/ARM64 and macOS ARM64/x86_64 experimental Network/TLS/HTTP jobs passed their native Debug/Release, independent interoperability, and HTTP-only isolation steps. The Linux ARM64 job logged 46/46 Debug and 46/46 Release tests and 21/21 interoperability cases. The macOS ARM64 job logged 41/41 Debug and 41/41 Release tests and 21/21 interoperability cases. All five mandatory native Foundation jobs, Linux Foundation sanitizers, CLI full contracts, clang-tidy, both musl jobs, both Android cross-builds, and WASI passed within their stated scopes. Windows MSVC Foundation passed, but the experimental TLS/HTTP job stopped while compiling `vix_http_https_public_api_test`: `tests/support/TemporaryFile.hpp` used `std::fopen`, and MSVC emitted C4996 under the build's warnings-as-errors policy. Windows TLS/HTTP runtime and SDK evidence therefore remained open on this revision.

The Windows fixture now uses `fopen_s` on that platform; the POSIX path is unchanged. Its affected HTTPS public API regression passed locally (1/1). Run 54 also exposed two Linux ARM64 compiler warnings in the legacy Requests submodule's URL decoder. `from_hex()` returned `char` with a `-1` invalid-input sentinel; where `char` is unsigned, the sentinel became 255, so malformed percent escapes could be decoded instead of preserved. The corrected submodule uses `int` for the sentinel and both decoded nibbles. Existing `%ZZ` coverage was extended to invalid high and low digits. The Requests `params_test` passed when compiled with `-funsigned-char -Wall -Wextra -Werror`, and the changed library rebuilt with no compiler warning. Its new submodule commit is `5b1f7d7`, reachable from the dedicated Requests integration branch before the root gitlink advances. No legacy Requests feature was added.

The hosted logs also contain upstream OpenSSL 3.5.9 MSVC C warnings and macOS linker/archive duplicate or empty-archive warnings. These are distinguished from Vix compiler diagnostics; they are not presented as zero-warning third-party builds. The Vix Requests warning and Windows Vix test-fixture warning are corrected on the following source revision. A fresh hosted matrix on that revision is required before closing the Windows runtime gate.

### Installed Windows TLS SDK link interface

[Hosted run 55](https://github.com/vixcpp/vix/actions/runs/47276322740) used root commit `978cde0493115d3a674c5fa4ad2f985fe7dbf188` and completed with 17 successful jobs and one failed Windows experimental TLS/HTTP job. The Windows job built the CLI, installer, release tool and Debug TLS/HTTP sources, then ran 39 registered Debug tests: 37 passed and the two installed, relocated TLS and HTTP SDK consumer tests failed. Their executables could not link static OpenSSL `libcrypto` because the exported `vix::tls_experimental` target omitted Windows certificate-store libraries (`crypt32`; `ws2_32` is also a static OpenSSL dependency). Consequently the Windows Release, external interoperability, and HTTP-only steps did not run on that revision. All other run-55 jobs passed, including Linux and macOS native experimental TLS/HTTP, their installed consumers and interoperability, five mandatory Foundation jobs, Linux Foundation sanitizers, CLI contracts, musl, Android cross-builds, WASI and clang-tidy.

The TLS static target now carries `ws2_32` and `crypt32` in its Windows public link interface, so the requirements are available to installed SDK consumers. The affected Linux Debug installed TLS and HTTP package tests passed 2/2 after the CMake edit. The following native run establishes the MSVC link result.

[Hosted run 56](https://github.com/vixcpp/vix/actions/runs/47369819727), on `661ec12c072d33e3271bd3f98618e21508de3d5a`, established that the Windows static link correction works: the Windows MSVC Debug TLS/HTTP job passed **39/39 registered tests**, including the two installed, relocated SDK consumers that failed in run 55. Its next step stopped while compiling the private interop peer because MSVC treats `std::getenv` as a C4996 error under the strict warnings policy. No Windows external interoperability, Release, or HTTP-only result is claimed from this run. The private peer now uses `getenv_s` on Windows to check its two test-control environment variables; the POSIX branch keeps `std::getenv`. It is never installed or linked into SDK consumers. The affected local Debug interop matrix passed **21/21** after this edit. A native rerun is required to validate the MSVC branch.

The other **17 run-56 jobs passed**. Linux ARM64 logged 46/46 Debug, 46/46 Release, 21/21 external interoperability, and HTTP-only isolation without a Vix source compiler warning; its Foundation job logged 37/37. Linux x86_64, macOS ARM64 and x86_64 experimental Network/TLS/HTTP jobs passed Debug/Release, interoperability and HTTP-only isolation. The macOS Foundation jobs each logged 33/33, Windows Foundation 33/33, Linux Foundation jobs 37/37, and Linux Foundation ASan/UBSan 37/37. The full pinned CLI contracts job, both musl jobs, both Android cross-builds, WASI capability job and clang-tidy passed in their declared scopes. This is Linux and macOS native engineering evidence, not Android device evidence or formal security approval.

### Operation-runner reentrancy test ordering

[Hosted run 57](https://github.com/vixcpp/vix/actions/runs/47374737676) on `3eca9e5ee72b7f32c7d10fedda477f28dfe828ac` built the Windows private interop peer past its former C4996 error. Independently, its Linux ARM64 experimental job passed 46/46 Debug tests and 21/21 interoperability cases, then failed **one of 46 Release tests**: `vix_network_operation_runner_test` asserted that a nested synchronous `run()` must report `operation_in_progress`. The original test awaited a `connect()` that could finish before `await_suspend()` committed. In that valid interleaving, the coroutine continued inline on the calling thread, where the nested `run()` is permitted. The test therefore conflated completion-before-suspension with actual reentry from a provider continuation. No production completion defect was established by this failure.

The regression now awaits a listener accept while no connection is pending. Only after the awaiter has committed suspension does the controlling thread initiate a connect. The resumed coroutine must then run on the background continuation worker or inside a cooperative progress turn, and the existing strict `operation_in_progress` assertion remains. This fixes the test's happens-before premise without sleeps, a longer timeout, or a weaker assertion. On the corrected local source, the focused executable passed **100/100 Debug**, **100/100 Release**, and **50/50 TSan** repetitions with no TSan finding. The complete Debug, Release, and ASan/UBSan/LSan canonical suites each passed **46/46** with leak detection enabled and no sanitizer finding. Native ARM64 Release confirmation remains pending a new hosted run.
