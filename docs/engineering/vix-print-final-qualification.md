# Vix Print final candidate qualification

Baseline: `e0d2866bbd0ed8ebc46d45ba0ab6b87f299dfbe3` on `next`. The implementation is staged privately at `standard/experimental/include/vix/Print.hpp` with its own CMake tests. It is outside `standard/include/`, `standard.hpp`, and all install/export rules. This is **Linux x86_64 candidate evidence**, not approval to install the header or a cross-platform support claim.

## Final proposed contract

`bool vix::print(const Values&...)` is the only proposed function. It separates arguments with one space, appends a newline, writes literal strings, renders booleans as `true`/`false`, and converts numbers with locale-independent C++20 `to_chars`. Ignoring the non-nodiscard return is warning-free. A `true` return means the C stdout stream accepted the bytes without an error detected by the call. It does not imply `fflush`, durable storage, or downstream consumption. Ignored failures are invisible to the caller; delayed flush errors are outside this return value. A failed call can have written a prefix. The library does not change `SIGPIPE` or other process-wide signal policy.

All Vix Print calls share a mutex held across formatting and chunked output, including calls from different translation units. External stdout users are not serialized by that mutex. Callers must keep referenced inputs alive and must not mutate containers concurrently. The supported container set is `std::vector`, `std::array`, `std::deque`, `std::list`, `std::initializer_list`, and `std::span`; vector/deque/list use the default allocator. Elements must themselves be supported. Arbitrary ranges, custom iterator views, and infinite sequences are rejected at compile time. This avoids user-defined iterator callbacks while the mutex is held. Nested containers stop at 16 levels with `false`; a prefix may already have been output. There is no total-output-byte cap and no silent truncation. A non-null C-string pointer must designate a valid null-terminated byte string; null pointers render as `<null>`.

The `Writer` owns a fixed 1,024-byte stack staging array, writes in chunks, and does not allocate an output buffer or configure stdout. On local GCC x86_64, `sizeof(Writer) == 1,048` bytes and `-fstack-usage` reports 1,376 static bytes for `print("Age:", 25)`. Output of 2,097,169 bytes plus newline passed. The nesting bound limits recursive stack growth; no arbitrary total-byte bound remains. Standard stays independent of other Vix domains and third-party libraries.

## Local execution evidence

Linux x86_64, GCC 13.3.0, Clang 17.0.6, C++20. The final focused CMake Debug and Release configurations built with `-Wall -Wextra -Werror -pedantic`; each passed 3/3 CTest cases. Release tests retain active assertions. Compile-fail configure probes rejected a custom type and unbounded `std::views::iota(0)` with the intended diagnostic. Tests cover exact bytes, percent literals, numeric boundaries and finite double round trips, empty and nested containers, each named finite container category, `std::span`, vector<bool>, 16-level success and 17-level rejection, >2 MiB output, large C strings, ten four-thread complete-call repetitions, and five two-translation-unit concurrent repetitions. Linux-only checks covered immediate `/dev/full` failure, delayed flush failure after `true`, and broken pipe under both the default SIGPIPE disposition and a test-only ignored disposition. The library changed neither disposition. The final ASan/UBSan build compiled with `-fno-exceptions`; separate ordinary GCC and Clang compilations with `-fno-exceptions -Werror` also passed.

The final GCC ASan/UBSan CMake build and its 3/3 CTest cases passed outside the ptrace-restricted sandbox; LeakSanitizer was enabled and reported no findings. The full public-output Python checks also passed against that sanitizer build. An initial in-sandbox LeakSanitizer attempt could not start under ptrace; it is superseded by the successful unrestricted run. Valgrind Memcheck on the isolated minimal consumer reported 2 allocations, 2 frees, 77,824 allocated bytes, 0 bytes retained at exit, and 0 errors. These measurements include C runtime stream setup and do not imply a zero-allocation process.

An ordinary Vix SDK was freshly built and installed with Network disabled. Its existing Files/Process/Concurrency external consumer configured, built, and ran successfully. The installed prefix has no `vix/Print.hpp`, as intended. The private candidate's standalone header, cross-translation-unit, and compile-fail checks are in `standard/experimental/`; no public SDK Print consumer can be run until installation is approved.

## Changed-cost sample

After removing the total-byte check, a five-run local `/dev/null` benchmark of 50,000 `Age: N` lines used GCC 13.3.0 `-O3 -DNDEBUG`, default stdout buffering, identical checked bytes, and one final flush:

| Implementation | Raw nanoseconds | Median |
| --- | --- | ---: |
| Final candidate | 3,683,703; 3,042,511; 3,043,737; 3,014,733; 3,034,783 | 3.043 ms |
| Earlier narrow variant B | 2,252,094; 2,037,767; 2,099,916; 2,166,796; 2,162,857 | 2.163 ms |

The full candidate was about 1.41× the narrow prototype for this one workload. This is local throughput evidence, not a general performance guarantee. The isolated `-O2` consumer compiled in 0.82 s in one run; its unstripped binary was 16,696 bytes and stripped binary 14,568 bytes. An empty program on the same toolchain was 15,776 and 14,336 bytes, respectively. Prior broader destination and reference measurements remain in the accepted Print research report.

## Platform status and integration gate

The existing canonical CI workflow now builds and runs the private suite on Linux x86_64, Linux ARM64, Windows x86_64 MSVC, macOS ARM64, and macOS x86_64 runners. Android NDK jobs have a compile-only candidate target. The WASI Preview 2 job has an explicit exception-free compile probe; its outcome is recorded without blocking unrelated WASI Foundation tests. These jobs are **prepared but have not executed on this revision** because the commit has not been pushed. Thus native ARM64, Windows, and macOS runtime support is unverified. Android runtime behavior, WASI floating-point `to_chars`, stdout behavior, and threadless mutex behavior remain unverified. Neither Android compilation nor WASI compilation alone would establish runtime support.

Remaining blockers for public installation are hosted native results on all mandatory targets, a decision about unsupported-platform behavior (especially threadless WASI), and subsequent installed/relocated Print consumer validation. No public header, umbrella entry, stable target, or release artifact was promoted. No push was performed.
