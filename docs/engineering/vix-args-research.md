# Vix Args: focused private evaluation

Baseline: `ff2f060668f0e5a817c44cc851dfa20ab868a430` on `next`. This is research, not a public Standard contract. The private prototype, tests, benchmark source, and raw CSV samples are in ignored `.vix/args-research/`. No installed header or Standard umbrella was changed. Existing CLI modifications were left alone.

## Architectural finding and proposed contract

Standard already uses C++20 and header-only value types. It has `std::span` and `std::string_view` available and does not need Process, Files, Input, or Print to read `argc`/`argv`. Direct `argv` access is sufficient for simple programs. `std::span<char *const>` provides a two-word, zero-copy view, but does not separate `argv[0]` or expose read-only string values: its pointers still permit character mutation. A private two-word `Arguments` wrapper adds precisely those conveniences without state or dependencies. Its constructor takes `(int argc, char **argv)` and performs no allocation, copying, or scan.

Proposed behavior: `args(argc, argv)` returns a borrowed view; `size()` and `empty()` describe only user arguments; `program()` returns `argv[0]` as `std::string_view` or an empty view for `argc == 0`; `operator[](i)` returns user argument `i`; forward iteration yields `std::string_view` values for `argv[1]` through `argv[argc-1]`. The iterator and each returned view are read-only interfaces. The view object is trivially copyable. Constructing it and querying its size are O(1); forming a `string_view` from a C string scans that argument to determine its length, so indexed access and iterator dereference are O(argument length).

Preconditions: `argc >= 0`; if `argc > 0`, `argv` and every `argv[i]` for `0 <= i < argc` must be non-null pointers to accessible null-terminated byte strings. `argc == 0` accepts null `argv` and ignores any non-null pointer. `operator[](i)` requires `i < size()`. The prototype asserts count, top-level pointer, and index preconditions in debug builds; release builds do not turn invalid metadata or an out-of-range index into a value. A production proposal should decide whether assertion-only diagnostics are appropriate before approval. The `argv` pointer array and pointed-to bytes must outlive the view and every returned `string_view`. External mutation is visible in future reads; reallocation, pointer replacement, or byte mutation can invalidate previously returned views. Concurrent external mutation needs caller synchronization. Embedded NUL terminates the represented argument.

The wrapper does not own arguments. It has no maximum argument count or argument-length policy beyond `int argc` and the host process environment. It does not parse options or capture `main` arguments implicitly. Windows narrow `argv` uses the C runtime's encoding behavior; UTF-8 is not guaranteed. Android and WASI applicability depends on their process startup/runtime contract; no runtime qualification was performed. The header itself uses only portable C++20 facilities and has no operating-system calls.

## Correctness checks

On Linux x86_64, GCC 13.3.0 and Clang 17.0.6 compiled the prototype test with `-std=c++20 -O2 -Wall -Wextra -Werror -pedantic`. GCC also built it with `-fno-exceptions`. Tests passed for zero count with null `argv`, only a program name, empty user argument, whitespace in an argument, a 100,000-byte argument, indexing, iteration, and external mutation of argument bytes and pointer slots. A separate debug executable rejected negative count, positive count with null `argv`, and out-of-range indexing through assertions (three expected `SIGABRT` outcomes). The iterator's `std::string_view` was passed directly to the existing `vix::print`; captured bytes were exactly `--print\ntwo words\n`. An ASan/UBSan/LeakSanitizer run passed with no findings outside the ptrace-restricted sandbox. The in-sandbox LeakSanitizer attempt failed because LSAN cannot run under ptrace; it was not counted as a pass.

## Small cost comparison

Host: Intel Core i7-8650U, Linux 7.0.0 x86_64, GCC 13.3.0, `-std=c++20 -O2 -Wall -Wextra -Werror -pedantic`. The construction and iteration benchmark used 20 user arguments of 29 bytes each. Five repetitions were recorded per case in `timing.csv`; values below are medians in nanoseconds per collection construction or per traversal of all 20 arguments. View cases ran 200,000 loops; vector construction ran 50,000 loops. The iteration benchmark preconstructed the vector outside the timed loop. The checksum matched across all variants. Global `operator new` counters measured C++ allocations in the timed region.

| Representation | Object bytes | Construction ns | Construction allocations per call | Iteration ns / 20 args |
| --- | ---: | ---: | ---: | ---: |
| Direct `argv` | pointer 8 | 8.00 | 0 | 43.26 |
| `std::span<char *const>` | 16 | 11.83 | 0 | 48.38 |
| Private `Arguments` | 16 | 15.78 | 0 | 52.22 |
| `std::vector<std::string>` copy | 24 | 470.66 | 21 | 21.42 |

The vector's faster traversal reflects its cached string lengths; the borrowed variants construct `string_view` from C strings and scan for length. Vector construction copies and owns the bytes. The volatile escape used to prevent elimination contributes to the tiny construction timings, and the local CPU was not isolated. Treat single-digit nanosecond differences as directional, not a performance guarantee. The prototype's measured allocation count was zero; the vector made one storage allocation plus 20 string allocations per construction with these non-SSO arguments.

Minimal independent consumers were compiled three times each. The table gives median compilation time and resulting executable sizes. Raw samples are in `consumer_cost.csv`. All builds used the same flags and included only the headers needed by that consumer; the benchmark executable was not used for footprint claims.

| Consumer | Compile ms, median | Unstripped bytes | Stripped bytes | GCC `main` stack bytes |
| --- | ---: | ---: | ---: | ---: |
| Empty | 45.22 | 15,792 | 14,336 | 8 |
| Direct `argv` + `string_view` | 248.45 | 15,976 | 14,472 | 32 |
| `std::span` + `string_view` | 213.70 | 15,976 | 14,472 | 32 |
| Private `Arguments` | 354.90 | 16,024 | 14,472 | 32 |
| Copying vector | 406.02 | 16,600 | 14,568 | 96 |

Against the empty consumer, the Args executable adds 232 unstripped bytes and 136 stripped bytes; against the span consumer, it adds 48 unstripped bytes and zero stripped bytes. Its isolated compile median was about 141 ms above the span consumer in this ordered, three-run local sample. Header parsing, cache state, and machine load affect compile timings. These measurements establish a small binary and stack footprint; they do not establish broad build-time or runtime superiority.

Reproduce locally from the canonical repository with `python3 .vix/args-research/run.py`, `python3 .vix/args-research/check_invalid.py`, and `g++ -std=c++20 -O2 -Wall -Wextra -Werror -pedantic -Istandard/include .vix/args-research/test.cpp -o .vix/args-research/test`. Then run `.vix/args-research/test --print 'two words'`. The benchmark script retains raw CSV samples and `-fstack-usage` output in the ignored directory. It does not need any Vix domain library.

## Recommendation for design review

A tiny borrowed Args view is justified if Vix values the explicit exclusion of `argv[0]`, a named `program()` accessor, and read-only `string_view` iteration. The measured object and binary costs are small, while direct access or `std::span` remain adequate when those conventions are unnecessary. Keep it as a header-only view with no parsing, allocation, hidden capture, or global state. Before public approval, settle the assertion-only invalid-metadata and out-of-bounds contract and whether `argc == 0` should return an empty `program()` view. No public API was added in this research phase.
