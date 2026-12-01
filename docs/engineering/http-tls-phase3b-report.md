# HTTP/TLS Phase 3B — Deterministic fault injection and lifecycle qualification

## Durable recovery and resumed qualification (2026-12-01)

This section supersedes the environment-blocked status below. The preceding text records the earlier Phase 3B attempt and is retained as historical evidence. Phase 3B remains **unqualified** pending resolution of the TSan findings and remaining staged memory and deterministic lifecycle gates.

The bundle `/home/softadastra/vixcpp/vix-phase3b-dbaf719.bundle` was verified with SHA-256 `b6edecbd6d40466edf59428e918ec5bdf91610d358702ffdc6e35d050282df2a`; `git bundle verify` reported complete history. It was cloned without overwriting another directory into `/home/softadastra/vixcpp/vix-http-tls-integration`, on `integration/http-tls-release` at clean baseline `dbaf7194b8e1dbc38aa37ee58c7f50d4192df627`. The original `/home/softadastra/vixcpp/vix` was not edited. The previously available upstream OpenSSL 3.5.9 archive was copied into `/home/softadastra/vixcpp/dependencies/sources/`; its SHA-256 matches `603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a`. OpenSSL 3.5.9 was source-built and installed at `/home/softadastra/vixcpp/dependencies/openssl-3.5.9`. CMake found version 3.5.9 in the required `3.5.9...<3.6` range. The verified source archive, build source, and installed library are persistent outside `/tmp`.

### Resumed execution evidence

| Gate | Evidence | Status |
|---|---|---|
| Debug canonical suite | Full CTest 42/42; TLS, HTTPS, and all three SDK package consumers passed. The four affected TLS/HTTPS/Network executables passed again after the deadline-token correction. | Passed. |
| Release canonical suite | Full CTest 42/42, including installed and relocated SDK consumers. The four affected executables passed again after the correction. | Passed. |
| ASan/UBSan canonical suite | Full CTest 42/42; focused TLS driver also passed separately. The four affected executables passed again after the correction. No ASan/UBSan finding was reported. | Passed. |
| Real TLS short I/O | Private Network seam capped successful sends at 7 bytes and receives at 5 bytes in cooperative and background provider modes. OpenSSL handshake and subsequent lifecycle tests passed; counters established caps and repeated native send attempts. | Passed for the exercised path. |
| Backend fault scripting | Test-only OpenSSL creation-stage, fatal-error, WANT_READ-on-write and WANT_WRITE-on-read scripts ran within the passing private driver suite. The scripts prove state-machine handling, not that each OpenSSL direction naturally occurs. | Partial. |
| Timing-sensitive repetition | Debug private TLS driver, HTTPS public API, and HTTPS private exchange each passed 10 consecutive executions (30 executions total). | Passed for these executables. |
| Focused TSan | TLS private driver and Network cooperative-progress test passed. Network transport-lease test first reported three data races: deadline-token assignment/retirement in production and two observation/coroutine-lifetime races in its test harness. After the atomic deadline-token correction, retest reported only the two harness races. | **Failed; two unresolved findings.** |
| Memory | `/usr/bin/time` measured 12,724 KiB maximum RSS for the Debug private TLS test process (4.11 s) and 12,820 KiB for the HTTPS exchange test process (4.67 s). These whole-process peaks include baseline, OpenSSL, fixtures, and sequential cases. They do not separate context, idle/handshaking/active channels, exchange buffers, or churn. | Partial. |
| HTTP-only inventory and isolation | With `VIX_INSTALL_HTTP_EXPERIMENTAL=ON`, the fresh HTTP-only Debug suite passed 38/38, including the relocated package consumer. The earlier 37-test Phase 3B configuration had that option OFF; no test was removed. The HTTP-only cache had no OpenSSL entry, `ldd` on the HTTP API test had no SSL/crypto dependency, and `nm -u` on the HTTP library had no OpenSSL symbols. | Passed for Debug. |

The private driver test was corrected to pump each bounded 11-byte ciphertext transfer until OpenSSL completed the read. Its prior one-step assumption was invalid under partial progression. The provider lifecycle regression now waits for the observable resource count to reach zero before asserting shutdown, in both modes. The transport receive/send caps and maximum successful native byte counters are compiled only under private test definitions; they are absent from public Network headers. The OpenSSL session is still exercised in the regression. No public API or TLS policy changed.

