# Vix 3 TLS and HTTP stable-completion engineering record

Status: local engineering review on canonical `next` at
`dfdd6ed726ebb9e2a61032699485c5230064bc11`. This record is internal;
it is not a stable-SDK announcement or native release qualification. The CLI
gitlink is `cdaa8978dce9bc7a0ffa41af99d24e2c22132fc6`; Engine is
`e0b711abe29dd711f2936a339ec1effac8609beb`.

## Current implementation and remaining gates

The current implementation is the authority. The older TLS/HTTP plans describe
proposed and sometimes superseded milestones. The final Phase 6 engineering
matrix at source `81317d5dd85ad3634c959e8d024ad40ba5f1976e` passed its
18 native jobs within the experimental subset; it did not authorize stable
target names. The current root still builds TLS, HTTP and HTTPS through
`VIX_BUILD_*_EXPERIMENTAL` options and exports the optional package components
`TLSExperimental`, `HTTPExperimental`, and `HTTPSTLSExperimental`.

| Gate | Current status | Remaining work before a stable claim |
| --- | --- | --- |
| TLS implementation and authentication | Implemented and locally exercised; prior native experimental qualification | Final human security/contract approval and final native campaign on the promoted source |
| HTTP parser and one-shot exchange | Implemented and locally exercised; prior native experimental qualification | Final supported-subset contract approval and final native campaign |
| HTTPS composition | Implemented with optional TLS dependency and no plaintext fallback | Decide server `send_response()` completion semantics; final native campaign |
| SDK package shape | Experimental build/install/export and relocated consumer tests pass | Introduce and qualify stable `TLS`, `HTTP`, `HTTPS` components/targets, preserving existing experimental consumers during transition; do not expose stable aliases prematurely |
| HTTP-only isolation | Existing relocated HTTP-only consumer does not require OpenSSL | Repeat on final stable package revision |
| Android/WASI | Cross-build/capability evidence only | Explicit unsupported or capability-specific contract; no runtime claim |

There was no demonstrated production defect in the inspected TLS/HTTP source
that justified weakening a protocol invariant or changing the public API in
this pass. No production source or package target was changed. Stable packaging
remains a real implementation task after the completion-policy decision.

## TLS invariant disposition

The invariant names below are from `domains/tls/TLS_CONTRACTS.md`. The main
implementation is `PrivateChannel.cpp` plus `OpenSslDriver.cpp`; Network owns
the transport lease and provider progression. The existing private driver,
Network transport-lease, cooperative-progress, public HTTPS, and installed
consumer tests are executable evidence, not a proof of all possible schedules.

| Invariant | Current enforcement | Remaining verification |
| --- | --- | --- |
| T-OWN, T-STALE | Network transport lease and starter revalidation; TLS takes an owned `TcpConnection` | Final target-native lease races |
| T-AUTH | OpenSSL peer verification plus DNS/IP reference identity, SNI separate from identity, plaintext gated on handshake | Human security review; final trust-store tests per platform |
| T-SERIAL | One channel driver coordinates backend entry | Final TSan and native logical send/receive runs |
| T-BUFFER, T-CAP | TLS-owned 32 KiB driver/BIO buffers, child-operation retention, explicit buffer-limit identities | Distinguish OpenSSL heap/RSS from Vix-owned bounds; final sanitizer runs |
| T-COMP, T-CANCEL | Network completion arbitration and conservative channel retirement after unsafe partial state | Final cancellation/deadline races on each provider |
| T-SEND | Complete plaintext span consumed and generated ciphertext accepted by Network before success | No peer-consumption guarantee; final backpressure runs |
| T-CLOSE | `close_notify` distinguished from raw EOF/truncation | Server HTTP completion policy decision below |
| T-PROGRESS, T-PORT | Network-owned background/cooperative progression; CMake rejects unsupported host/provider combinations | Final native matrix; Android/WASI runtime unsupported or unverified |

