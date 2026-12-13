# Vix 3 HTTP keep-alive performance correction

## Cause and scope

The external Rix App consumer uses `serve_stream` for application responses.
For an ordinary buffered 15-byte body, the old App path called Vix
`begin_response` and `write_response_body` separately. A Linux loopback trace
showed an 80-byte header send followed by a 15-byte body send; the consumer's
TCP capture showed about 41 ms between their delivery. `strace` showed the
application issued the two sends promptly, so the delay was in TCP delivery.
An isolated one-connection experiment with TCP_NODELAY alone changed the P50
from 41.18 ms to 0.21 ms. This confirms the Nagle/delayed-ACK interaction for
the observed workload; it is not evidence that every socket timeout has the
same cause.

Vix Network now sets TCP_NODELAY on outgoing and accepted TCP connections.
It does not apply the option to listeners or WASI's libc adapter. Rix App uses
Vix's existing single buffered-response operation for an already buffered
body no larger than `stream_chunk_bytes`. If Vix rejects that operation due to
the aggregate serialized-message ceiling before transmission, App uses the
existing bounded stream path. File and larger responses continue to stream.
No public Vix API or HTTP framing contract changed.

## Matched Release workload

The owner's consumer was copied to an isolated fixture. Both versions served
the same 15-byte response and used the same config: 1,024 active connections,
8 handler workers, 1,024 pending handler slots, 10,000 requests per connection,
30-second idle timeout, and HTTP on loopback. Raising admission limits for
both versions avoided confusing the default 32-connection and 2-pending-
handler limits with a transport defect. The old and corrected Release binaries
used the same GCC 13.3 executable object, SDK libraries except for Network,
and link flags; the corrected binary used the new Rix archive and Network
archive. `wrk` 4.1.0 ran 6 seconds per condition, three interleaved before/
after pairs, with `-t min(8, connections)` and `--latency`. CPU is server
process CPU time divided by wall time, so values can exceed 100% on this
eight-logical-CPU machine. RSS is the sampled server peak. Hardware: Intel
Core i7-8650U, 15 GiB RAM, Linux 7.0.0-44-generic x86-64.

| Connections | Keep-alive | Before req/s | After req/s | Before P50 ms | After P50 ms | Before CPU % | After CPU % | Before RSS KiB | After RSS KiB |
|---:|:---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | off | 2,295 | 2,514 | 0.31 | 0.23 | 184 | 202 | 5,264 | 5,316 |
| 1 | on | 24 | 6,150 | 41.94 | 0.14 | 5 | 209 | 5,140 | 5,204 |
| 10 | off | 4,149 | 4,194 | 1.71 | 1.70 | 288 | 276 | 5,904 | 6,216 |
| 10 | on | 190 | 15,689 | 41.90 | 0.48 | 27 | 344 | 5,412 | 6,980 |
| 100 | off | 3,919 | 4,252 | 23.43 | 22.07 | 290 | 274 | 6,088 | 5,452 |
| 100 | on | 2,260 | 18,402 | 41.96 | 4.77 | 208 | 285 | 7,452 | 41,920 |
| 800 | off | 3,943 | 4,198 | 32.90 | 30.82 | 282 | 276 | 12,712 | 11,548 |
| 800 | on | 8,947 | 13,170 | 78.06 | 60.28 | 247 | 307 | 30,060 | 25,988 |

All values are medians of three repetitions. Socket connect, read and write
errors were zero in this matched workload. The 800-connection, nonpersistent
case recorded 21 before and 22 after client timeouts across three runs; no
transport cause is inferred from those counts. The owner's original fixture
used much lower admission and handler capacity; its read errors and timeout
counts cannot establish a Network read defect by themselves. Existing Rix
integration tests cover saturation, connection retirement and recovery.

The corrected 100-connection case reached substantially higher RSS during
the six-second run. A separate 20-second run rose to about 78 MiB by second
eight and then remained near that level through more than 300,000 requests.
This is consistent with high-water allocation retention under much greater
throughput, but it is not a process memory guarantee or a universal leak
exclusion. The 800-connection case used 13 threads and at most 806 file
descriptors in the corrected run; admission limits remained enforced.

`strace` observed separate 80-byte and 15-byte sends before the correction,
and one 95-byte send after it. This confirms bounded header/body coalescing
without introducing a new serializer or buffering unbounded responses.

## Qualification

The Network regression checks TCP_NODELAY on a connected and an accepted real
TCP socket. It checks a nonzero boolean value because Darwin can return an
internal enabled flag other than `1`. Rix's application integration checks 32
successive responses on
one HTTP/1.1 connection within a bound that fails the old 41 ms-per-response
path, while its HTTPS and streaming integration retains exchange and cleanup
coverage. The full local Vix Release CTest passed 75/75; Rix Release HTTP and
HTTPS application integration passed 66 and 34 exchanges, respectively. Rix
HTTP/HTTPS server integration passed 24 observations and concurrent integration
passed 61. The installed distribution and hosted CI gates are reported with
the corresponding commits.