The deadline-token race was reproduced by TSan at `OperationRecord::observe_deadline` and its deadline callback. The token is now atomic, and terminal cleanup uses `exchange(0)` to claim invalidation once. The affected Debug, Release, ASan/UBSan and TSan targets were rebuilt; the affected four-test subset passed in each of Debug, Release and ASan/UBSan, and the production race did not reappear in focused TSan. TSan still reported two races in `transport_lease_test.cpp` around `ResumeObservation` lifetime; neither may be suppressed or dismissed as a clean run. The Linux zero-sanitizer-findings gate therefore remains open.

### Updated TLS-I0–I3 gate status

| Acceptance area | Resumed evidence | Gate status |
|---|---|---|
| I0 supported backend and dependency provenance | Verified 3.5.9 archive and persistent installation; Debug/Release/ASan suites executed against it. | Substantially evidenced on Linux x86_64. |
| I0 transport lease, progress, memory bound | Real short I/O in both modes; private fault scripts; 10 TLS driver repetitions. TSan exposed a deadline-token race; staged allocation data and some deterministic arbitration cases remain absent. | Open. |
| I1 authentication and packaging | Accepted Phase 3 fixtures executed within 42-test suites; installed/relocated TLS and HTTPS consumers passed. | Evidenced for exercised Linux cases; human review pending. |
| I2 channel lifecycle and closure | Destruction, graceful shutdown, truncation and HTTPS framing cases ran; timing-sensitive suites repeated ten times. TSan harness races and unforced cancellation/deadline outcome permutations remain. | Open. |
| I3 isolation and promotion | Fresh HTTP-only 38/38 Debug suite, package relocation, cache/link/symbol isolation; no stable promotion or platform expansion. | Open pending formal approval and other platform qualification. |

No criterion is promoted to complete on the basis of source inspection, a scripted backend result alone, or the pre-correction test runs. The exact resulting commit and new durable bundle are recorded in the engineering handoff after commit creation.

## Result

Phase 3B work started from the accepted report commit `ed0f0a8489ed2c47170f99cfc5244f5c6c36dd3d` on `integration/http-tls-release`. The Phase 3 implementation and its Linux x86_64 evidence remain the accepted baseline. This phase adds private test-only TLS state-machine fault injection and corrects the channel-handle destruction behavior described below.

This report does **not** qualify TLS for stable promotion. The available OpenSSL installation is outside the required OpenSSL 3.5 LTS range. The configured TLS build stops at dependency discovery (`found 3.0.13; required 3.5.9...<3.6`). The network could not resolve the official OpenSSL download endpoint, even on the approved retry. Consequently, no Phase 3B TLS runtime, sanitizer, TSan, installed-TLS-consumer, memory, or TLS/HTTPS repetition result is claimed. Those are explicit remaining gates, not passes.

No Phase 4 work was started. Linux x86_64 is the only qualified native platform from the accepted Phase 3 report. macOS, Windows, musl, Android, and WASI remain unqualified. Stable promotion still requires technical completion and formal human security/platform approval.

## Commits and preserved history

- Starting commit: `ed0f0a8489ed2c47170f99cfc5244f5c6c36dd3d` (Phase 3 report); implementation baseline includes `d27e43a02694417b6ffec2f6211f40be1a90be55`.
- Phase 3B implementation commit: `3afe253bad42e81edaec8dd1554a23c012fad936` (`Add deterministic TLS lifecycle fault hooks`).
- Phase 3B report commit: this report follows the implementation commit on the branch; its exact commit ID is recorded in the final engineering handoff because a commit cannot contain its own hash.
- Branch: `integration/http-tls-release`.
- New verified baseline bundle: `/home/softadastra/vixcpp/vix-phase3b-recovery-ed0f0a8.bundle`.
- Bundle SHA-256: `9cd21460b8ca348b8ff19474c4f57252b02c7c8633904eb3a452397d094c3400`; `git bundle verify` reported a complete history containing the Phase 3 report commit.
- Earlier Phase 2B and Phase 3 bundles were preserved and not overwritten.

The requested working directory was absent at session start. It was reconstructed from the verified bundle into `/tmp/vix-phase1-aHWuG0vU/repo`. The accepted baseline was clean. Previously described uncommitted Phase 3B edits/build artifacts were not present in this runtime and could not be recovered; this report distinguishes new evidence from prior Phase 3 evidence.

## TLS-I0–I3 evidence matrix

