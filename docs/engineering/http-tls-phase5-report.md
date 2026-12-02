# Phase 5 — external interoperability qualification

## Scope and revisions

Baseline: `211003790c531d69a1d9b92e708ee902ab21d5c7`, branch `integration/http-tls-release`, clean at admission. The resulting test implementation commit is `bb7e958bcc81a40cf8aa1eda4c08a879d57b7e15`; this report's commit is recorded by `git log -1 --format=%H -- docs/engineering/http-tls-phase5-report.md`. No production source, public API, OpenSSL policy, target stability, or release tag changed. Phase 2B, 3B and 4 Linux evidence is reused; their fuzz, memory, security and lifecycle campaigns were not repeated.

The private `interop_peer.cpp` executable is `EXCLUDE_FROM_ALL`, gated on experimental HTTP/TLS tests and never installed. `interop_test.py` uses ephemeral loopback ports, a temporary two-day self-signed RSA certificate with DNS `localhost` and IP `127.0.0.1` SANs and serverAuth EKU, Python standard-library HTTP/TLS sockets, and `/usr/bin/curl` 8.5.0. The fixture is generated using the approved OpenSSL 3.5.9 binary with `OPENSSL_CONF=/etc/ssl/openssl.cnf` only for the generator, because that installation does not contain a default `openssl.cnf`. Vix itself links OpenSSL 3.5.9. Curl's independent build uses its own OpenSSL 3.0.13; this does not alter Vix's required backend version.

Reproduce after building target `vix_http_interop_peer` in an opt-in HTTP/TLS configuration:

```sh
python3 domains/http/tests/interop_test.py \
  --peer /path/to/build/http_build/tests/vix_http_interop_peer \
  --openssl /home/softadastra/vixcpp/dependencies/openssl-3.5.9/bin/openssl
```

The script has one-shot processes and no external network access. It compares status and exact response body length, verifies external receipt of method and request body length, and fails on unexpected process exit or timeout. Its finite matrix is 21 cases: 13 Vix-client cases and eight external-client cases. The ASan/UBSan run uses `VIX_INTEROP_COOPERATIVE=1` to select the existing public cooperative provider; Debug and Release use the background provider.

## Interoperability evidence

| Direction / capability | Independent peer and test | Result |
| --- | --- | --- |
| Vix HTTP client → external server | Python raw HTTP server: fixed and chunked 64 KiB, 64 KiB POST, HEAD, 204, close-delimited completion, incomplete Content-Length rejection | Pass in Debug, Release and cooperative ASan/UBSan. |
| External client → Vix HTTP server | Curl: 64 KiB GET response, 64 KiB POST request, HEAD over a declared 64 KiB representation, 204 | Pass. Server observes exact request method/body length. |
| Vix HTTPS client → external server | Python `ssl` server: TLS 1.2 fixed 64 KiB, TLS 1.3 chunked 64 KiB and POST 64 KiB, DNS/IP SAN success, DNS/IP identity mismatch rejection, HEAD, 204, incomplete fixed body rejection | Pass. Both mismatches produce `vix.tls:2` and no successful HTTP response. |
| External client → Vix HTTPS server | Curl with certificate validation: TLS 1.2 fixed 64 KiB, TLS 1.3 IP-address 64 KiB POST, TLS 1.3 HEAD. Python TLS 1.2 client: 204 with bidirectional close_notify | Pass. Curl validates DNS/IP SAN via `--cacert`; Python sends a verified close_notify. |

Actual final runs: Debug **21/21**, Release **21/21**, cooperative ASan/UBSan **21/21**, each on the final test source. The five affected parser, HTTP public, HTTPS public, private HTTP exchange, and private HTTPS exchange CTest executables passed **5/5 in Debug, 5/5 in Release, and 5/5 under ASan/UBSan**. All interop processes completed within their 15–18 second per-case bounds. Builds produced no compiler warning. Installed/relocated SDK consumers, HTTP-only OpenSSL independence and broader canonical suites remain evidenced by the accepted Phase 4 report; no production implementation changed in Phase 5.

### Observed limitations and diagnostics

1. Curl received an HTTPS 204 successfully, but the one-shot Vix server returned failure from `send_response()` after transmission. `HttpsApi.cpp` makes successful server completion conditional on bidirectional TLS graceful shutdown. The observation is consistent with curl closing a no-body exchange before reciprocating close_notify; the precise TLS error identity in that exploratory run was not captured. A Python TLS client that sends close_notify passed the same 204 exchange. This is an interoperability limitation of the current strict server completion contract, not a reason to silently relax TLS truncation semantics. A future contract review should decide whether the application needs a separate "response sent" outcome; no public error or EOF behavior was changed here.
2. The standalone ASan/UBSan **background-provider** HTTPS client completed a fixed 64 KiB response (`OK 200 65536`) but exited with a LeakSanitizer report: 10,832 bytes in 50 OpenSSL allocations. Deeper unwinding located direct allocations in OpenSSL `ERR_clear_error`, called from `OpenSslDriver::invoke()` on Network's process-global continuation workers, plus OpenSSL provider/cipher allocations. The same standalone matrix passes 21/21 using the cooperative provider with leak checking enabled; the accepted canonical ASan/UBSan suite also passed. This isolates an unretired process-exit/background-worker OpenSSL state diagnostic, but does not prove whether the state is a true long-lived leak or destructor-order artifact. It remains **unresolved** and is an explicit diagnostics blocker for claiming standalone background-provider ASan cleanliness. No suppression was used. A temporary test-only `OPENSSL_cleanup()` call did not remove the report and was discarded; production behavior was untouched.