`TlsConfig.cpp` checks backend entropy, configured protocol interval, trust
roots, certificate chain and private-key match. `OpenSslDriver.cpp` applies
SAN-only DNS/IP verification and independent SNI. The accepted OpenSSL package
range is `>=3.5.9,<3.6`; this run used 3.5.9. This is a maintained-backend
policy, not evidence for arbitrary OpenSSL versions. The prior Phase 3/3B
records contain invalid/expired/untrusted/identity mismatch, TLS 1.2/1.3,
partial-record, cancellation, lifetime, memory and TSan characterization.
Those records are reused rather than replayed here.

Prior hosted run 61 is revision-specific experimental engineering evidence:

| Host | Recorded native result at `81317d5` |
| --- | --- |
| Linux x86_64 | Foundation and experimental jobs passed; local 46/46 Debug/Release/ASan at that source |
| Linux ARM64 glibc | 46/46 Debug, 46/46 Release, 21/21 interop, 3/3 HTTP-only isolation |
| Windows x86_64 MSVC | 39/39 Debug, 39/39 Release, 21/21 interop, 3/3 HTTP-only isolation |
| macOS ARM64 | 41/41 Debug, 41/41 Release, 21/21 interop, 3/3 HTTP-only isolation |
| macOS x86_64 | 41/41 Debug, 41/41 Release, 21/21 interop, 3/3 HTTP-only isolation |

This is not qualification of a future changed stable package revision.

## HTTP framing and HTTPS completion

`Http1.cpp` is shared by HTTP and HTTPS. Public `Limits` currently default to
64 KiB request/response bodies; 8 KiB start line, 32 KiB headers, 100 header
fields, 8 KiB trailers, 32 trailer fields and separate 128 KiB decoded and
serialized message ceilings. The one-shot exchange applies a 30-second
default deadline. The parser rejects ambiguous TE/CL, conflicting lengths,
invalid CRLF and unsupported tunnel/upgrade transitions. The existing
`http1_protocol_test` and exchange tests exercise no-body, HEAD, chunked,
fragmented, oversized, malformed and truncated cases. These are bounded
HTTP/1.1 semantics, not a general streaming client or web framework.

The HTTPS client in `PrivateTlsExchange.cpp` validates a fully framed response
before TLS shutdown. It accepts a completed independent HTTP frame after
`peer_truncated` or `peer_closed` during connection retirement, while incomplete
framing remains failure. The server in `HttpsApi.cpp` sends all response bytes,
then requires a successful bidirectional TLS shutdown before
`send_response()` succeeds. Consequently an independent curl client can
receive a valid 204 while the server reports a shutdown error. The TLS
Domain's authenticated shutdown identity is not globally suppressed. Changing
server success to mean only local response transmission is a material public
completion-contract choice. It requires owner approval and a distinct test
matrix for local send, TLS close, abrupt EOF, and incomplete HTTP framing.
Neither policy proves peer application receipt.

The separate historical curl-204 probe expects the server to report a strict
shutdown failure. On this host with `/usr/bin/curl` 8.5.0, that probe exited
with an assertion because the Vix server instead exited **0** with no shutdown
error. This is the known client-version-dependent closure difference; it is
not a failing production exchange. The exact failed probe capture is retained
under `.vix/tls-http-stable/`. The successful 21-case interoperability matrix
is separate from this exploratory assertion.

## Executed local verification on the baseline

Loopback tests cannot run correctly in the default socket-restricted sandbox:
the first attempt failed at listener creation. The permitted reruns below are
the valid execution evidence. GCC/G++: 13.3.0; OpenSSL: 3.5.9; system curl:
8.5.0 linked to OpenSSL 3.0.13. The first interop attempt selected an older
`/opt/lampp/bin/curl` without `--tls-max`; selecting `/usr/bin/curl` resolved
that tool mismatch without changing Vix code.

