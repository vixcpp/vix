# Vix Print — C++20 research and experimental evaluation

## Status and repository boundary

Research on canonical `next` at baseline `919a281d96da6cf86350e4e699d2f6c802107715`. No public API, Standard umbrella, SDK export, domain contract, or production target was changed. The prototypes, benchmark source, raw timings, syscall traces, and diagnostics live under ignored `.vix/print-research/`. This report is a design input, not approval to ship Print.

## Existing architecture

`standard/CMakeLists.txt` defines `vix_standard` as a header-only `INTERFACE` target, independent of `modules/*`; `standard.hpp` includes only the approved errors, results, time, deadline, and cancellation primitives. Standard's installed headers must compile for WASI Preview 2 with `-fno-exceptions`. `Result<T>`/`Result<void>` represent operational failures; invalid use terminates as a contract fault. Allocation failure has a separate fatal policy. Standard currently owns no output sink, formatter, locale policy, global mutex, or terminal abstraction. Legacy `modules/conversion/ToString.hpp` uses `to_chars`, but that module is outside the Standard dependency boundary and is not an approved output facility. Other `printf`/stream uses are application, fixture, or provider-local.

A header-only C++20 output primitive is technically possible with `<cstdio>` and `<charconv>` and no Vix module dependency. It would nevertheless add process-global, effectful stdout behavior to a narrow Standard contract. That architectural change needs explicit design approval. The current SDK export rule would install any new `standard/include` header automatically, which is why prototypes remain ignored and the umbrella is untouched.

## Candidate contract for review

One `vix::print(args...)`: arguments separated by one ASCII space, followed by one newline; zero arguments emit a newline. String literals and string views are data, never format strings. Candidate scalar spelling is decimal integers, shortest-round-trip `to_chars` floating point, and `True`/`False`; the latter is a policy choice, not an established Vix convention. A container representation such as `[1, 2, 3]` and nested brackets is useful, but strings inside containers require quoting/escaping rules before this can be public. The private prototype covers integers, `double`, booleans, C strings, string views, and recursive `std::vector`; it is not a general formatter. Null C pointers, characters, byte arrays, maps, user types, floating NaN/Inf spelling, and locale are deliberately unresolved.

An optional first-argument options object could eventually express separator/end or a sink without creating `print`/`println` pairs. Its overload resolution, customization point, and output lifetime are not designed. Default output has no required global configuration. A future call should return a Vix operational result rather than silently discard a write failure; the exact public error identity and whether it reports buffered acceptance or flush completion need review. Partial output cannot be rolled back. An empty call's success still depends on writing its newline.

## Implementations examined

The private candidate stages one line in an uninitialized 4 KiB stack array, uses `std::to_chars` for numeric values, and sends filled chunks through `std::fwrite`. It grows by streaming chunks, so large lines are not truncated and the fixed staging buffer adds no per-call heap allocation in measured cases. A version that zero-initialized the 4 KiB array on every call took 8.476 ms for 50,000 integer lines versus 3.816 ms after avoiding unnecessary initialization; both produced identical bytes. The initialized version's timing is retained in raw results. `std::fwrite` and `std::fflush` errors must be checked; `fwrite` may buffer data, so a successful nonflushing call cannot guarantee final delivery. Flushing every call makes failures more immediate but changes throughput and terminal behavior. A caller-owned `FILE*` or native descriptor could give a stronger completion contract, but would require platform-specific `_write`/`write` handling, partial-write loops, interrupted calls, Windows console/Unicode policy, and WASI runtime verification. No such backend was added.

Per-call C stdio locking protects each individual `fwrite`; a line longer than the staging buffer uses multiple writes and is not guaranteed to remain contiguous with concurrent printers. A private process-local mutex could serialize Vix calls, but would not coordinate with `std::cout`, `printf`, or other processes and would need a WASI/threadless policy. Recursive container formatting in the prototype has no nesting-depth bound and could exhaust the call stack; public support would require an explicit depth/resource policy without silently truncating output. Reusable thread-local buffers might avoid stack initialization but add hidden retained memory and teardown behavior without a demonstrated need. Direct `to_chars` is attractive for allocation control but does not solve containers, user formatting, error identity, or Unicode.

