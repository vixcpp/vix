# HTTP/TLS Phase 3 — TLS security and lifecycle qualification

## Result and scope

Phase 3 implementation and Linux x86_64 qualification work was completed against baseline `f242be2e88a245732db1a55920d289d0af15c47b` on branch `integration/http-tls-release`. The implementation commit is `d27e43a02694417b6ffec2f6211f40be1a90be55` (`Qualify TLS security and lifecycle behavior`). The report is committed separately after that implementation commit. The branch was clean at the requested starting baseline. A verified bundle containing the Phase 2B baseline history is preserved at `/home/softadastra/vixcpp/vix-phase3-f242be2.bundle`; its SHA-256 is `0fc677e40b060ddf9b2bf87acc47ca0cbe55e32a701ba04d35a75b96a186f27e`. The previous backup was not overwritten.

The resulting code passes the Linux x86_64 Debug, Release, ASan/UBSan, TLS/HTTP, relocated SDK, and HTTP-only checks below. This report does **not** declare all TLS-I0 through TLS-I3 acceptance gates complete: second-OS qualification, owner approvals, injected backend failures, and parts of the exhaustive progress/cancellation matrix remain open. TLS remains experimental. No Phase 4 work was started.

## TLS-I0–I3 acceptance evidence matrix

| Gate | Evidence in this phase | Status |
|---|---|---|
| I0 backend evaluation and provenance | OpenSSL 3.5.9 source tarball built locally; official SHA-256 checked; CMake configure/build and runtime identify that version. Backend remains OpenSSL and no custom crypto was added. | Partial: no maintained-backend comparative procurement review or second native OS run. |
| I0 private TCP lease | Existing lease tests pass in Debug/Release/ASan and ten repeat runs. They exercise active-operation rejection, dormant-operation behavior, claim ownership, and provider shutdown paths. | Partial: no exhaustive deterministic stress/fault-injection of every simultaneous claim/start interleaving. |
| I0 nonblocking progress | Background and cooperative loopback TLS/HTTPS suites pass; cooperative no-poll behavior is covered by existing tests; TLS driver serializes session calls. | Partial: deterministic proof of both WANT_READ-during-write and WANT_WRITE-during-read, forced BIO exhaustion, and all native partial-progress/backpressure permutations is incomplete. |
| I0 cancellation, deadline, buffers, lifetime | TLS handshake/read/write/shutdown cancellation and timeout paths have regression coverage; repeat suites and ASan/UBSan pass. A TSan-discovered Network condition-variable lifetime race was fixed and the TLS lifecycle test passed five TSan repetitions. | Partial: no injected success-vs-cancel/deadline race at every child-I/O stage or exhaustive provider-shutdown race matrix. |
| I0 identity, entropy, roots | Deterministic fixture tests cover DNS/IP, trust failures, invalid time, purpose, CN-only, wildcards, SNI/reference identity separation, and missing/invalid trust setup. Configuration checks `RAND_status()`. | Linux evidence only; entropy/root behavior on other target platforms is unverified. |
| I1 authenticated client/server | Client verifies trusted DNS and IP SAN identity; chain/identity errors fail handshakes; pre-auth application I/O is rejected. Server key mismatch is rejected. Server does not request client certificates. | Linux behavior covered. mTLS is not enabled or claimed. Some backend and transport failure terminal paths lack injection tests. |
| I1 package and API | TLS/HTTPS installed and relocated consumers configure, link, and run through exported targets. | Experimental only; no stable SDK or cross-platform claim. |
| I2 lifecycle and operation state | Tests cover handshake, pre-handshake operation rejection, repeated handshake, zero-size I/O, concurrent read/write, duplicate read/write conflicts, shutdown conflicts, repeated close/shutdown, terminal states, cancellation, deadlines, and moved-from close. | Partial: exhaustive close-vs-completion/provider-shutdown interleavings and deterministic injected OpenSSL retry permutations remain open. |
| I2 closure and truncation | Raw TLS EOF and HTTP framing tests distinguish TLS truncation from complete HTTP message framing; valid close_notify and shutdown behavior are covered by existing lifecycle tests. | Partial: exhaustive malformed/truncated TLS record and shutdown cancellation/timeout race cases need further fault injection. |
| I3 security and packaging | OpenSSL minimum raised to 3.5.9; default policy, SAN identity rules, finite BIO buffers, package dependency requirements, relocation, and HTTP-only isolation checked. RFC 9112 §9.8 behavior has regression coverage. | Partial: no security/platform owner sign-off, vulnerability-response process approval, or all-target native qualification. |
| I3 platform matrix | Native Linux x86_64 Debug/Release/sanitizer and SDK consumers executed. | Linux x86_64 only. macOS, Windows, musl, Android, and WASI remain explicitly unqualified/pending. |