| Execution | Result |
| --- | --- |
| `ctest --test-dir .vix/builds/consolidated-debug --output-on-failure -j 4` | 46/46 passed; 35.73 s |
| `ctest --test-dir .vix/builds/consolidated-release --output-on-failure -j 4` | 46/46 passed; 34.29 s |
| Focused `-R 'vix_(tls\|http\|network)'` Debug/Release | 24/24 each passed, including installed/relocated consumers |
| Focused ASan/UBSan build of the same subset | 24/24 passed |
| Complete ASan/UBSan build after building all registered fixtures; `ASAN_OPTIONS=detect_leaks=1` | 75/75 passed; 44.07 s |
| Debug external interop, with `PATH=/usr/bin:/bin` | 21/21 passed: HTTP and HTTPS, fixed/chunked 64 KiB, HEAD/204, DNS/IP rejection and incomplete-response rejection |
| ASan/UBSan background-provider external interop, `ASAN_OPTIONS=detect_leaks=1` | 21/21 passed in this single run; the older process-exit OpenSSL leak observation is not declared root-cause resolved |
| Focused TSan lifecycle executable selection | 6/6 passed in 11.99 s |
| Existing partial TSan build-tree registration | Six built focused binaries passed; 16 registered tests were **not run** because their executables were absent; no full TSan claim |

Reproduce the external matrix with:

```sh
env PATH=/usr/bin:/bin python3 domains/http/tests/interop_test.py \
  --peer .vix/builds/consolidated-debug/http_build/tests/vix_http_interop_peer \
  --openssl .vix/dependencies/openssl-3.5.9/bin/openssl
```

The timed 21-case run recorded 0.63 s wall time, 0.38 s user CPU, 0.13 s
system CPU, and 21,736 KiB maximum reported RSS for the harness and its
waited children. This is a small loopback fixture result, not a per-exchange
latency or Internet throughput claim. Raw stdout/stderr and GNU time output
are retained in `.vix/tls-http-stable/`. The fixed TLS buffers do not bound
OpenSSL allocations or whole-process RSS.

The existing Debug TLS memory fixture completed in 3.57 s wall time. Its
reported live allocation was 819,408 bytes with shared contexts only;
100 authenticated idle client/server pairs reached 48,640,976 bytes, and
100 full-duplex backpressured pairs reached 74,870,592 bytes. After those
100 pairs were destroyed, the fixture reported 944,912 live bytes while
allocator arenas still held 57,999,360 bytes; GNU time reported 79,564 KiB
maximum RSS. These are fixture observations, not hard OpenSSL or process
limits. The raw stage-by-stage allocation/RSS log is retained alongside
`tls-memory.time`.

## API and SDK preparation

Public TLS headers: `Errors.hpp`, `TlsConfig.hpp`, `TlsChannel.hpp`.
Public HTTP header: `Http.hpp`. Optional HTTPS header: `Https.hpp`.
The HTTP-only target links Network and Standard; HTTPS composes the HTTP and
TLS targets. `VixCanonicalConfig.cmake.in` discovers OpenSSL only for the
explicit TLS or HTTPS experimental components. The stable naming candidate
is `TLS`, `HTTP`, `HTTPS`, matching the Domain names; it should be implemented
as capability-specific components with installed and relocated consumers,
not as a rename of existing experimental labels. The current public message
and ownership types remain the smallest supported one-shot API; no new
streaming, pooling, retries, redirects, upgrades or framework layer is
proposed.

## Remaining promotion conditions

1. Owner decision on HTTPS server completion after a complete response but
   failed reciprocal TLS close. Keep TLS `peer_truncated` distinct in either
   policy.
2. Implement stable build/install/export component names and package tests
   after that decision, including HTTP-only OpenSSL isolation and relocated
   SDK consumers.
3. Complete explicit security review on the final source and supported
   OpenSSL patch release, then run the final native Debug/Release/sanitizer,
   interoperability and SDK matrix on Linux x86_64/ARM64, macOS x86_64/ARM64
   and Windows x86_64. The previous experimental matrix does not qualify a
   changed stable package revision.
4. Record platform-specific trust, entropy and closure behavior; retain
   Android/WASI capability limitations. Historical Network phase2d stalls
   and the earlier standalone background-provider OpenSSL LeakSanitizer
   observation remain separate release qualification concerns. One clean
   instrumented interop run here does not establish their root causes.

TLS and HTTP are intended to reach stable Vix 3 scope. The current code and
local evidence support continuing that promotion work; they do not justify
labeling the present experimental exports as stable or declaring Vix 3
release-ready.
