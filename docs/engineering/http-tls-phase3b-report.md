# HTTP/TLS Phase 3B engineering report

## Authoritative status

Phase 3B is **not yet qualified for stable TLS promotion**. Linux x86_64 Debug, Release, ASan/UBSan, and focused TSan evidence is recorded below. The controlled memory harness currently measures created, unauthenticated channels; authenticated idle and active full-duplex channel populations remain unmeasured. Some requested deterministic TLS child-completion and interrupted-write races remain uncovered. Human security approval and a second native OS are separate release gates. No Phase 4 work or stable target promotion occurred.

The accepted recovery baseline is `ac86322d6a5655d639b01b69ac18233bc21f56ba` on `integration/http-tls-release`; the final correction implementation commit is `9871dc772498fa01c9ed461afc127a096428dc82`. Earlier Phase 3B implementation/report history includes `3afe253bad42e81edaec8dd1554a23c012fad936` and `dbaf7194b8e1dbc38aa37ee58c7f50d4192df627`. The exact final report commit and bundle digest are supplied with the engineering handoff because a commit cannot contain its own hash. The work was performed only in `/home/softadastra/vixcpp/vix-http-tls-integration`. The original `/home/softadastra/vixcpp/vix` was not modified.

## Dependency and security policy

The only TLS backend is OpenSSL 3.5.9 at `/home/softadastra/vixcpp/dependencies/openssl-3.5.9`; the supported CMake range remains `>=3.5.9,<3.6`. The source archive at `/home/softadastra/vixcpp/dependencies/sources/openssl-3.5.9.tar.gz` matches upstream SHA-256 `603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a`. No authentication bypass, custom cryptography, mTLS feature, or new public API was introduced. Phase 3's chain, SAN-only identity, TLS 1.2/1.3, SNI, trust-root, entropy, and closure policy remains applicable; see `http-tls-phase3-report.md`. The historical OpenSSL 3.0.13 discovery and DNS blocker from the first Phase 3B attempt are resolved and are not current limitations.

## Reproduced defects and corrections

1. The private TLS scripted-WANT test assumed one 11-byte bounded-pipe transfer completed a read. It now pumps partial ciphertext until completion. Real OpenSSL is still used for the retry.
2. A provider shutdown test asserted retirement before observing resource release. It now waits for the private active-resource count in both provider modes.
3. TSan reproduced a race between deadline-token registration and reactor cleanup. An atomic token alone removed the data race but could leave a registered timer when completion or the callback preceded token publication. `OperationRecord::observe_deadline` now reserves a sentinel before registration, checks terminal phase, and invalidates a token returned after the reservation was cleared. Cleanup atomically claims a published token once. The deterministic completed-before-registration regression checks that no live deadline remains.
4. TSan reproduced two races in `transport_lease_test.cpp`: the test task signaled `ResumeObservation::finished` and then accessed its condition variable while the owner could destroy it; the owner could also destroy the coroutine while final-suspend code was still running. The final awaiter now completes all observation access before publishing final-suspend state, and the task owner waits for that state before frame destruction. Explicit abandonment still destroys a suspended frame only after the existing resume-ticket arbitration has excluded concurrent resume. Focused TSan reruns passed after the correction.

The existing private TLS hooks script creation-stage failures, fatal backend results, WANT_READ during write, and WANT_WRITE during read. Scripted results establish state-machine handling, not that OpenSSL itself generated those outcomes. The private Network seam caps native sends at 7 bytes and receives at 5 bytes; the TLS driver suite exercises real OpenSSL progression with those caps in background and cooperative modes. Test-only definitions stay out of public headers and installed consumer usage requirements.

### Individual regression coverage

`private_driver_test.cpp` executes creation-stage failure identities, backend fatal identity, scripted opposite-direction WANT retries, bounded memory BIO handshake, active-child survival after channel-handle destruction in both provider modes, capped native I/O in both modes, full-duplex logical read/write, graceful shutdown, raw EOF truncation, shutdown cancellation and timeout, TLS 1.2 and 1.3 authentication, DNS/IP SAN success and mismatch, untrusted and invalid chains, expired/not-yet-valid certificates, wrong purpose, CN-only rejection, valid/invalid wildcard identities, unsupported trust settings, and certificate/key mismatch. `transport_lease_test.cpp` executes failed and successful claims, dormant/active operation arbitration, provider shutdown and lease retirement, cancellation/deadline slot retention, abandonment ticket arbitration, background and cooperative completion, and the new terminal-before-deadline-registration case. `private_tls_exchange_test.cpp` runs 35 named HTTPS scenarios covering response framing, truncation, cancellation/deadline, closure, and provider retirement. These are executable case groups, not 35 separate CTest registrations.

## TLS-I0–I3 evidence matrix

