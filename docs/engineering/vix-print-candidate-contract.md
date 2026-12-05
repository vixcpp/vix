# Vix Print private candidate: contract and verification

**Historical snapshot at commit `e0d2866`.** The corrected resource contract and current qualification status are in [vix-print-final-qualification.md](vix-print-final-qualification.md).

Status: **experimental, not installed or exported**. The accepted performance research is in [vix-print-research.md](vix-print-research.md), committed as `f334bd1`. Candidate code and tests are under ignored `.vix/print-candidate/`; no Standard umbrella or SDK target changes were made.

## Candidate contract

`vix::print(values...)` is the sole proposed function name. It accepts zero or more values, puts one space between arguments, and appends one newline. Strings are literal, booleans are lowercase, and numbers use locale-independent C++20 `std::to_chars`. The candidate returns a **non-nodiscard bool**, so ordinary ignored-result calls compile without warnings. `true` means all bytes were accepted by the C stdout stream without an error detected during this call. It does **not** mean the stream was flushed, data was durably stored, or a reader consumed it. A later flush can fail after `true`; callers that need a delivery boundary must manage and check that boundary separately. A write failure or limit returns `false`, possibly after a prefix was emitted. POSIX `SIGPIPE` remains under the process's existing disposition.

Supported values are bool; char; standard signed and unsigned integer types other than wide/Unicode character types; float, double, and long double where `to_chars` is provided; `std::string`, `std::string_view`, char arrays, nullable char pointers; and recursively supported C++20 input ranges. A top-level char is written literally. Range elements are comma-separated in brackets; strings and chars inside ranges are quoted and escape ASCII controls, quote, and backslash. A null C string prints `<null>` (quoted inside a range). Unsupported types fail with a named static assertion. There is no custom-type extension in this candidate.

Each call uses a 1,024-byte stack staging buffer and holds one portable mutex across the entire call, including chunked writes. A call is limited to 1 MiB of encoded output, including separators and newline; range nesting is limited to 16 levels. Limits fail explicitly without truncation. C-string scanning is bounded to 1 MiB plus a terminator check. The mutex coordinates Vix Print calls in this program, including across translation units; it does not coordinate external stdio, iostream, or native writes. No thread, global stdout reconfiguration, third-party dependency, or format parser is introduced.

## Executed checks

Linux x86_64; GCC 13.3.0 and Clang 17.0.6, C++20. `print_test.cpp` passed with `-Wall -Wextra -Werror -pedantic -fno-exceptions`: scalar boundaries, negative zero, infinities, NaN, minimum/denormal/maximum finite double round trips, empty and nested ranges, escaping, exact Writer limit, limit plus one, oversized C string, and nesting rejection. `public_test.cpp` and `run.py` passed with Clang under the same warning and exception settings: exact public bytes, literal percent text, large chunking, ten four-thread concurrent runs with 160 complete lines each, immediate `/dev/full` failure, deferred failure after successful buffered acceptance, and broken pipe with the test process ignoring `SIGPIPE`. The library did not change signal policy. A two-translation-unit link/run passed. An unsupported type failed compilation with the intended static assertion. GCC UBSan and Valgrind Memcheck passed with zero findings; the minimal consumer had two allocations and two frees (77,824 bytes total, from stream/runtime setup), with none retained at exit.

An ASan/LeakSanitizer run could not complete here: LeakSanitizer reported that the execution environment runs under ptrace and exited before test execution. This is a tooling limit, not a passing sanitizer result. Native Windows, macOS, Android, and WASI tools/runtimes were unavailable locally; their compilation and behavior remain unverified. The candidate was not installed or qualified as an SDK API.

## Marginal measurements

For 50,000 `Age: N` lines to `/dev/null`, using default stdout buffering, GCC 13.3.0 `-O3 -DNDEBUG`, equivalent bytes and one final flush, five run times in milliseconds were:

| Implementation | Raw runs (ms) | Median (ms) |
| --- | --- | ---: |
| Private candidate | 4.326, 4.281, 4.434, 4.428, 4.181 | 4.326 |
| Earlier narrow variant B prototype | 2.803, 2.715, 2.698, 2.516, 2.446 | 2.698 |

The candidate costs about 1.60× the narrow prototype on this workload. The prototype lacks the full representation and limit checks; this result is not a general performance comparison. Both produced identical bytes for the checked 100-line sample. Prior wider A/B/C/D and reference measurements remain in the accepted research report.

An isolated GCC 13.3.0 `-O2 -DNDEBUG` consumer compiling one `print("Age:", 25)` took 0.85 s versus 0.05 s for an empty program in single local runs. Unstripped binaries were 16,696 versus 15,776 bytes; stripped binaries were 14,568 versus 14,336 bytes. `size` totals were 5,563 versus 1,769 bytes. GCC's `-fstack-usage` estimated 1,376 static bytes for the specialized Print call. `strace -c -e write` observed one write syscall for the minimal consumer at normal process exit. These are isolated local samples, not cross-platform guarantees.

Reproduce the focused suite from the repository root:

```sh
g++ -std=c++20 -O2 -Wall -Wextra -Werror -pedantic -fno-exceptions -I.vix/print-candidate/include .vix/print-candidate/tests/print_test.cpp -o .vix/print-candidate/print_test
.vix/print-candidate/print_test
clang++ -std=c++20 -O2 -Wall -Wextra -Werror -pedantic -fno-exceptions -pthread -I.vix/print-candidate/include .vix/print-candidate/tests/public_test.cpp -o .vix/print-candidate/public_test
python3 .vix/print-candidate/tests/run.py
```

This candidate is ready for contract review, not public promotion. The unresolved questions are whether the bool buffered-acceptance contract is acceptable for Standard, whether these exact representations and limits are desirable, and native portability.
