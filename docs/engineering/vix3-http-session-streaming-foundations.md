# Vix 3 HTTP session and streaming foundations

Internal engineering record. Baseline: `8236c73b6fd2e14d6034824bd9ecb1eaf6deed9d` on `next`. This is local Linux execution evidence and an implementation experiment, not a public API freeze or stable release qualification. The preceding completion and SDK record is `vix3-tls-http-production-capability.md`. Raw fixtures, exact outputs, and `/usr/bin/time` and Valgrind samples are in ignored `.vix/http-session-research/`.

## Implementation status and contract boundary

The production private `Http1Parser` now accepts explicitly enlarged aggregate serialized, decoded, and chunk-metadata budgets. Its default budgets remain 128 KiB serialized/decoded and 64 KiB chunk metadata, while individual start-line, header, trailer, and chunk-line limits and the 128 KiB maximum staging buffer remain capped. The caller must choose larger total budgets deliberately. The production protocol regression proves a 200,000-byte fixed body can be consumed through a 4 KiB output span without growing retained parser input beyond 64 KiB; the default parser still rejects that body. This is a protocol capability, not a public streaming API.

A private C++ transport-level session fixture uses the actual Vix Network provider, TCP connection, TLS channel, production parser and serializers. It owns one transport per session, processes requests serially, preserves staged bytes across `reset_message()`, and supports fixed and chunked bodies through 4 KiB input/output buffers and 16 KiB send blocks. It completed two already-pipelined GET requests before a 100 MiB POST and response on the same TCP or authenticated TLS connection. The fixture has no routing, scheduler, or second parser. It is synchronous at its top level (`network::run`) and is **not** an approved asynchronous production session implementation. Public `ServerSession`, `HttpsServerSession`, `exchange()`, and `https_exchange()` remain one-shot. Consequently persistent public sessions and streaming are still implementation gates; this record does not claim they are complete.

The fixture drains each entire request body before parsing the next request. It rejects non-HTTP/1.1 requests and observes a `Connection: close` request token. It does not implement the full proposed HTTP/1.0 or persistent-client policy. After parser failure or incomplete body it retires the connection and never treats subsequent bytes as a new message. Production ownership review must specify how a caller abandons an unread body and how a connection operation becomes terminal after cancellation, deadline, EOF, or TLS failure.

Proposed minimum API shape for owner review: one owned HTTP or HTTPS connection session, serial request/response operation admission, explicit head completion, caller-owned spans for body read/write, explicit framing and finite aggregate policy, and close/retire semantics. A completed body or explicit safe drain is required before reuse. The session must hold the existing Network transport lease or TLS channel and use their cancellation/deadline and provider-progression contracts. Its public signatures, lifetime rules, and default header/body/idle/write deadlines are **not frozen**. Existing buffered one-shot calls retain their current limits and behavior.

## Correctness and security execution

`transport_probe.py` used an independent Python socket/`ssl` client. It sent both GET heads before reading the first response, then streamed exactly 104,857,600 bytes in each direction. The client checked the complete response count and SHA-256 `85a38859acdd54fd3381d9f1e0d4c8ad8158f2c66c0a496d1756585056ebed76`; the Vix server independently checked the request count and FNV-1a `5db029fd007b7ea5`. All HTTP/HTTPS × fixed/chunked cases passed. A 100 ms pause before response reading forced individual Vix send operations to wait up to 72.6–89.4 ms. This is observed socket backpressure, not an enforced overall memory cap.

After two valid requests, all five malformed third-message cases were rejected for both HTTP and HTTPS: Transfer-Encoding plus Content-Length, conflicting Content-Length, overflowing Content-Length, malformed chunk delimiter, and partial final body/EOF. Raw captures show 10/10 rejection cases and server exit status 3. These cases demonstrate terminal connection behavior in the fixture, not a complete smuggling corpus. The private fixture uses explicit 100 MiB total budgets with 64 KiB parser staging; data is not accumulated in an application message object. GNU time reported peak server RSS of 5,840 KiB for HTTP fixed and 10,268 KiB for HTTPS fixed. RSS includes Network, TLS/OpenSSL, C++ runtime, and process overhead and is not a hard bound.