| Gate and required invariant | Evidence and reference | Result | Remaining limitation |
|---|---|---|---|
| I0 supported backend and secure configuration | OpenSSL archive digest; CMake detects 3.5.9; Phase 3 fixture tests in `private_driver_test.cpp` | Evidenced on Linux x86_64 | Human security review remains external. |
| I0 exclusive transport lease and child retirement | `transport_lease_test.cpp`, `private_driver_test.cpp`; Debug/Release/ASan and focused TSan | Passing exercised cases | Provider-stop versus all TLS child completion outcomes lacks deterministic coverage. |
| I0 nonblocking progress and bounded buffers | Real short native I/O in both modes; bounded BIO test; scripted WANT direction tests | Passing exercised cases | Not every backend WANT direction is naturally forced by real traffic. |
| I0 cancellation/deadline exactly-once completion | `phase1_test.cpp`, `phase2a_test.cpp`, `transport_lease_test.cpp`; new deadline registration case; focused TSan | Passing exercised cases | Callback-during-publication and all TLS child-result orderings are not deterministically forced. |
| I1 certificate authentication, reference identity, TLS versions | Phase 3 fixture cases in `private_driver_test.cpp` run in canonical suites | Passing exercised cases | No other native OS claimed. |
| I1 package relocation | TLS, HTTP and HTTPS installed/relocated CTest consumers | Passing in canonical suites | Release publication remains disabled. |
| I2 handshake, I/O, destruction, shutdown and truncation | `private_driver_test.cpp`, `private_tls_exchange_test.cpp`; both provider modes; real OpenSSL and simulated fault paths labeled above | Passing exercised cases | Interrupted partial write, close/child completion, and shutdown/backpressure arbitration need further deterministic cases. |
| I3 HTTP-only isolation | HTTP-only Debug 38/38; cache had no OpenSSL entry; `ldd` on HTTP API test and `nm -u` on HTTP library showed no SSL/crypto references | Passing | The 38th test is the HTTP relocation consumer; prior 37-test Phase 3B config disabled its install option. |
| I3 Linux engineering and release gates | This report, canonical/TSan results, memory data below | Open | Staged memory and lifecycle cases above; formal human approval and second native OS remain pending. |

## Controlled memory evidence

`memory_qualification.cpp` is a Linux-only private harness. It creates one shared OpenSSL client/server context pair, then populations of 1, 10, and 100 **individual created, unattached, unauthenticated TLS channels**, destroys each population, and churns 1,000 additional channel instances. It reads glibc `mallinfo2` live allocation and arena bytes, `/proc/self/statm` current RSS, and `getrusage` peak RSS. A separate `/usr/bin/time` run cross-checked maximum RSS at about 25.9 MiB. The harness reports both before and after `malloc_trim(0)` so allocator retention is visible; trimming is measurement-only.

| Stage | Live allocator bytes | Current RSS KiB | Retained arena bytes |
|---|---:|---:|---:|
| Process baseline | 74,400 | 5,752 | 135,168 |
| Shared contexts | 818,512 | 10,240 | 958,464 |
| 1 channel | 1,031,104 | 10,800 | 1,105,920 |
| 10 channels | 2,956,704 | 12,168 | 2,957,312 |
| 100 channels | 22,216,816 | 25,936 | 22,351,872 |
| After 100 destroyed, before trim | 826,048 | 25,944 | 22,351,872 |
| After 1,000 churn cycles, before trim | 824,432 | 10,828 | 2,109,440 |

The source-level fixed TLS buffer capacity remains 192 KiB per channel, potentially 256 KiB with simultaneous read/write staging. Measured live allocation scales by about 212 KiB per created channel, consistent with the fixed buffers plus backend/allocator overhead. Live bytes return close to context baseline after destruction and churn; retained arena/RSS is allocator behavior and is not identified as a leak. The harness does **not** measure authenticated idle or active full-duplex channel populations, HTTP/HTTPS exchange buffers in isolation, or per-channel peak under backpressure. The sequential HTTPS exchange executable measured 12,820 KiB whole-process peak RSS in the prior recovery run; this is not a per-exchange allocation estimate.

## Validation record

The final source revision uses GNU C++ 13.3.0, strict warning flags including `-Werror`, Linux x86_64, and the installed OpenSSL 3.5.9. Counts below must be read alongside the explicit uncovered cases above.

| Configuration | Canonical CTest | Other evidence |
|---|---:|---|
| Debug | 43/43 | TLS/HTTPS and all installed/relocated consumers included. |
| Release | 43/43 | TLS/HTTPS and all installed/relocated consumers included. |
| ASan/UBSan | 43/43 | No ASan or UBSan finding reported. |
| Focused TSan | 5/5 | Network phase 2A/2B, transport lease, cooperative progress, and TLS driver passed; no suppression was used. |
| HTTP-only Debug | 38/38 on final source | No OpenSSL cache, linkage, or undefined symbols; relocated HTTP package consumer passed. |

The final source revision passed **ten consecutive runs each** of transport lease, cooperative progress, TLS private driver, HTTP private exchange, HTTPS public API, and HTTPS private exchange: 60 executions total, 149.61 seconds, no timeout or unexpected failure. The focused TSan set passed five consecutive runs each (25 executions, 31.80 seconds) with no reported finding. No compiler warning, timeout, or sanitizer finding was reported in final runs. Earlier TSan findings are preserved above with their corrections; only corrected runs are clean evidence.

## Remaining release requirements

Finish the uncovered deterministic lifecycle cases and authenticated/active memory stages before claiming Linux Phase 3B qualification. Formal security/platform approval and second-native-OS qualification remain separate later gates. No commit was pushed, tag changed, or stable target enabled.
