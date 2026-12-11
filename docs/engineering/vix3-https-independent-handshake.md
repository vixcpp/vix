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

Installed distribution and Rix integration results are recorded below after
qualification.