| Transport and framing | 100 MiB upload | 100 MiB download | Peak server RSS |
| --- | ---: | ---: | ---: |
| HTTP fixed | 1.273 s | 0.856 s | 5,840 KiB |
| HTTP chunked | 0.962 s | 0.811 s | 5,772 KiB |
| HTTPS fixed | 0.527 s | 0.429 s | 10,268 KiB |
| HTTPS chunked | 0.556 s | 0.897 s | 10,252 KiB |

These are single local-loopback samples with a Python producer/consumer and include client-side hashing and scheduling effects. The apparent HTTPS advantage in some samples is not evidence that TLS is intrinsically faster than TCP.

`raw_tcp_probe.py` exercised the public Network transport without HTTP: 100 MiB sent and 100 MiB returned, both independently SHA-256 checked, with 0.342 s upload and 0.400 s download on local loopback. Server peak RSS was 5,916 KiB. This is a raw transport reference, not an HTTP capacity measurement.

Still unverified: cancellation and deadline behavior *inside* a public streaming session, connection retirement after unread bodies through a proposed API, complete HTTP/1.0 reuse policy, cooperative-provider streaming, deterministic failure during local TLS alert generation/transmission, early peer disconnect during a larger HTTPS response, and cancellation/deadline during HTTPS retirement. The accepted one-shot HTTPS response-completion policy and strict public `TlsChannel::shutdown()` contract are unchanged.

## Release-mode server performance

Hardware and software: Intel Core i7-8650U, 8 logical CPUs; Linux x86_64; GCC 13.3.0, `-O3 -DNDEBUG`, OpenSSL 3.5.9. Client and server run on the same host; the Python load generator validates every status and 2-byte body. The server uses actual Network/TLS and HTTP parser/serializer paths, one background provider, and one fixture thread per accepted connection. The small-response fixture initially sent the header and body in separate TCP sends and observed about 41 ms request latency, consistent with a Nagle/delayed-ACK interaction. Sending the same validated header and body in one operation removed that fixture bottleneck. No protocol check was bypassed.

| Workload | Successful requests | Errors | Elapsed | Responses/s | p50 / p95 / p99 / p99.9, µs |
| --- | ---: | ---: | ---: | ---: | --- |
| HTTP connection per request | 1,000 | 0 | 0.193 s | 5,179 | 182 / 251 / 334 / 570 |
| HTTPS connection per request | 1,000 | 0 | 2.582 s | 387 | 2,466 / 3,540 / 4,135 / 4,574 |
| HTTP persistent, one connection | 100,000 | 0 | 7.411 s | 13,494 | 70 / 94 / 131 / 239 |
| HTTPS persistent, one connection | 100,000 | 0 | 9.663 s | 10,349 | 91 / 129 / 171 / 275 |
| HTTP persistent, four clients | 40,000 | 0 | 1.852 s | 21,597 | 165 / 290 / 478 / 1,658 |
| HTTPS persistent, four clients | 40,000 | 0 | 4.104 s | 9,747 | 381 / 630 / 957 / 2,720 |

The connection-per-request cases use the same Vix Network, TLS, HTTP parser and serializer fixture, but abortively close the TLS channel after the small response rather than performing the accepted one-shot HTTPS local-alert completion policy. They are therefore transport cost references, not exact public one-shot server API timings. The 100,000-request runs lasted about 7–10 seconds and are short sustained samples, not an hours-long stability claim. The four-client HTTPS result was lower than a separate two-core run; host scheduling and generator costs were not isolated. An initial 16-client probe completed 16,000/16,000 HTTP requests but its HTTPS half did not finish within more than two minutes and was interrupted. An instrumented rerun with explicit port-read and per-client progress timeouts completed 16,000/16,000 for each protocol at 17,988 HTTP and 11,898 HTTPS responses/s. No cause for the first stall was established. It remains an unresolved observation, and a single successful rerun does not establish overload stability.