| Gate | Accepted Phase 3 evidence | Phase 3B evidence | Status after this phase |
|---|---|---|---|
| I0 backend and provenance | OpenSSL 3.5.9 source build, official archive hash, configuration policy and Linux x86_64 Debug/Release/sanitizer results recorded in the Phase 3 report. | New verified bundle; system version check failed the supported floor. TLS configure could not proceed. | Partial; supported backend must be provisioned and Phase 3B suite run. |
| I0 private transport lease | Phase 3 lease, dormant operation, active operation, and provider ownership tests and repetitions. | No new lease race execution because TLS tests could not build. | Partial; Phase 3B races remain unqualified. |
| I0 progress/backpressure | Phase 3 background/cooperative loopback tests, bounded BIO design and session serialization. | Private scripts now represent WANT_READ/WANT_WRITE and injected fatal/error outcomes; they do not prove backend behavior. No TLS target was linked or run. | Partial; actual OpenSSL and native backpressure matrix pending. |
| I0 cancellation, deadline, lifetime | Existing Phase 3 tests and reported TSan correction/repetitions. | Added a channel-destruction/active-child regression; compile-checked only. | Partial; runtime arbitration, provider-stop, and sanitizer evidence pending. |
| I0 identity, roots, entropy | Phase 3 deterministic authentication fixtures and policy review. | No authentication implementation or bypass changed. No new fixture execution. | Partial; accepted evidence stands; no new qualification. |
| I1 client/server authentication | Phase 3 SAN-only identity, trust, certificate purpose, protocol version and no-mTLS evidence. | No new backend authentication tests executed. | Partial; repeat on supported backend remains necessary. |
| I1 packaging | Phase 3 TLS/HTTPS install and relocation consumers. | The HTTP-only package consumer passed; TLS installed/relocated consumer could not be configured against supported OpenSSL. | Partial. |
| I2 lifecycle/state | Phase 3 operation conflict, handshake, close, shutdown, cancellation, and moved-from evidence. | Destructor no longer invokes abortive close; regression added for an active read after dropping the channel handle. Not runtime-executed. | Partial; lifecycle fix awaits supported-backend execution and focused TSan. |
| I2 closure/truncation | Phase 3 peer-close/truncation and HTTPS framing semantics. | No new TLS closure tests executed. | Partial; Phase 3 evidence retained, no additional qualification. |
| I3 security/package isolation | Phase 3 OpenSSL 3.5.9 floor, secure defaults, package export and HTTP-only independence. | HTTP-only cache, executable linkage and library symbols contained no OpenSSL references; HTTP-only consumer suite passed. | Partial; TLS package and supported dependency qualification pending. |
| I3 platforms and release approval | Linux x86_64 evidence; other platforms and human approval explicitly pending. | No platform changes or promotion. | Pending outside Phase 3B. |

## Backend and security policy

OpenSSL remains the sole backend. No custom cryptography or alternate TLS backend is introduced. The project target requires OpenSSL `>=3.5.9, <3.6`, following the Phase 3 policy. The Phase 3 qualification source was the official `https://www.openssl.org/source/openssl-3.5.9.tar.gz` archive with SHA-256 `603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a`.

Reproducible dependency provisioning on a connected Linux x86_64 build host:

```sh
curl -fL -o openssl-3.5.9.tar.gz https://www.openssl.org/source/openssl-3.5.9.tar.gz
echo '603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a  openssl-3.5.9.tar.gz' | sha256sum --check
tar -xzf openssl-3.5.9.tar.gz
cd openssl-3.5.9
./Configure linux-x86_64 --prefix=/opt/vix-deps/openssl-3.5.9 --openssldir=/opt/vix-deps/openssl-3.5.9/ssl shared
make -j"$(getconf _NPROCESSORS_ONLN)"
make install_sw
cmake -S /path/to/vix -B build -DOPENSSL_ROOT_DIR=/opt/vix-deps/openssl-3.5.9
```

The downloaded source must be checked against the published digest before extraction. CI images, Linux release builders, package-consumer jobs, and developer environments that enable TLS tests or TLS/HTTPS builds must provision a supported 3.5.x library. TLS-free HTTP SDK configurations must remain independent of OpenSSL.

OpenSSL was selected for Apache-2.0 licensing (OpenSSL 3.x), active LTS maintenance, availability on native Linux/macOS/Windows toolchains, mature chain and SAN identity verification, nonblocking SSL/BIO operations, and lower integration risk than introducing and qualifying another backend. This rationale does not constitute cross-platform qualification. TLS policy remains TLS 1.2–1.3, peer verification enabled by default, SAN-only identity checking without CN fallback, system trust enabled by default, explicit trust required when system roots are disabled, explicit DNS SNI separated from the reference identity, entropy readiness checked through OpenSSL, and no client authentication on server contexts. RFC 8446, RFC 5246, RFC 9325, and RFC 9525 remain the reviewed normative/security references documented in Phase 3.