## Reproducible measurements

Environment: Linux x86_64, Intel Core i7-8650U, GNU 13.3.0 C++20, GNU 14.3.0 C++23 for `std::println`, fmt 9.1.0, `-O3 -DNDEBUG -Wall -Wextra -Werror`. The benchmark sets a 64 KiB C stdout buffer, redirects output to `/dev/null`, and measures five in-process timed runs of 50,000 lines per mode/workload; medians follow. `cout-fast` disables C/C++ stream synchronization, while `cout` leaves it enabled. `endl` is intentionally the separate flush-heavy reference. All modes have the same output and final-flush behavior except intentional per-line flushing in `endl`. Fast `cout` retains its implementation-owned buffer rather than the C buffer, as the syscall counts show; its throughput is an optimized reference, not a buffer-capacity-controlled comparison. Every compared mode produced the same SHA-256 for 100 output lines per comparable workload. Scalar values are changing integers (`i % 10000`), constant `3.14`, literal text, and mixed `Age: <integer>`; containers are traversed in each comparable implementation. libstdc++ 14 `std::println` did not provide the chosen vector representation, so container cells are omitted. `fmt` is a comparison dependency only; the candidate requires neither fmt nor C++23.

To reproduce in the canonical workspace, compile ignored `.vix/print-research/bench.cpp` separately with `g++ -std=c++20 -O3 -DNDEBUG -Wall -Wextra -Werror` (base), the same command plus `-DUSE_FMT -lfmt` (fmt), and `g++-14 -std=c++23` plus `-DUSE_STD_PRINT` (`std::println`), naming outputs `bench`, `bench-fmt`, and `bench-stdprint` in that directory. Run `python3 .vix/print-research/run.py`; it checks output hashes and writes all five raw timings per cell to ignored `results.json`. The local `correctness.cpp`, `smoke.cpp`, and `noexcept_probe.cpp` are independent probes. The syscall trace files and clean Valgrind logs remain in the same ignored directory. These artifacts are intentionally not part of the installed SDK or this commit.

| 50,000 lines, median ms | int | float | string | mixed | vector | nested vector |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Private candidate | 3.854 | 7.211 | 2.141 | 3.043 | 5.639 | 7.120 |
| `printf` | 4.388 | 8.848 | 2.965 | 3.959 | 13.473 | 27.553 |
| `std::cout` + `\n` | 3.756 | 14.544 | 4.683 | 4.734 | 11.938 | 19.144 |
| `std::cout` fast + `\n` | 2.880 | 13.423 | 3.571 | 4.009 | 12.030 | 17.612 |
| `std::cout` + `std::endl` | 35.938 | 57.339 | 42.391 | 37.547 | 45.412 | 57.098 |
| fmt | 4.243 | 6.547 | 3.995 | 3.494 | 5.994 | 10.726 |
| `std::println` (GNU 14, C++23) | 7.628 | 12.168 | 5.180 | 6.849 | — | — |

For the mixed workload redirected to a regular file, five-run medians were candidate 5.202 ms, `printf` 5.978, `cout` 7.812, fast `cout` 6.979, `endl` 69.068, fmt 4.746, and `std::println` 7.868. This is page-cache write time, not durable storage time (`fsync` was not requested). Rendering to an interactive terminal was not benchmarked; its display cost must not be inferred from `/dev/null` results. Throughput is `50,000 / median_seconds` (for example, candidate mixed ≈16.4 million lines/s to `/dev/null`), and varies by workload, output destination, optimizer, CPU scheduling, and library implementation. The final rerun after the empty-argument fix changed several medians substantially despite identical nonempty output and implementation paths, demonstrating local timing noise; raw five-run samples are in `results.json`. These results do not establish universal performance superiority.

Derived mixed-line throughput to `/dev/null`, in millions of complete lines per second: candidate 16.43, `printf` 12.63, default `cout` 10.56, fast `cout` 12.47, `endl` 1.33, fmt 14.31, and `std::println` 7.30. This is formatting-plus-buffered-output throughput, not terminal rendering or durable I/O throughput.