The four-client, 100-request-per-client low-activity test inserted 100 ms idle intervals after every verified response and completed 400/400 for each protocol over about 10 seconds. Server CPU usage from GNU time was 0.04 s user + 0.05 s system for HTTP and 0.18 s user + 0.14 s system for HTTPS; peak RSS was 5,944 and 11,052 KiB. This is a small idle-connection sample, not a large idle fleet or long-duration leak test.

## Affordable-hardware experiment

The constrained runs used `taskset` CPU affinity and `ulimit -v` address-space limits. The 512 MiB and 1 GiB limits are **virtual address-space** ceilings, not cgroup RSS or physical-memory budgets; CPU affinity is not a CPU quota. Four clients each issued 10,000 verified requests, with zero reported client errors:

| Profile | HTTP responses/s | HTTPS responses/s |
| --- | ---: | ---: |
| One logical CPU, 512 MiB address-space cap | 5,322 | 3,430 |
| Two logical CPUs, 1 GiB address-space cap | 17,422 | 10,856 |
| Unrestricted workstation | 21,597 | 9,747 |

The two-core HTTPS rate exceeding the unrestricted sample reflects uncontrolled local variation; do not infer scaling from these single runs. The 100 MiB HTTP/HTTPS fixed/chunked transfer and malformed-third-message matrix also passed under both constrained profiles. The fixture uses one thread per client, so the current design is not an affordable-hardware production concurrency model. True cgroup-enforced CPU and memory profiles, overload recovery, and long-duration stability remain necessary.

## Allocation and resource evidence

Valgrind Memcheck measured the Vix **server process** at 1,000 and 2,000 requests on one persistent connection. Differences yield approximately 55.55 allocations and 7,613 cumulative allocated bytes per HTTP request, and 102.23 allocations and 79,538 bytes per HTTPS request. All four runs reported zero Valgrind memory errors. These are cumulative allocations, not live-memory growth; the TLS figure includes OpenSSL. Massif peak heap was about 149 KiB for HTTP and 1.047 MiB for HTTPS in 1,000-request runs. The HTTP peak includes the 64 KiB parser staging allocation. The 40,000-request four-client server samples reported maximum RSS of 5,988 KiB HTTP and 11,068 KiB HTTPS, and 218,849 versus 253,693 voluntary context switches respectively. Those context switches include fixture threads and Network progression and do not isolate lock contention. A complete memory-copy count and allocation-site flame graph remain open; no speculative optimization is justified by these totals alone.

Resource distinctions: parser staging is capped by its configured limit; individual header/trailer syntax caps remain; explicit aggregate message budgets bound processing, not wall time; the application supplies body spans; TLS/OpenSSL and OS socket memory are not included in parser limits. The 100 MiB fixture allocated no 100 MiB application body. A production session needs explicit cumulative per-session and concurrency budgets and slow-client deadline policy before exposure.

## Verification and reproduction

After the parser change, the focused Debug and Release Network/TLS/HTTP CTest suites each passed 24/24 serially in a loopback-permitted environment. ASan/UBSan with `ASAN_OPTIONS=detect_leaks=1` passed the same 24/24 tests. After rebuilding the HTTP libraries in all three configurations, the two public HTTP/HTTPS API tests passed again in each. Targeted TSan passed 5/5 tests: Network transport lease, cooperative progression, HTTP protocol, public HTTP, and public HTTPS. The first sandboxed Debug attempt failed because socket binding was disallowed; it is not counted as a product failure or pass. The transport fixtures and benchmarks were run with the same loopback permission. Rust framework dependencies were unavailable locally; no crates were fetched, and no Rust comparison result is claimed. The earlier one-shot numbers are in the preceding record and have a different connection model.

Rebuild the private server from the canonical root with:

