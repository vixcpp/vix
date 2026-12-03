# Vix 3 HTTP/TLS Phase 2B engineering report

## Scope and disposition

Phase 2B completes bounded HTTP/1 message handling and the public HTTP/HTTPS ownership and failure contracts on branch `integration/http-tls-release`, based on `4f577677b968d0209f72f2268548ee2516562544`. The work preserves the existing architecture. No Phase 3 work is included.

## Message limits and framing

Public HTTP limits now permit request and response bodies up to 64 KiB, with separate 128 KiB ceilings for serialized wire bytes and decoded message content. Start lines, headers, and trailers have independent byte and field limits. Parsing uses checked arithmetic and rejects over-budget messages with a stable message-too-large parse error. The serialized count includes chunk framing; the decoded count includes the start line, headers, decoded body, and trailers but excludes chunk syntax. Parser failure is sticky until message reset.

The public serializers apply configured header limits and checked total-size arithmetic. HTTP and HTTPS request/response parsing use the same configured limits. TLS writes are split into bounded chunks so a valid 64 KiB body is not constrained by one TLS plaintext write. Tests exercise 64 KiB requests and responses over both transports.

## HTTP/1 semantics reviewed

The implementation and regression coverage were reviewed against [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html) and [RFC 9112](https://www.rfc-editor.org/rfc/rfc9112.html), including:

- HEAD response body suppression and the no-content semantics of 1xx, 204, and 304.
- 205 responses must carry no content; serialization rejects a nonempty body.
- Required HTTP/1.1 Host handling, message framing, conflicting/invalid framing rejection, chunk decoding, and trailer limits.
- Informational response sequencing, truncated bodies, CONNECT tunnel semantics, and protocol upgrade rejection at this API boundary.

The private HTTPS client accepts a TLS `peer_truncated` result only after a complete HTTP response has already been parsed. This addresses peers that close the transport without TLS `close_notify`; it does not permit an incomplete HTTP body, and close-delimited private HTTPS responses remain rejected.

## Public API contracts

`Http.hpp` now documents request/response snapshot ownership, one-request/one-response session state, buffered-body limits, cancellation, deadlines, and error behavior. Operations use a finite 30-second default deadline. Cancellation and deadline failures are surfaced through the operation result; a session is terminal after its exchange completes or fails. The docs describe when caller-owned values are copied and when the session owns the exchange state.

## Validation

The following full build and test matrices completed successfully with strict warnings enabled (`-Werror`):

| Configuration | Build | CTest |
| --- | --- | --- |
| Debug | Passed, zero compiler warnings | 42/42 passed |
| Release | Passed, zero compiler warnings | 42/42 passed |
| ASan/UBSan | Passed, zero compiler warnings or sanitizer findings | 42/42 passed |

Each build used `cmake --build <configuration> --parallel 2`; each test run used `ctest --test-dir <configuration> --output-on-failure --parallel 1`. The validated build trees were `/tmp/vix-phase1-aHWuG0vU/debug`, `/tmp/vix-phase1-aHWuG0vU/release`, and `/tmp/vix-phase1-aHWuG0vU/asan-ubsan`.

The test suites include parser protocol regressions, HTTP and HTTPS public API loopback exchanges, and installed and relocated SDK consumers for core, HTTP, and TLS. The exact 64 KiB body path passed over HTTP and HTTPS.

HTTP-only independence was validated with a clean HTTP-enabled, TLS/HTTPS-disabled Release install. Its relocated installed consumer configured and built without OpenSSL discovery and ran successfully. The installed package contained no TLS targets/configuration; `libvix_http_experimental.a` had no unresolved OpenSSL symbols, and the consumer's dynamic dependencies contained no SSL or crypto library.

No unexpected test failures, timeouts, or sanitizer findings remained in the final matrix.

## Change record

This report accompanies the Phase 2B changes to bounded parsing/serialization, private HTTP and HTTPS exchanges, public API contract comments, and protocol/public API regressions. The changes are committed locally on `integration/http-tls-release`; they have not been pushed.
