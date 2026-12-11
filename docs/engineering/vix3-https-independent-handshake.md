# Independent HTTPS server negotiation

Status: implemented and locally validated on Linux x86-64, 2026-12-11.

## Contract

`http::https_handshake(provider, std::move(connection), tls_config, options)`
turns one already accepted `network::TcpConnection` into an authenticated,
one-request HTTPS server session. Successful preparation moves the connection
into the operation. A preparation error leaves it with the caller. Once the
operation is returned, cancellation, deadline expiry, peer failure, or
destruction before start retires its connection. The connection must belong to
the supplied provider. Cooperative connections must be handed off on their
provider owner thread.

The operation uses the earlier of the caller deadline and the existing
30-second HTTPS session cap. Its TLS channel claims the existing private
Network transport lease. A completed session retains the channel; an
unsuccessful negotiation closes it. `https_accept` remains the convenience
accept-and-negotiate operation and delegates to the same handshake path.
One listener still permits only one active TCP accept, but the listener is
free for another accept after the first TCP connection is handed to a
separate handshake operation.

This adds no transport, TLS driver, event loop, or scheduler. HTTP-only
consumers continue to link independently of TLS and OpenSSL. TLS peer
authentication and one-request session semantics are unchanged.

## Qualification record

The public API regression starts one handshake with a connected peer that
sends no ClientHello. A second TCP accept, TLS handshake, HTTPS request, and
response complete while the first operation remains pending. The same test
checks cancellation, a 100 ms deadline, malformed ClientHello bytes, peer
disconnection, repeated retirement, moved-from reuse rejection, provider
mismatch rejection, and the provider's live-resource shutdown guard. The
existing `https_accept` interop and cooperative-provider cases remain in the
same suite. The original Rix Vix-only reproducer measured 0.502 seconds of
admission delay with the coupled convenience path; that path remains
intentionally coupled for callers that choose it.

The Debug SDK suite passed 73/73 serial tests, including the existing HTTPS
convenience API, private TLS exchange, Network ownership, and installed SDK
consumer. The HTTP and HTTPS public tests passed 2/2 with ASan+UBSan. The
HTTPS public test passed 1/1 with TSan and emitted no race report. In the
Debug test, the responsive exchange took 4 ms while the first handshake
remained pending; TSan measured 13 ms. These are individual observations,
not throughput claims. The prior coupled-operation reproducer measured
0.502 s of delay. The SDK metadata probe now reads the Debug imported
location when a Debug-only SDK is installed; Release probing is unchanged.

The matching Release suite passed 75/75 after its isolated package fixtures
were given the same SDK-managed OpenSSL payload as a real distribution.
That test-only correction is commit `39610b6`; it does not change protocol or
product runtime code. The public API implementation is commit `010e267`;
the starting Vix root was `8269013`.

The optimized CLI and complete eight-component SDK were staged at
`/home/softadastra/.local/share/vix/dev-stage-010e267d`. Format-2 metadata
identifies implementation root `010e267d8e67ae9979adcc2b0ae2b623483cb088`;
all component archive and managed OpenSSL hashes verified against the staged
files. HTTP, TLS, and HTTPS have `integrated` status. The CLI reports
`vix 3.0.0-dev.010e267d`, SHA-256
`990c3cabe558fe4c9cd3d72a655088e87fc37c044aed4b019a37a42205d94a52`,
and loads SSL/Crypto through its relative runtime path.

Rix's native Release build passed while CMake and Ninja commands were blocked.
Rix commit `4626d27` integrates the handoff into bounded HTTPS admission.
Its Phase 1 external-client workflow passed 24 observations; Phase 2 Release
and development ASan+UBSan each passed 25. With one handshake stalled, a
second authenticated HTTPS exchange completed in 8.5 ms while the first
remained pending. The Rix process retained eight threads; sampled descriptors
changed 6 to 7 and RSS 10,380 to 10,884 KiB. The one-slot saturation test
held peak active at one, and stop cancelled a pending handshake. A focused
TSan Rix HTTPS run reported no race. HTTP-only Rix executables had no
OpenSSL `DT_NEEDED`. A relocated HTTPS executable used its relative managed
runtime bundle and completed an authenticated exchange without Vix or a
compiler on `PATH`.

The previous `dev-stage-57417fc5` binary retained its recorded SHA-256
`407ae4032e6e3c9911511c1711808b0d255d2ec3a11430001fd437044f8f089d`,
reported its matching version, and ran a Files consumer (`FILES_OK`) before
activation. It remains the immediate rollback stage. The user-local symlink
was replaced atomically; `type -a`, `command -v`, `readlink -f`, version, and
SHA-256 select `dev-stage-010e267d`. `/usr/local/bin/vix` was untouched.
The ignored root `compile_commands.json` was restored to its original SHA-256
`aa7bed6cc3075753ec82b69e9cba135a41ff215f872b144ec389dcf1107267be`;
preexisting untracked owner files and CLI `.vix` artifacts were preserved.

`https_accept` still couples admission and negotiation for callers choosing
that convenience API. Persistent sessions, streaming, and broader platform
qualification remain outside this change.

## Network/TLS retirement TSan qualification (2026-12-11)

