# Phase 4 — HTTP/1.1 Linux engineering qualification

## Revision and scope

- Baseline: `6a8a9d0c5c8e2f9112f690a86b8366a0b8e3bb65` on `integration/http-tls-release`, initially clean.
- Validated test implementation: `e3a033dff7eacc38342cc9a2641f73c952cbc170`.
- This report's exact commit is the commit containing this file (`git log -1 --format=%H -- docs/engineering/http-tls-phase4-report.md`).
- Qualified environment: Linux x86_64, GNU C++ 13.3.0 canonical builds, Clang 17.0.6 private libFuzzer, OpenSSL 3.5.9 for HTTPS. Phase 3B TLS qualification is reused, not repeated.
- Release slice: experimental HTTP/1.1 client and one-request server, one request and response per session, bounded buffered messages, HTTP and explicit HTTPS composition, Standard cancellation and deadline semantics. HTTP/1.0 parsing is private compatibility syntax; public serialization is HTTP/1.1 only.

The normative HTTP references are [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html) and [RFC 9112](https://www.rfc-editor.org/rfc/rfc9112.html). The source and contracts remain the authority for the exact supported subset; passing tests do not grant unconditional production readiness.

## HTTP acceptance evidence

| Gate and invariant | Evidence | Result and limit |
| --- | --- | --- |
| H0-P1 start lines, methods, targets, status | `http1_protocol_test.cpp`: request/response, target and status matrices, exact 8192-byte start-line boundary | Pass on Linux. Invalid status 099/600 and malformed lines rejected. |
| H0-P1 fields and authority | Existing malformed header, obs-fold, Host, origin/absolute/authority/asterisk cases; new NUL, bare CR and field-count boundary cases | Pass. HTTP/1.1 requires exactly one syntactically valid Host; no routing or proxy authority decision is implied. |
| H0-P1 framing and trailers | Existing duplicate/comma-list Content-Length, TE+CL, unsupported coding, chunk size/extension/trailer, EOF-at-every-prefix, 205 tests; new chunk-line exact boundary | Pass. Ambiguous framing fails terminally. Valid but unsupported transfer codings are classified separately. |
| H0-P1 message budgets and progression | Existing 64 KiB HTTP/HTTPS public body tests, 128 KiB aggregate parser budgets, thousands of fragments, sticky errors, surplus preservation/reset; new 64 KiB serialized request parse | Pass. 64 KiB body and 128 KiB serialized/decoded caps retained. No limits increased. |
| H0-P1 serializer and round trip | Existing injection rejection, framing ownership, request/response/chunk round trips; new status matrix and private fuzz round trip | Pass for supported forms. Rejected serialization leaves prior output unchanged. |
| H0-P2 Network exchange | `private_exchange_test.cpp`, `private_tls_exchange_test.cpp`, final suites and five repetitions per focused executable | Pass for one-shot HTTP/HTTPS, cancellation/deadline, malformed/incomplete replies, complete framed TLS replies. Network/TLS ownership contracts from Phases 2B/3B apply. |
| H0-P3 public minimal client/server | `public_api_test.cpp`, `https_public_api_test.cpp`, installed/relocated package consumers in canonical CTest | Pass for experimental bounded APIs. Streaming and persistence are outside the approved release slice. |
| H0-P4 parser security and packaging | Malformed corpus, finite sanitizer fuzzing, 38/38 HTTP-only suite, `ldd` and `nm` isolation checks | Linux engineering evidence passes with fuzz and platform limits below. No stable target or publication enabled. |

## Protocol decisions and regression coverage

`Http1.cpp` recognizes HTTP/1.1 request start lines and four request-target forms, validates token methods, syntax of Host and header fields, and interprets field names case-insensitively. It permits equal duplicate or comma-list Content-Length values, rejects conflicting/invalid/overflow values, rejects TE plus CL, and accepts only a single `chunked` transfer coding. It decodes chunk extensions and trailers within independent bounds. Requests without framing have no body; final responses without framing are close-delimited. One initial empty request line is tolerated; request obs-fold, bad CRLF, prohibited controls and whitespace before a field colon are rejected. Response obs-fold is normalized as RFC 9112 requires. An error is sticky; the parser cannot be reset until a complete non-tunnel message.

HEAD, 1xx, 204 and 304 select no body. Content-Length on 1xx/204 is rejected, even zero. A 205 must have zero content: explicit CL zero, empty chunked coding, or immediate close are accepted; nonzero content is rejected. Status codes outside 100–599 fail. The private parser recognizes 101 and successful CONNECT tunnel boundaries, while exchanges reject unsupported transitions. The server can receive a CONNECT request and issue a non-tunnel response; a successful CONNECT tunnel response is rejected. Informational responses are bounded to 128 per exchange. Complete fixed-length and chunked HTTPS messages can succeed despite later TLS truncation; incomplete framed bodies/trailers, malformed framing, and close-delimited responses cannot be treated as complete on unauthenticated TLS EOF. TLS still reports the underlying truncation identity.

New deterministic tests use exact start-line and header-field limits, a 4096-byte chunk line and its plus-one case, a 64 KiB request body, NUL and bare-CR rejection, and a status matrix. Existing tests cover body plus-one rejection through public configuration, serialized/decoded budget failure, header/trailer and chunk metadata bounds, bytewise fragmentation, parser reset/reuse, and serializer injection rejection. The corpus and properties are private and are not linked into SDK consumers.

The fuzz serializer property always uses status 200 because it appends arbitrary body bytes. A generated 204 or 304 with a body would be an invalid *test input*, not a serializer defect. Independent deterministic cases cover 100, 103, 204, 205, 304, 599, 099 and 600, plus HEAD response semantics and 101/CONNECT boundaries. The initial fuzz harness used a randomly selected 2xx status and aborted on a generated 204 body; that was a test-oracle error, corrected before the successful campaigns. No production defect or minimized production crash input was found.

## Finite fuzz qualification

`domains/http/tests/http1_fuzz.cpp` is a private direct-build libFuzzer target; the eight reviewable seed files under `fuzz-corpus/` cover valid request/response fixed and chunked messages plus malformed length, TE+CL and chunk inputs. Visible `\\r\\n` seed escapes are decoded to wire CRLF. Each input is parsed whole, bytewise, and with deterministic variable partitions; outcomes, body and start-line identity must agree. It checks sticky failure, bounded fields/body/staging, reset/reuse after completion, and a valid 200 response serializer round trip. Fuzzer input is capped at 8192 bytes; exact larger limits are tested deterministically.

Reproduce from the repository root, using a writable *copy* of the seed directory:

```sh
clang++ -std=c++20 -O1 -g -fsanitize=fuzzer,address,undefined -fno-omit-frame-pointer -I domains/http/src domains/http/src/Http1.cpp domains/http/tests/http1_fuzz.cpp -o /tmp/vix-http1-fuzz
cp -a domains/http/tests/fuzz-corpus /tmp/vix-http1-fuzz-corpus
/tmp/vix-http1-fuzz -runs=20000 -seed=20261202 -max_len=8192 -print_final_stats=1 /tmp/vix-http1-fuzz-corpus
```

Actual runs: Clang 17.0.6 ASan/UBSan libFuzzer, 20,000 executions in 3 seconds, final coverage 1,131 counters and 3,052 features, 359 corpus units, 283 MiB peak RSS, exit 0. A separate UBSan-only campaign ran 50,000 executions in 6 seconds, final coverage 1,100 counters and 2,951 features, 348 corpus units, 30 MiB peak RSS, exit 0. Both used seed 20261202 and the mutable `/tmp` corpus. No parser crash, sanitizer finding, or minimized production failure resulted. An earlier sandboxed ASan run completed 10,000 mutations but its LeakSanitizer end check failed with an environment/ptrace error; it is **not** counted as successful evidence. The authorized rerun above completed with the leak check enabled. These finite campaigns and counter metrics do not establish exhaustive coverage.

## Public ownership and error guarantees

Public request/response preparation owns serialized snapshots; receive results own message fields and body. Started child Network/TLS operations retain exchange state until terminal completion. One-session state rejects repeated or conflicting operations and retires the transport on terminal failure. Standard cancellation remains a cancelled completion; deadline and transport failures retain applicable Network/TLS identities; malformed HTTP and unsupported protocol capabilities use distinct HTTP identities. The 30-second exchange cap and caller deadline compose by the earlier boundary. HTTP has no independent cancellation system. Callers must keep any lower-level borrowed spans alive until their operation's terminal completion.

The parser's `ParseError` is private; public error identity is set at the API/exchange boundary. Diagnostic text is supplemental. Error paths do not resynchronize after malformed framing. Unsupported outgoing trailers, caller-supplied framing/connection fields, upgrades, tunnels, and non-HTTP/1.1 public messages are rejected explicitly.

## Validation on the final test revision

| Configuration | Result | Details |
| --- | --- | --- |
| Debug canonical | 43/43, 31.06 s | Installed/relocated TLS, HTTP and HTTPS package consumers included. |
| Release canonical | 43/43, 33.07 s | Same enabled target set. |
| ASan/UBSan canonical | 43/43, 45.08 s | No sanitizer finding. |
| HTTP-only Debug | 38/38, 15.13 s | Installed/relocated HTTP consumer included. |
| Focused repetition | 5/5 runs each of protocol, HTTP public, HTTPS public, private HTTP exchange, private HTTPS exchange; 25/25 executable runs in 31.28 s | No intermittent failure or timeout. |

Builds completed without compiler warnings. CTest had zero unexpected failures or timeouts in the authorized final runs. A sandboxed Debug attempt could not create loopback sockets and failed 13 tests at listener/socket creation; it was not protocol evidence. The same suite passed 43/43 with authorized loopback access. A sandboxed build also could not copy `compile_commands.json` into this integration directory; the authorized rebuilds passed. No security restriction was bypassed; the permitted execution mode was used.

The HTTP-only cache has no OpenSSL, SSL or crypto entry; `ldd` of its public API test has no SSL/crypto dependency; `nm -u` of `libvix_http_experimental.a` has no OpenSSL symbol. Its package consumer passed after relocation. HTTPS remains explicitly dependent on OpenSSL 3.5.9.

## Portability and release boundaries

`Http1.cpp` and the private serializer contain no Linux system call. The HTTP public/exchange source composes with the Network provider and TLS where selected; Linux-specific provider availability and temporary CMake gates currently restrict public HTTP and HTTPS builds to Linux. The HTTP test clients include POSIX socket headers; HTTPS tests also use `unistd.h`. Windows/macOS provider, build/package and runtime conformance remain untested Phase 6 work. This is an inventory, not evidence of an intrinsic HTTP grammar limitation on those systems.

No streaming, persistent connections, DNS, redirects, retries, pooling, routing, middleware, HTTP/2, HTTP/3, CONNECT tunneling or upgrade capability is supported by this release slice. Absolute-form authority is syntax-validated, but this component makes no proxy routing decision. The experimental package targets remain experimental. Linux engineering qualification is limited to the stated builds, finite fuzz campaign and one-shot API behavior; cross-platform qualification, formal human security approval, stable SDK promotion and publication remain separate gates.

## Preservation

The original repository at `/home/softadastra/vixcpp/vix` remained at HEAD `46b71aaa80ed74d5a7da29547a92d0f9a885599a` and was not edited. The new durable backup is `/home/softadastra/vixcpp/vix-phase4-http-qualification.bundle`; verify it with `git bundle verify` and `sha256sum` after the report commit. Previous backups, tags and remotes are unchanged. No push was performed.