For 10,000 mixed lines, `strace -c -e write,writev` recorded write syscall counts: candidate 3, `printf` 3, default `cout` 3, fast `cout` 14, `endl` 10,001, fmt 3, and `std::println` 3. The fast `cout` count reflects its separate buffer despite the C stdout `setvbuf`; it is not evidence of a correctness defect. A sandboxed `strace` attempt was denied by ptrace policy; the same diagnostic ran in the authorized host environment without changing security restrictions.

The benchmark's global `operator new` counter reported zero calls during each timed loop for the tested scalar/container cases; it does not count C allocator calls. A separate Valgrind build without that override reported 7 allocations/7 frees/73,820 bytes for both 1 and 10,000 mixed lines in candidate, `printf`, default `cout`, and `endl`, with zero errors. Fast `cout` reported 13 allocations/7 frees/196,700 bytes at both counts; those were startup/buffer costs, not per-line growth. The original override conflicted with Valgrind's `new` interception and produced a diagnostic-only mismatched-free report; that run is discarded, and the clean diagnostic variant is retained.

The combined benchmark executables measured 31,904 bytes (C++20 base), 60,064 bytes (fmt-enabled), and 142,128 bytes (GNU 14 `std::println`-enabled); the latter two used different code paths and, for `std::println`, a different compiler. These are whole harness sizes, not marginal Print API sizes. Sequential compilation wall times for the final combined sources were 1.72 s, 3.09 s, and 5.47 s respectively. No isolated-header compile-cost or cross-platform binary-size conclusion is justified.

## Correctness and portability probes

- A 1 MiB string-view line was written completely (1,048,577 bytes including newline), with no truncation.
- A smoke program compiled with C++20 `-Werror` and matched the exact requested calls, `print()` with no arguments, a literal `%s {}` string, and nested integer vectors. Its first compile found an unused separator flag for the zero-argument template instantiation; the ignored prototype now omits that flag for the empty pack.
- Eight concurrent threads produced 10,000 short lines each on one `FILE*`; all 80,001 lines including the large first line were intact. This does not establish large-line atomicity or cross-process ordering.
- Redirecting candidate stdout to Linux `/dev/full` returned exit 4 with `ok=0` after the final `fflush`, demonstrating an observed failure path. Buffered I/O can surface an earlier write error only at that flush.
- A minimal `to_chars`/`fwrite`/`fflush` path compiled and ran under GCC 13 and Clang 17 with C++20 `-fno-exceptions -Wall -Wextra -Werror`. This is not a WASI compile or runtime qualification.
- `std::string_view` bytes can carry UTF-8 unchanged, but encoding, invalid byte sequences, Windows console mode, wide strings, locale-dependent floating output, and terminal translation are unspecified by the prototype. Native Windows, macOS, Android, and WASI runtime behavior was not measured.

## Recommendation for design review

A single convenience `print` could be useful, but the benchmark does not by itself justify a new fundamental Standard API. The unresolved contract is more consequential: whether success means buffered acceptance or completed output, how to report a delayed or partial write, how to serialize complete lines without platform assumptions, and which representations/custom types are guaranteed. If approved, start with a small header-only formatting layer using C++20 `to_chars`, bounded stack staging with chunked large-output handling, a portable stdout adapter, and an explicit `Result<void>` error policy. Keep the formatting grammar absent and the supported type set small until container and extensibility rules are reviewed. Validate native Windows/macOS and exception-free WASI before installing any header or adding it to `standard.hpp`. Until then, keep Print experimental and outside the public SDK.

## Outstanding experiment execution — default buffering and synchronization costs

These experiments were added after the initial report. They use the existing private area and do not change tracked source except this report. Host: Linux x86_64, Intel i7-8650U, GCC 13.3.0 (`-std=c++20 -O3 -DNDEBUG -Wall -Wextra -Werror -pthread`), fmt 9.1.0, GCC 14.3.0 `std::println` (`-std=c++23`). Crucially, this matrix does not call `setvbuf`; each implementation uses its ordinary library stdout configuration. Each invocation emits 20,000 identical `Age: <i%10000>\n` lines. All nine implementations produced byte-identical 790-byte output at 100 lines. Seven repetitions are retained as individual ns arrays in `.vix/print-research/modes_results.json`; values below are medians from each implementation's own timed interval. The output reader/drainer is outside the mode interval but remains part of total process lifetime.