Starting Vix root: `d874056`; Rix fixture root: `e0b9446`. The installed
distribution remained `3.0.0-dev.010e267d` throughout this investigation.
The comparison used Linux x86-64 kernel `7.0.0-44-generic`, GCC 13.3,
and the installed SDK's managed OpenSSL 3.5.9 payload.
Rix Phase 3 first reported races in an HTTPS server built with TSan while the
installed Vix SDK was a Release build without TSan. Its Vix-only fixture,
`tests/vix_https_tsan_retirement.cpp` in Rix, also returned status 66 with a
TSan report on iteration 1 of a 30-run attempt. The preserved report at
`/tmp/rix-p3-vix-only-final/iteration-1-stderr.txt` identifies a write during
deadline callback destruction on one continuation thread and a read during
TLS `drive_read` operation-record reference release on another. Other Rix
reports named `ProviderCore::schedule_resume`, TLS shutdown, and session
retirement. These reports are genuine observations from the mixed build, but
they do not establish a Vix product race because the relevant Vix code was
uninstrumented.

A separate SDK was built outside the repository at
`/tmp/vix-https-tsan-sdk` from this Vix root, with Release `-O1 -g`,
`-fsanitize=thread -fno-omit-frame-pointer -g` on C and C++, and the same
flag at link. Its Network, Concurrency, TLS, HTTP and HTTPS static archives
all contain TSan function instrumentation (`nm -u` shows
`__tsan_func_entry`). The consumer also loads `libtsan.so.2` and resolves
managed SSL/Crypto from that isolated prefix. The existing Vix-only fixture,
linked against these archives, passed 100/100 repeated runs with no TSan
report. The checked-in Rix driver using its prebuilt-binary option passed a
further 30/30 runs. The focused fully instrumented Vix Network continuation,
transport-lease, TLS driver, HTTPS public API, and private HTTPS exchange
CTest set passed 7/7. The same seven tests passed 7/7 in each matching Debug,
Release, and ASan+UBSan build; ASan used leak detection and halt-on-error.
The isolated Vix build used `VIX_ENABLE_INSTALL=ON`,
`VIX_BUILD_NETWORK=ON`, `VIX_BUILD_TLS_EXPERIMENTAL=ON`,
`VIX_BUILD_HTTP_EXPERIMENTAL=ON`, `VIX_BUILD_HTTP_TLS_EXPERIMENTAL=ON`,
and all three matching `VIX_INSTALL_*_EXPERIMENTAL` options, with
`VIX_PREPARE_STABLE_TLS_HTTP=ON` and the active SDK's managed OpenSSL as
`OPENSSL_ROOT_DIR`. A small out-of-tree CMake consumer used
`find_package(Vix CONFIG REQUIRED COMPONENTS HTTPSTLSExperimental)` and
linked the unchanged Rix fixture to `vix::http_tls_experimental`; this was
only the qualification harness, not the native Rix product build. The
permanent replay command is
`python3 tests/vix_https_tsan_retirement.py --binary <fixture> --iterations 30`
from the Rix root. Complete CTest and run logs are in
`/tmp/vix-https-tsan-focused-ctest.log`,
`/tmp/vix-https-tsan-full-100.log`, and
`/tmp/rix-vix-full-tsan-permanent/` in this session.

Review of the existing lifetime contracts found no new confirmed defect.
`OperationRecord::observe_deadline` reserves a registration sentinel before
adding the callback; terminal completion invalidates the token and revokes
the borrow before publishing completion. The callback captures only a weak
operation record. `schedule_resume` transfers a resume ticket to continuation
workers; its atomic claim arbitrates resumption against coroutine
abandonment. TLS close requests cancellation of active operations and retires
the transport after they finish. These are the synchronization paths named
by the earlier reports. A missing happens-before edge in the mixed build has
not been isolated, and passing full-instrumentation runs cannot prove that
no race exists. No synchronization or TLS behavior was changed on this
evidence.

Rix was also compiled and linked directly to the isolated TSan SDK for this
qualification. Its server contract passed, the concurrent integration
workflow passed three times with 30 runtime observations each, the Phase 1
workflow passed 22 runtime observations, and the resource workflow completed
six runs, all without a TSan report. The two omitted observations in each
integration count are the scripts' ordinary Vix build steps; a separate
installed-Vix run exercised those steps with CMake and Ninja blocked. That
installed run passed `vix test` 1/1, concurrent integration 32 observations,
Phase 1 integration 24 observations, and the six-run resource workflow.
HTTP-only linkage still has no SSL/Crypto runtime dependency.

The isolated TSan SDK and complete logs remain under `/tmp/vix-https-tsan-*`
and `/tmp/rix-https-full-tsan/` for this session. The Rix fixture and driver
are permanent; the `--binary` driver option permits an externally built,
consistently instrumented consumer to be exercised without silently
rebuilding it against the installed Release SDK. Future qualification must
verify the archive instrumentation and binary link inputs separately.
Managed OpenSSL itself was not rebuilt with TSan, so this evidence qualifies
the Vix operation-lifetime paths under the stated workload rather than all
TLS internals or universal thread safety. No product correction or new Vix
distribution installation was justified.