No criterion is marked complete merely because its source exists or compiled. The partial items above are release-gate limitations.

## Backend and security policy

The TLS backend remains OpenSSL. The project does not implement cryptographic algorithms. Configure-time dependency selection now accepts the maintained OpenSSL 3.5 LTS line only, with minimum patch 3.5.9 (`>=3.5.9, <3.6`), in the build and TLS/HTTPS package exports. OpenSSL 3.0.13 was present on the host but is outside this supported range; the package consumer tests now explicitly pass the selected OpenSSL root so that relocation validation cannot silently fall back to the host's older library. OpenSSL's current roadmap lists 3.5 as LTS through 8 April 2030; its 3.5.9 release notes identify 3.5.9 as a security patch release. Packagers must track and qualify later 3.5 patch updates rather than freezing the qualification artifact version. [OpenSSL roadmap](https://openssl-library.org/roadmap/), [OpenSSL 3.5 release notes](https://www.openssl-library.org/news/openssl-3.5-notes/).

Qualification used upstream OpenSSL 3.5.9 source from `https://www.openssl.org/source/openssl-3.5.9.tar.gz`, built and installed under `/tmp/vix-openssl-3.5.9`. The downloaded archive SHA-256 was verified as `603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a`. The artifact was a local test dependency, not vendored or committed. Deployments must use a vendor-maintained OpenSSL build, track its security advisories, apply security fixes promptly, and keep the package version floor aligned with the supported maintained branch. This exercise does not provide a Vix vulnerability-response SLA or OpenSSL support contract.

The configuration policy is:

- Protocol range defaults to TLS 1.2 through TLS 1.3. Other/reversed version ranges are rejected. RFC 8446 governs TLS 1.3 and updates TLS 1.2 requirements; TLS 1.0/1.1 are not enabled. Cipher policy explicitly selects ECDHE AEAD suites for TLS 1.2 and AES-GCM/ChaCha20-Poly1305 suites for TLS 1.3, sets OpenSSL security level 2, disables compression and renegotiation, and caps the advertised certificate list at 64 KiB.
- Client authentication is on by default (`SSL_VERIFY_PEER`). A DNS or IP reference identity is mandatory. DNS uses SAN-only matching with `X509_CHECK_FLAG_NEVER_CHECK_SUBJECT`; IP identities use IP SAN verification. Common Name fallback is forbidden. Partial-label wildcards are rejected; valid whole-leftmost-label wildcards are tested.
- SNI is a routing hint separate from identity verification. It defaults to the DNS reference identity, may be independently configured as a DNS name, and is not set for IP identities unless a DNS server name is explicitly provided. Tests exercise SNI differing from the authenticated reference identity.
- System trust roots are enabled by default. Disabling system trust without a configured CA file is rejected. Configured CA loading and system trust loading failures are explicit configuration failures. This release does not define a bundled root store or root-update service; host trust-store provenance and freshness remain deployment responsibilities.
- Server identity requires a certificate chain and matching private key. The server context does not enable client-certificate authentication; no mutual TLS feature is claimed.
- Configuration checks OpenSSL's entropy status and rejects unavailable entropy. This is a readiness check, not an independent entropy-source validation. Linux uses the OpenSSL/platform entropy provider; other platforms have not been qualified.

Normative/security review references: [RFC 8446](https://www.rfc-editor.org/rfc/rfc8446.html), [RFC 5246](https://www.rfc-editor.org/rfc/rfc5246.html), [RFC 9325](https://www.rfc-editor.org/rfc/rfc9325.html), and [RFC 9525](https://www.rfc-editor.org/rfc/rfc9525.html). RFC 8446 obsoletes RFC 5246 but specifies updated TLS 1.2 requirements; RFC 9325 supplies current BCP recommendations; RFC 9525 defines service identity using SAN-based identifiers.

## Authentication coverage

The deterministic OpenSSL fixture suite covers:

- Trusted DNS identity and trusted IP SAN identity.
- Untrusted chain, wrong DNS name, wrong IP address, expired leaf, not-yet-valid leaf, wrong issuer/invalid chain, and incorrect server-auth purpose.
- Certificate/private-key mismatch, CN-only identity rejection, valid wildcard identity, invalid partial wildcard, and wildcard that spans too many labels.
- Invalid CA material, system trust disabled without explicit roots, malformed DNS/IP/SNI values, and incompatible version ranges.
- Independent SNI and reference identity; TLS 1.2-only and TLS 1.3-only negotiation.
- No application request is accepted before successful authentication. The server test verifies no HTTP request arrives when clients reject the server certificate. The server does not request client authentication.

Authentication errors are terminal: failed handshake state closes the channel/transport, and later operations report terminal state. Fixture tests verify failure identity and absence of application plaintext on authentication failure.

## Defects reproduced and changes made

1. **CN fallback:** OpenSSL identity checking could otherwise consult subject CN. DNS verification now sets `X509_CHECK_FLAG_NEVER_CHECK_SUBJECT` and rejects partial wildcards. Added CN-only and wildcard edge fixtures.
2. **Configuration drift:** TLS package exports required any OpenSSL 3 version even after the implementation selected a later maintained 3.x line. Build and both canonical package templates now require OpenSSL 3.5.9. Relocation scripts pass the selected OpenSSL root to positive TLS/HTTPS consumer checks.
3. **HTTP complete-message EOF:** An HTTPS response with a complete `Content-Length` or terminal chunk could be parsed completely while a later TLS shutdown write reported `peer_closed`. HTTP now accepts `peer_truncated` or `network::peer_closed` only after the HTTP parser independently confirms a complete framed message. TLS itself continues to report missing `close_notify` as `peer_truncated`. Incomplete content, incomplete trailers, malformed framing, and close-delimited responses remain failures.
4. **Condition-variable lifetime race:** TSan reproduced a race in `ProviderCore::command_and_wait`: after setting `done`, the provider thread called `notify_one()` after releasing the mutex, allowing the waiting stack condition variable to be destroyed concurrently with notification. The notification now occurs while holding the rendezvous mutex, so the waiter cannot return/destroy it until notification has completed. The public Network API and scheduling model are unchanged. The TLS TSan test passed five repetitions after the fix.
5. **TSan-sensitive deadline test setup:** A 20 ms deadline could expire before instrumented background work reached the test's active-operation assertion. The test now uses a 500 ms deadline and explicitly confirms the TLS/transport operations are armed before observing timeout. The production deadline implementation is unchanged.

## Lifecycle, ownership, and state guarantees

The private Network lease remains private. Existing lease tests cover failed claims preserving TCP usability, successful exclusive claims, active-operation rejection, dormant-operation non-bypass, and provider shutdown ownership. The lease tests passed ten consecutive Debug repetitions. No public Network API redesign was made.

The TLS session is serialized through its private asynchronous gate; one logical read and one logical write may coexist, while a second read or second write returns `operation_conflict`. No OpenSSL session call is concurrent, and the gate is released across suspension. Handshake must succeed before application I/O. Repeated handshake and operations after terminal close/failure are rejected. Zero-length send/receive complete without creating protocol progress. Close is abortive; shutdown emits the TLS close alert and is rejected while conflicting active work makes orderly shutdown unsafe. Repeated close/shutdown and moved-from close paths are covered. Operations on a moved-from channel are documented as outside the supported precondition; destroy, assign, or close are permitted.

TLS parent operations retain channel state, child Network operations, and staging buffers until terminal child completion. Standard cancellation/deadline completion arbitration remains owned by Network. A cancellation/deadline after ambiguous partial TLS write or protocol progression terminates the channel; unsafe reuse is not allowed. Receive cancellation preserves buffered TLS state only along the existing tested path. Exactly-once terminal completion is exercised by operation observations and Standard completion semantics; exhaustive race permutations still need injected child completion control.

Public headers clarify the moved-from precondition. Existing asynchronous APIs borrow spans until terminal completion; callers must keep the span memory valid and unchanged for the operation lifetime. Shutdown/close do not release a child's borrowed span early. Provider shutdown remains in-use while children are active and retires the child operations before reporting completion.

## Progress and bounded resources

The driver uses two OpenSSL memory BIOs capped at 32 KiB each. Private channel state retains 32 KiB ciphertext and 32 KiB inbound staging arrays. The OpenSSL driver retains 32 KiB read and 32 KiB write arrays. This is 192 KiB of fixed byte-array/BIO capacity per channel (4 × 32 KiB staging/driver arrays plus 2 × 32 KiB BIO queues). One concurrent read and write can each have an additional 32 KiB coroutine staging array, so the inspected fixed-capacity footprint can reach 256 KiB per active full-duplex channel. These are actual declared capacities, not an RSS measurement. OpenSSL objects, certificate chains, allocator metadata, stack/coroutine frames, and process-wide caches add variable memory; total process memory is not claimed to be bounded by 256 KiB.

HTTP and HTTPS exchange tests transfer exact 64 KiB request and response bodies in background and cooperative provider paths. The HTTP parser/serializer retains Phase 2B's checked 128 KiB serialized/decoded budgets. Existing tests cover cooperative polling, operation conflicts, cancellation, deadlines, and transport lease handling. There is no deterministic driver hook yet that forces every WANT_READ/WANT_WRITE interleaving, BIO capacity exhaustion, every partial native write, or every backpressure/lost-wakeup schedule. Those I0/I2 criteria remain partial.

## Cancellation, deadlines, closure, and HTTP truncation

The TLS regression suite exercises cancellation and deadlines during handshake, receive, send, and shutdown in background/cooperative modes; active read/write and shutdown conflicts; cancellation after progress; and channel/provider lifecycle. Ten repeats each passed for TLS driver, HTTP, HTTPS, Network lease, and cooperative progress suites. Five TSan repetitions passed for the focused TLS lifecycle test.

TLS `peer_truncated` remains the outcome for TCP EOF without authenticated `close_notify`; `peer_closed` remains the clean peer alert. Errors from Network children retain applicable Network cancellation, timeout, and transport identities. Local abortive close does not claim graceful peer closure. Shutdown cancellation/timeout closes the channel if protocol state or alert delivery is uncertain. Full injected simultaneous success/cancel/deadline/close/provider-stop races are not yet enumerated, and are not claimed qualified.

For HTTP, [RFC 9112 §9.8](https://www.rfc-editor.org/rfc/rfc9112.html#section-9.8) permits a response to be complete if all declared `Content-Length` octets or the terminal chunk were received before the connection ends; a close-delimited response requires valid TLS closure when TLS is used. HTTP therefore upgrades a TLS truncation/transport-close outcome to HTTP success only if its parser has already established an independently complete `Content-Length` or chunked message. Tests cover complete Content-Length and chunked responses followed by raw TLS close, incomplete fixed-length bodies, incomplete chunks/trailers, malformed Transfer-Encoding plus Content-Length, and close-delimited responses. Incomplete/malformed HTTP is never successful. This does not change TLS Domain EOF identity or semantics.

## Error identity mapping

| Condition | Public TLS identity / behavior | Evidence status |
|---|---|---|
| Chain verification failure | `authentication_failed` | Tested with untrusted, invalid-chain, invalid-time, and wrong-purpose fixtures. |
| DNS/IP reference mismatch | `peer_identity_mismatch` | Tested separately for DNS and IP; CN-only is rejected. |
| OpenSSL protocol alert/record failure | `protocol_failure` where `SSL_ERROR_SSL` is classified as protocol failure | Basic protocol and malformed-peer paths covered; injected OpenSSL error matrix incomplete. |
| TCP EOF without close_notify | `peer_truncated` | Tested; HTTP framing exception does not rewrite TLS result. |
| Duplicate read/write or unsafe state conflict | `operation_conflict` | Tested. |
| Fixed buffer/certificate resource cap/allocation exhaustion | `resource_limit` where explicitly detected | Capacity limits covered; allocator failure injection not available. |
| Closed/terminal channel | `channel_closed` | Post-close and failed-auth terminal operations covered. |
| Authenticated peer close_notify | `peer_closed` | Covered by TLS closure behavior. |
| OpenSSL setup/internal backend failure | `backend_failure` | Mapping exists; deterministic backend fault injection incomplete. |
| Invalid version, identity, trust, certificate/key setup | `invalid_configuration` | Covered by malformed configuration and key mismatch cases. |
| Network child operation errors | Preserve applicable Network identity (`timed_out`, cancellation completion, transport/peer close) | Deadline/cancellation paths exercised; all native socket failures not injected. |

OpenSSL diagnostic strings remain supplemental; tests assert `ErrorIdentity`/completion status. The mapping is implemented in `OpenSslDriver.cpp`, `PrivateChannel.cpp`, and `TlsConfig.cpp`. `transport_failure` is available as a public identity but does not replace more specific Network child errors. A complete branch-by-branch mapping test, especially backend allocation and transport fault injection, remains open.

## Build, test, packaging, and dependency results

All builds used GNU C/C++ 13.3.0, Ninja, Linux x86_64, strict project warnings, and OpenSSL 3.5.9. Build invocations completed without compiler warnings.

| Configuration | Build | CTest | Result |
|---|---|---:|---|
| Debug | `/tmp/vix-phase3-debug` | 42/42 | Passed |
| Release | `/tmp/vix-phase3-release` | 42/42 | Passed |
| ASan/UBSan (`VIX_ENABLE_SANITIZERS=ON`) | `/tmp/vix-phase3-asan` | 42/42 | Passed; no sanitizer findings |
| HTTP-only Release, TLS/HTTPS disabled | `/tmp/vix-phase3-http-only` | 38/38 | Passed |

After the TSan race correction and final test adjustment, all three 42-test canonical suites were rebuilt and rerun. Timing-sensitive repeat run on Debug used `ctest --repeat until-fail:10` for five suites: TLS driver 10/10, HTTP exchange 10/10, HTTPS exchange 10/10, Network transport lease 10/10, cooperative progress 10/10. The focused TLS lifecycle ThreadSanitizer run passed 5/5 after the race fix. The first TSan run exposed the documented race; it did not produce an unresolved report after correction.

TLS and HTTP/HTTPS package consumer tests install, relocate, configure, link, and run downstream consumers. The HTTP-only suite also configures its consumer with `CMAKE_DISABLE_FIND_PACKAGE_OpenSSL=TRUE`. `ldd` on the built HTTP public API test shows no SSL/crypto dependency; `nm -u` found no OpenSSL symbols in `libvix_http_experimental.a`; the HTTP-only build cache contains no OpenSSL discovery.

## Remaining limitations and pending qualification

- Only Linux x86_64 glibc was built and run. macOS, Windows, Linux musl, Android, and WASI remain pending and unsupported by this evidence.
- TLS-I0 requires candidate comparison, a second native OS feasibility run, and human review; those have not occurred.
- No security/platform owner approval, vulnerability-response SLA, formal certification, FIPS claim, production trust-store lifecycle, or long-term OpenSSL support agreement is established here.
- No mTLS/client-auth policy or client-certificate acceptance behavior is implemented or claimed.
- Deterministic injection is still needed for all WANT_READ/WANT_WRITE directions, BIO exhaustion, partial native send/receive, backend allocation/fatal errors, and each concurrent cancel/deadline/close/provider-shutdown race.
- Aggregate process peak memory was not measured. Fixed-capacity memory arithmetic is documented above; OpenSSL and runtime allocations remain variable.
- The installed component is experimental and is not a stable API/release commitment.

The Phase 2B baseline report remains [http-tls-phase2b-report.md](http-tls-phase2b-report.md). This report records the additional Phase 3 implementation and evidence; unverified acceptance items remain open.

The original workspace at `/home/softadastra/vixcpp/vix` was not modified. All repository changes and build outputs were confined to `/tmp/vix-phase1-aHWuG0vU/repo` and `/tmp` build trees, except for the requested verified bundle written to `/home/softadastra/vixcpp/vix-phase3-f242be2.bundle`.