| Variant | `/dev/null` ms (M lines/s) | regular file ms (M lines/s) | pipe ms (M lines/s) | PTY ms (M lines/s) |
| --- | ---: | ---: | ---: | ---: |
| A buffered, no Vix mutex | 1.159 (17.25) | 1.116 (17.92) | 0.913 (21.90) | 46.115 (0.434) |
| B buffered, complete-call mutex | 0.889 (22.51) | 1.101 (18.17) | 1.395 (14.34) | 51.914 (0.385) |
| C per-call `fflush`, no Vix mutex | 16.731 (1.20) | 28.203 (0.709) | 16.089 (1.24) | 42.066 (0.475) |
| D per-call `fflush`, complete-call mutex | 13.369 (1.50) | 28.249 (0.708) | 21.042 (0.950) | 48.406 (0.413) |
| `printf` then final `fflush` | 7.621 (2.62) | 6.459 (3.10) | 7.839 (2.55) | 61.782 (0.324) |
| `cout << ... << '\\n'`, final flush | 4.597 (4.35) | 8.277 (2.42) | 8.432 (2.37) | 51.538 (0.388) |
| `cout` + `endl` each call | 16.187 (1.24) | 32.210 (0.621) | 19.565 (1.02) | 54.741 (0.365) |
| fmt `print` then process exit | 4.629 (4.32) | 5.013 (3.99) | 4.081 (4.90) | 50.758 (0.394) |
| `std::println` then process exit | 5.663 (3.53) | 5.701 (3.51) | 5.736 (3.49) | 49.380 (0.405) |

The PTY is a pseudo-terminal with a reader thread, not an interactive human terminal; line discipline and reader scheduling dominate and these figures should not be treated as rendering latency. The C++ stream `cout` modes have different internal buffering than stdio. fmt and `std::println` references rely on their own library buffering and process-exit behavior, so they are not synchronous-flush equivalents of C/D. The exact comparison with identical explicit flush is C versus D; observed mutex overhead changes sign across destinations and is within scheduling/runtime noise. No synchronized multi-thread timing matrix was collected for A/C; B/D's mutex establishes only Vix-call exclusion. A separate correctness test below exercised concurrent output.

`strace -c -e trace=write,writev,fsync,fdatasync` at 20,000 lines reported syscall counts: A 50 writes, B 50, C 20,001 writes, D 20,001 writes, printf 49, default cout 49, endl 20,000, fmt 49, and `std::println` 49. None issued `fsync`/`fdatasync`. Thus `fflush` drains the C library buffer to the OS interface, but it does not ensure durable storage or that a pipe reader/application consumed the bytes. Raw strace files are `syscalls-*.txt`; this strace run needed the host ptrace permission because the sandbox denies ptrace.

The four variants use a fixed 1 KiB per-call stack buffer and stream larger lines in chunks. A separate run with eight threads emitted 40,000 short records plus eight 256 KiB records; parsing verified all short records and each large record remained complete and contiguous among Vix calls. This establishes mutex serialization for D's entire formatting/write/flush interval and B's formatting/write interval in this fixture. It does not establish ordering with `printf`, C++ streams, direct descriptors, other processes, or writes performed outside Vix. Buffered A can interleave large calls because chunks are separate writes. Per-call flush in C does not itself serialize multiple writes of a large line. D is the only tested mode combining whole-call exclusion and a per-call stdio flush.

### Minimal-consumer costs

Standalone consumers were separately compiled with `g++ -std=c++20 -O2 -DNDEBUG -Wall -Wextra -Werror -ffunction-sections -fdata-sections -Wl,--gc-sections`; each prints one literal line through the variant. `consumer_min.cpp` is the common private source and `MODE=0..3` selects A-D. Executable sizes are ELF file byte counts; “stripped” is `strip` of the same executable. Allocation counts come from Valgrind Memcheck and include C++ runtime startup; stack numbers come from GCC `-fstack-usage` at `-O2`.