Proposed process for human approval: monitor OpenSSL 3.5 security advisories and upstream releases at least weekly; triage a relevant CVE within one business day; assess exploitability and supported configuration; update to the latest fixed 3.5 patch; rerun the complete Debug/Release/ASan/UBSan, TLS authentication/lifecycle, TSan, SDK relocation and HTTP-only isolation matrix; publish an internal advisory and remediation target based on severity; retain the prior verified source digest and test artifacts. A critical remotely exploitable issue should trigger immediate release-owner escalation and a release hold until a fixed build is qualified. This is a proposal, not an approved SLA or security response commitment.

## Test seam and implementation changes

The private `OpenSslDriver` gains test-build-only hooks behind `VIX_TLS_TEST_HOOKS`. CMake defines the macro privately on the experimental TLS library only when `VIX_BUILD_TLS_I0B_TESTS` is enabled; the private test executable receives the matching definition. Public headers, installed targets and production consumer usage requirements do not expose the hooks.

The seam can inject failures at TLS session/BIO/driver creation boundaries, return a selected fatal identity before an SSL entry, or script one WANT_READ/WANT_WRITE result for a selected engine operation. The scripted WANT path is explicitly simulated: it tests driver state and operation arbitration only. It does not claim an OpenSSL WANT result, transport I/O, ciphertext generation, wakeup, or backpressure. Existing real OpenSSL integration remains required. Tests added for the seam assert injected allocation identities, WANT_WRITE during read and its write conflict, WANT_READ during write with a concurrently admitted real read, real retries after scripted progress, and injected protocol-failure identity. These were compile-checked but not executed.

Code inspection found that `PrivateChannel` destruction called `request_channel_close`, cancelling active child operations even though those operations retain the shared state and transport lease. Destruction now releases the public/private handle only; explicit `close()` remains abortive. A cooperative regression starts an active read, destroys its channel handle, then expects a peer write to complete that read and preserve its borrowed buffer until completion. This test is compile-checked but not runtime-verified in this environment.

The driver-allocation failure path now maps a detected `std::nothrow` allocation failure to the existing `resource_limit` identity. Injected session and BIO initialization failures map to `backend_failure`. No public identity was added. OpenSSL allocation failures that do not expose a reliable resource-specific cause remain classified as backend failures; actual allocator failure injection is not available here.

Strict-warning compile-only checks passed for all five TLS implementation translation units and `private_driver_test.cpp` using GNU C++ 13.3.0 and `-Wall -Wextra -Wshadow -Wconversion -Wformat=2 -Wpedantic -Werror` against the locally installed OpenSSL headers. The installed OpenSSL is unsupported for release qualification; compile-only success does not replace a supported OpenSSL 3.5 runtime test.

## Lifecycle, cancellation, error identity, and memory

The added destruction regression covers one distinct lifecycle contract in both cooperative and background provider modes; it does not supply deterministic evidence for cancellation-vs-success, deadline-vs-success, close-vs-child completion, provider shutdown with active TLS operations, interrupted partial writes, simultaneous logical read/write, or shutdown cancellation/backpressure. Phase 3 evidence for existing cases remains as described in `http-tls-phase3-report.md`. No new completion-arbitration behavior is claimed. Both new provider-mode cases await execution against the supported backend.

No new stable error mapping is claimed beyond source inspection and compilation. Existing public identities remain: authentication and identity failures, protocol failure, peer truncation/closure, operation conflict, resource limit, closed channel, backend failure, invalid configuration, and preserved Network transport identities. The new deterministic hooks are not proof of OpenSSL error-stack mapping or native socket failure mapping. `transport_failure` remains an available identity not selected in place of more specific Network child failures, as recorded in Phase 3.

No Phase 3B process-memory workload could be run because the TLS library could not be configured against the supported OpenSSL version. The source-level fixed-capacity estimate from Phase 3 remains 192 KiB/channel idle (two 32 KiB driver arrays, two 32 KiB channel arrays and two 32 KiB BIO queues), potentially 256 KiB while a full-duplex read and write each retain another 32 KiB staging buffer. This excludes OpenSSL objects, allocator metadata, coroutine frames, shared configuration and HTTP exchange buffers. Phase 3B provides no new actual retained-allocation or peak-RSS measurements; channel-count scaling, churn retention, shared-context cost, and HTTP/HTTPS buffer memory remain unqualified.

