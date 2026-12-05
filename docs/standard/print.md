# Print

`#include <vix/Print.hpp>` provides one C++20 function, `vix::print`, on qualified native Linux x86_64/ARM64 with glibc, Windows x86_64 with MSVC, and macOS x86_64/ARM64. It is also included by `<vix/standard.hpp>` on those targets. Print is currently unavailable on Android and WASI; direct inclusion produces a compile-time diagnostic. Linux musl and other targets have not been qualified for Print.

```cpp
#include <vix/Print.hpp>
#include <vector>

vix::print("Hello, world!");
vix::print("Age:", 25);
vix::print(std::vector<int>{1, 2, 3});
vix::print();
```

Arguments are separated by one space and followed by a newline. Strings are literal, without format-string interpretation. Booleans are `true` and `false`; numeric conversion uses locale-independent C++20 `std::to_chars`. Top-level characters are literal. Containers use brackets and comma-space separators. Strings and characters inside containers are quoted; ASCII control characters, quotes, and backslashes are escaped. A null C-string pointer renders as `<null>` (quoted inside a container).

Supported scalar types are `bool`, `char`, standard signed and unsigned integer types other than `wchar_t`, `char8_t`, `char16_t`, and `char32_t`; `float`, `double`, `long double`; `std::string`, `std::string_view`, char arrays, and nullable `char*`/`const char*`. Supported containers are `std::vector`, `std::array`, `std::deque`, `std::list`, `std::initializer_list`, and `std::span`; vector/deque/list require the default allocator. Elements must themselves be supported. Arbitrary ranges and custom types fail compilation. Container nesting is limited to 16 levels. A non-null C-string pointer must reference a valid null-terminated string.

`print` returns a non-nodiscard `bool`. `true` means the C stdout stream accepted all bytes without an error detected during that call. The function does not flush stdout. It cannot report a later flush failure or guarantee durable storage or downstream consumption. Ignoring the result is allowed but hides immediate failures. On failure, a prefix may already have been written; output is never silently truncated.

A fixed 1 KiB staging buffer keeps internal output memory bounded while allowing arbitrarily long finite values through chunked writes. All Vix Print calls share a mutex for complete-call contiguity, including calls from separate translation units. Calls through other output facilities are outside this synchronization guarantee. Inputs must remain valid for the call; concurrent mutation of a printed container is unsupported. The process's existing signal policy, including POSIX `SIGPIPE`, remains in force.

Performance depends on workload and destination. Reproducible measurements and platform qualification evidence are in [the engineering report](../engineering/vix-print-final-qualification.md).
