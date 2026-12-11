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