```sh
c++ -std=c++20 -O3 -DNDEBUG -Wall -Wextra -Werror \
  -I domains/http/src -I standard/include -I domains/network/include -I domains/tls/include \
  .vix/http-session-research/server_probe.cpp domains/http/src/Http1.cpp \
  .vix/builds/consolidated-release/libvix_tls_experimental.a \
  .vix/builds/consolidated-release/network_build/libvix_network.a \
  .vix/builds/consolidated-release/concurrency_build/libvix_concurrency.a \
  -L .vix/dependencies/openssl-3.5.9/lib64 -lssl -lcrypto -pthread \
  -o .vix/http-session-research/server_probe
python3 .vix/http-session-research/raw_tcp_probe.py
python3 .vix/http-session-research/transport_probe.py
VIX_BENCH_REQUESTS=1000 python3 .vix/http-session-research/one_shot_bench.py
VIX_BENCH_REQUESTS=100000 VIX_BENCH_CLIENTS=1 python3 .vix/http-session-research/small_bench.py
VIX_BENCH_REQUESTS=10000 VIX_BENCH_CLIENTS=4 python3 .vix/http-session-research/small_bench.py
```

The scripts require local loopback access and the provisioned OpenSSL fixture used by the existing HTTP interoperability tests. Raw `.stdout`, `.stderr`, `.time`, Memcheck and Massif files are retained privately. No network service outside loopback was contacted.

## Release and public-contract gates

1. Turn the transport experiment into reviewed operation-driven production HTTP and HTTPS sessions. Define ownership, serial admission, lifetime of caller spans, response ordering, explicit body completion/drain, and terminal invalidation. Retain one-shot convenience calls.
2. Complete deterministic TLS alert/retirement failure fixtures and cancellation/deadline tests for streaming and persistent reuse. Preserve strict `TlsChannel::shutdown()` behavior and the accepted one-shot HTTPS completion policy.
3. Diagnose the non-reproduced 16-client HTTPS stall, establish true enforced CPU/memory profiles, sustained stability and overload recovery, and attribute allocation/copy/synchronization costs with profiling.
4. Agree on HTTP/1.0, `Connection`, idle/header/body/write deadline and total processing policies before freezing public signatures. No connection reuse after malformed framing, incomplete/unread body, or unsafe TLS state.
5. Run native Linux ARM64, macOS and Windows qualification after the API is approved. Existing SDK aliases are opt-in preparation only. No stable TLS/HTTP release claim follows from these Linux fixtures.

Rix can use these future protocol capabilities without Vix acquiring routing or framework responsibilities. No Rix implementation, public HTTP streaming API, Rust comparison, push, hosted CI, or release publication occurred in this task.

## Rix Server Core campaign addendum — persistent sessions (2026-12-11)

The earlier sections are the historical research baseline. The current `next`
candidate adds `http::PersistentServerSession`, `accept_persistent`, and
`https_handshake_persistent` while retaining the one-exchange APIs. HTTP and
HTTPS use one shared persistent parser/response driver and their existing
Network lease and TLS channel respectively. The parser preserves staged bytes
between exchanges; responses are serial, so pipelined requests cannot receive
out-of-order responses. The caller can cap reuse with
`send_response(..., close_after_response=true)`. HTTP/1.1 is required;
unsupported upgrades and CONNECT tunnels close the session. Malformed or
incomplete messages, cancellation, transport failure, and failed sends also
retire it. Buffered bodies retain the existing 64 KiB public limit. An
optional idle deadline applies only until the first byte of the next request;
the ordinary operation deadline bounds the full request. The one-exchange
APIs and their deadlines remain unchanged.

The initial candidate exposed a Network listener lock inversion: starting an
accept on an application thread held `TcpListenerState::mutex_` while waiting
for descriptor registration on the provider thread, which could already be
inside a readiness callback waiting for that mutex. GDB captured both waits.
Descriptor registration now runs without the listener lock, and a generation
check retires a registration that races with terminal accept completion.
A focused Network accept loop and the Rix oversized-request recovery stress
cover this sequence. The original GDB and stress outputs remain in `/tmp` and
are not a release artifact.

Release Vix CTest passed 75/75, Debug passed 73/73, and ASan/UBSan passed
73/73. Isolated Rix Release and fully instrumented TSan integration each
passed 45 observations; the TSan contract test also passed. An 80-run focused
Rix recovery stress completed without a stuck accept. These runs used an
isolated candidate SDK; the later installed SDK verification is recorded below.
Streaming was completed in the following milestone.