| Variant | unstripped / stripped bytes | text / data / bss bytes | static candidate stack bytes | allocations on one-call run | compile median (7 runs) |
| --- | ---: | ---: | ---: | --- | ---: |
| A | 16,048 / 14,464 | 1,723 / 600 / 16 | 288 | 1 allocation, 4,096 bytes | 0.33 s |
| B | 16,600 / 14,560 | 2,580 / 672 / 72 | 304 | 2 allocations, 77,824 bytes | 0.43 s |
| C | 16,096 / 14,464 | 1,835 / 608 / 16 | 288 | 1 allocation, 4,096 bytes | 0.36 s |
| D | 16,640 / 14,560 | 2,689 / 680 / 72 | 304 | 2 allocations, 77,824 bytes | 0.51 s |

For this minimal consumer, the mutex-associated marginal unstripped file size is 552 bytes for B−A and 544 bytes for D−C; stripped delta is 96 bytes for each pair. The flush-associated delta is 48 bytes unstripped for C−A and 40 bytes for D−B; both strip to equal file size. These are linked executable deltas for this compiler/build and tiny program, not universal ABI or header-cost guarantees. Mutex runtime allocates in the runtime during first use, hence Valgrind's extra 73,728 bytes; this allocation is not per-call retained growth. Candidate has no per-call dynamic buffer allocation in this one-line workload. The 1 KiB `std::array` is present in the static stack frame, while GCC reports 288/304 bytes as maximum stack usage after optimization; the compiler can elide unused buffer capacity in this tiny literal-only consumer. It does not bound stack for recursive containers or arbitrary formatting.

Isolated build commands: compile `consumer_min.cpp` four times with `-DMODE=0`, `1`, `2`, and `3` and the flags above. Seven sequential compile wall-time samples per mode are in `compile_times.json`. Paired include-only TUs used the same compiler/options: empty TU median 0.02 s, `<cstdio>` median 0.03 s, `<vix/standard.hpp>` median 1.64 s, and candidate TU median 0.28 s. The last is the standard library header load plus candidate implementation; this synthetic private prototype does not include Standard's public umbrella. Timings are rounded to 10 ms by `/usr/bin/time`, highly sensitive to filesystem/compiler cache and not a marginal compiler-front-end cost model. No C++23/fmt dependency is present in candidate consumers.

### Failure-path and signal evidence

The prior `/dev/full` test showed a buffered write can appear successful until the explicit final `fflush`, which then returns an error. The new modes propagate `fwrite` and `fflush` failure as process status in the harness; because the OS may accept a prefix before a failure, already-written bytes cannot be retracted. A successful `fflush` means the C stream handed buffered bytes to its underlying write operation, not that storage is durable or a pipe/terminal consumer received them.

Broken-pipe behavior was not separately rerun in this matrix. On POSIX, writing a closed pipe can raise `SIGPIPE` and terminate the process before a stdio error return unless the application changes signal handling. A library should not silently install process-wide signal policy. Any future contract must state that application signal disposition governs this case; `Result<void>` cannot report an error if the process is terminated by the default signal action. Windows console behavior and WASI libc pipe/flush behavior were not measured. No claim is made about native portability from these Linux experiments.

### Experimental recommendation from the measured costs

For calls that return success only after an explicit flush, the benchmark's flush cost is substantial: on `/dev/null`, C is roughly 14.5× slower than A and D roughly 15× slower than B; file output shows about 25× versus A/B. The mutex-only difference is small and inconsistent across destinations, while it provides an actual whole-call guarantee among Vix callers. So if contiguous Vix calls are a required guarantee, the measured evidence favors the mutex; if buffered acceptance is the documented completion point, avoid an unnecessary flush. A flush does not equal durable or downstream delivery. These measurements do not decide the public error-return ergonomics or the operation's suitability for Standard; they provide the requested implementation costs. All artifacts remain private and ignored.