## Validation results

All successful test runs below used Linux x86_64, GNU 13.3.0 and the repository's strict warnings. The HTTP-only configuration intentionally disabled TLS and OpenSSL.

| Configuration | Build | CTest | Outcome |
|---|---|---:|---|
| HTTP-only Debug | Passed | 37/37 | Passed with loopback socket permission. |
| HTTP-only Release | Passed | 37/37 | Passed with loopback socket permission. |
| HTTP-only ASan/UBSan (`VIX_ENABLE_SANITIZERS=ON`) | Passed | 37/37 | Passed with no reported sanitizer finding. |
| TLS Debug + I0B tests | Not configured | Not run | Blocked: system OpenSSL 3.0.13 is below required 3.5.9; upstream source download DNS failed. |
| TLS Release / ASan/UBSan | Not configured | Not run | Same dependency blocker. |
| TLS-focused TSan and repeated TLS/HTTPS lifecycle runs | Not built | Not run | Same dependency blocker. |
| TLS install/relocation consumer | Not configured | Not run | Same dependency blocker. |

The HTTP-only Debug/Release/ASan suites each include `vix_sdk_package_consumer_test`, `vix_http_p1_protocol_test`, `vix_http_public_api_test`, and `vix_http_private_exchange_test`, plus Standard, Concurrency, Files, Process and Network tests. The first sandboxed Debug loopback attempt failed before test assertions because socket creation was denied; the approved socket-enabled rerun passed 37/37. Release and ASan/UBSan passed 37/37 on their first socket-enabled runs. Thus the sandbox failure is not counted as an unexpected product test failure.

HTTP/OpenSSL isolation evidence: no OpenSSL entries appeared in the HTTP-only CMake cache; `ldd` on `vix_http_public_api_test` listed no SSL/crypto dependency; `nm -u` on `libvix_http_experimental.a` found no OpenSSL symbols. The package consumer test passed in each HTTP-only matrix. This does not test TLS package relocation.

Timing-sensitive repetition counts for Phase 3B are zero because the TLS executable could not be built. Prior Phase 3 repetitions (ten runs for the existing TLS/HTTP/HTTPS/lease/progress tests and five focused TSan runs) remain prior-phase evidence only and do not cover the new tests.

## Remaining requirements and precise blocker

The primary blocker is dependency provisioning: this isolated runtime has OpenSSL 3.0.13, while CMake correctly enforces `>=3.5.9, <3.6`; the official source host did not resolve. Do not lower the required version or substitute OpenSSL 3.0/1.1 for qualification. Once a verified 3.5.x source/build is made available, the following remain required:

- Execute the deterministic fault-injection and destruction tests against real OpenSSL; add corresponding background coverage for channel destruction.
- Add/execute deterministic cancellation, deadline, child-completion, close, provider-stop, partial-write, and shutdown races using existing Network operation capture hooks.
- Demonstrate real short native sends/receives, backpressure progression and wakeups, BIO capacity, buffered plaintext and pending ciphertext in both provider modes; clearly separate any scripted state-machine evidence.
- Run TLS authentication, closure/truncation, HTTP/HTTPS, installed/relocated consumer, and HTTP-only isolation suites under Debug, Release, ASan/UBSan; run focused TLS lifecycle TSan and repeated tests, recording individual cases and counts.
- Measure process baseline, context, idle/handshaking/active channel populations, HTTP/HTTPS buffers, and churn using allocator and process peak-RSS data with stated methodology.
- Complete dependency provisioning in CI/release builders and obtain formal human security/platform approval. Other native OS qualification remains Phase 6.

The baseline report's OpenSSL 3.5.9 archive provenance, SHA-256, and existing TLS policy remain applicable. No fallback, authentication bypass, alternate backend, mTLS, new protocol feature, platform broadening, publication, push, or tag change was made.

## Workspace protection

All repository edits were made in `/tmp/vix-phase1-aHWuG0vU/repo`; build outputs were under `/tmp`. No files in the original workspace `/home/softadastra/vixcpp/vix` were written or altered by this work. The only write outside `/tmp` was the explicitly requested new verified backup bundle in `/home/softadastra/vixcpp`; earlier backups were left intact.