## Rix Server Core campaign addendum — public streaming candidate

The persistent session now also offers a serial streaming alternative:
`receive_request_head`, `read_request_body`, `begin_response`,
`write_response_body`, and `finish_response`. The existing canonical
`Http1Parser`, response-head serializer and chunk serializer own framing.
A caller-supplied read span receives decoded bytes; writes snapshot at most
16 KiB. A completed request body is required before a response begins, and
a fixed-length response must transmit exactly its declared length before
`finish_response` succeeds. An incomplete response retires the transport.
The same session implementation drives HTTP and authenticated HTTPS. It does
not add another parser, transport, event loop or scheduler. Buffered APIs
retain their 64 KiB body ceiling. An explicit larger `Limits` value permits
streaming larger bodies while parser staging remains capped at 128 KiB.

Rix's isolated candidate exercised 200 KiB fixed and chunked transfers and
same-connection reuse over both HTTP and HTTPS. Its Release and consistently
instrumented TSan workflows passed 59 observations each, including send
backpressure leading to a finite deadline, capacity recovery, malformed
framing and subsequent healthy exchanges. The Vix Release suite passed
75/75, Debug 73/73 and ASan/UBSan 73/73 after streaming changes. A direct
Vix public API fixture transmitted and verified a 200 KiB request and
response through 4 KiB spans; oversize response-head preparation was rejected
without consuming the session. The Rix candidate resource workflow completed
three 16 MiB upload samples per protocol without a whole-body server buffer.
This is Linux local qualification, not a public HTTP API freeze or universal
thread-safety proof. The subsequent installed SDK qualification appears below.

Unqualified: production use of `Expect: 100-continue`, HTTP/1.0 persistence,
upgrade/tunnel semantics, outgoing trailers, broader malformed-message fuzzing,
platform coverage outside Linux x86-64, and behavior under arbitrary
application-owned allocations. Unsupported expectations, upgrades and
successful CONNECT tunnels close a persistent session instead of allowing
ambiguous reuse. The established one-shot APIs remain available.

## Installed Server Core qualification (2026-12-11)

The committed implementation root `8a39632` was built as an optimized Release
CLI and complete eight-component SDK in the versioned user-local prefix
`dev-stage-8a39632`. Its format-2 native SDK metadata records the exact root
revision, GNU 13.3.0 and integrated HTTP, TLS and HTTPS components. All eight
component archive hashes and both managed OpenSSL 3.5.9 library hashes matched
the metadata. The Release SDK suite passed 75/75; settled Debug and
ASan/UBSan suites passed 73/73 each. Isolated Rix Release and consistently
instrumented TSan workflows passed 59 observations each.

Rix built native HTTP and HTTPS Release targets through this staged CLI with
CMake and Ninja blocked. Installed Rix `vix test` passed, its external-client
workflow passed 24 observations, and concurrent Release and development
ASan+UBSan workflows passed 61 each. Relocated HTTP and HTTPS executables
completed six repeated streaming resource runs with neither Vix nor a compiler
on `PATH`. HTTP had no OpenSSL runtime dependency; HTTPS loaded the copied
managed libraries through its relative runtime path. The detailed resource
baseline and remaining protocol limits are in Rix's existing Server Core
architecture record.

The previous `dev-stage-010e267d` remains the rollback distribution. The
installation identity `3.0.0-dev.8a39632` intentionally denotes the validated
implementation commit; this documentation addendum follows that commit.

## Empty buffered response correction for Rix App

Rix's high-level response builder exposed a valid `204 No Content` response
with no header fields that the Vix buffered serializer rejected as
`response headers exceed configured limits`. The serializer's header-size
check assumed the first CRLFCRLF must begin after a separate header line. For
an empty header block it begins at the response start-line CRLF. The check now
accepts that zero-field boundary without changing framing or body rules.
Focused public-API regression checks exact 204 and 304 wire heads, including
the absent Content-Length field. The existing HTTP and HTTPS exchange paths
remain unchanged.