These findings prevent an unconditional interoperability or production-readiness claim. They do not erase the successful bounded HTTP protocol and TLS evidence from earlier phases.

## Phase 6 cross-platform blocker inventory

Linux, Windows and macOS are mandatory release priorities. The entries below distinguish source presence from observed qualification; no Windows or macOS runtime result is claimed in this phase.

| Domain | Implemented source / restrictions | Phase 6 gap or evidence required |
| --- | --- | --- |
| Standard | Portable C++20 core; WASI Preview 2 exception-free contract selected in CMake. | Execute complete Debug/Release/sanitizer and installed-consumer behavior on Windows and macOS; verify compiler/standard-library differences. |
| Files | POSIX, Windows and WASI provider sources selected; Android uses POSIX via NDK API 21+. | Native Windows/macOS filesystem, permissions, path and package tests; Android sandbox/permission and WASI preopen capability tests where offered. |
| Process | Windows and POSIX implementations; WASI intentionally returns unsupported; Android POSIX path constrained to API 21+. | Native Windows/macOS spawn, pipe, cancellation, exit and handle-inheritance tests; Android runtime tests; keep WASI explicit unsupported unless capability scope changes. |
| Network | Linux/Android epoll, macOS kqueue, Windows Winsock/WSAPoll and WASI P2 cooperative sources exist. | Native macOS/Windows transport and lifecycle/stress/TSan-equivalent evidence, installed consumers, socket ownership and wakeup tests; Android emulator/device and WASI host-capability runtime evidence. Source selection alone is not qualification. |
| Concurrency | Native worker implementation selected on Linux/macOS/Windows/Android; WASI has an explicit unsupported execution-resource provider. | Native cross-platform worker shutdown/cancellation/lifetime tests. Investigate the background continuation worker/OpenSSL LSan process-exit diagnostic above. |
| TLS | CMake explicitly limits experimental TLS to Linux and requires OpenSSL `3.5.9...<3.6`. | Port the private Network transport lease/backend integration to qualified macOS/Windows providers, provision approved OpenSSL per runner, run authentication/lifecycle/sanitizers and relocated consumers, then review platform trust/entropy policy. No restriction is removed yet. |
| HTTP | Parser is portable C++20; experimental public HTTP and HTTPS CMake gates are Linux-only. POSIX socket headers appear in test fixtures. | Port test seams and public Network composition, qualify HTTP/HTTPS conformance and external interop on macOS/Windows, prove HTTP-only OpenSSL independence and package relocation on each. Resolve the HTTPS 204 closure contract question before stable promotion. |
| Toolchain / CI / packaging | Canonical CI declares Linux x86_64/ARM64, macOS x86_64/ARM64 and Windows x86_64 foundation jobs. Experimental HTTP/TLS CI is Linux x86_64 only. The checked-in experimental job does not provision the required OpenSSL 3.5.9, so a stock Ubuntu 24.04 OpenSSL 3.0 environment cannot meet CMake's requirement. Release packaging presently builds an x86_64 Linux candidate. | Provision and integrity-check OpenSSL 3.5.9 in experimental CI; run and retain observed cross-platform logs; add macOS/Windows experimental package and relocation jobs, native runtime and sanitizer gates, and platform artifacts/installer qualification. Do not treat declared but unobserved CI matrix entries as evidence. |

Android (`arm64-v8a`, `x86_64`, API 21+) and WASI Preview 2 (`wasm32-wasip2`) require capability-specific execution and explicit documentation; incomplete capability support there is not automatically a blocker for the three mandatory native OS priorities. Unsupported WASI Process/Concurrency and unsupported WASI Network background mode remain explicit. The Vix CLI/toolchain submodule's release packaging also needs platform artifact and runtime qualification rather than assuming SDK library builds cover it.

## Preservation

The original `/home/softadastra/vixcpp/vix` repository remained at HEAD `46b71aaa80ed74d5a7da29547a92d0f9a885599a` and was not modified. No push, tag change, stable-target promotion or publication occurred. The verified new backup is `/home/softadastra/vixcpp/vix-phase5-http-interop.bundle`; verify the completed branch tip with `git bundle verify`, `git bundle list-heads` and `sha256sum` after the report commit.
