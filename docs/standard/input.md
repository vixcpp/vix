# Input

`<vix/Input.hpp>` and `<vix/standard.hpp>` expose one function name on qualified native Linux, Windows, and macOS targets. This header is unavailable on Android and WASI because prompt synchronization uses Print's native output mutex. Runtime qualification is limited to the platforms recorded in the engineering report.

```cpp
#include <vix/Input.hpp>

auto line = vix::input();                 // Result<std::string>, complete line
auto name = vix::input("Name: ");         // prompt, then complete line
auto age = vix::input<int>("Age: ");      // prompt, then one token
auto word = vix::input<std::string>();   // one token
```

Untyped calls read a complete line. Explicitly typed calls read one ASCII whitespace-delimited token. Supported types are `std::string`, `short`, `int`, `long`, `long long`, their unsigned counterparts, `float`, and `double`. Character types, `bool`, `long double`, cv-qualified types, and custom types are rejected at compilation. Floating-point Input requires a standard library with floating `std::from_chars`; on tested macOS libc++ it is unavailable and instantiation reports a compile-time diagnostic. No locale-dependent conversion fallback is used.

Each call returns `Result<T>`. The `vix.input` error identities are: `end_of_input` (1), `invalid_syntax` (2), `numeric_range` (3), `read_failure` (4), `prompt_failure` (5), and `resource_limit` (6). Compare identities, not diagnostic text. Empty lines and numeric zero are successful values. Invalid tokens are consumed completely. The first following whitespace byte is preserved, so a line read immediately after a numeric token ending in newline returns an empty line. A partial final line is returned at EOF; a subsequent call reports end of input. CRLF removes its CR; a bare CR remains.

Integer parsing is decimal and checked, with an optional leading minus on signed types. A leading plus is invalid. The whole token must be valid; trailing junk fails. Floating parsing uses the standard C++20 `from_chars` grammar and requires full-token consumption. No input error triggers an implicit retry or default value.

Lines and string tokens retain at most 1 MiB. Float tokens retain at most 256 bytes. Integer tokens have no arbitrary length limit and use bounded parser state. On a resource limit, Input drains the rest of the line or token and returns `resource_limit`; draining can take unbounded time. The CR in a CRLF sequence counts toward the line limit before normalization. If the stream fails during draining, Input reports `read_failure` and makes no recovery promise. No value is silently truncated.

An explicit prompt is written literally and flushed before Input waits, including an empty prompt string. The flush can reveal a previously delayed stdout failure, reported as `prompt_failure`. Nonprompt Input does not flush earlier Print output. Input calls serialize against one another; prompt output shares Print's mutex only while writing and flushing, so Print can progress while Input waits for stdin. Input does not coordinate buffering with `std::cin`, `scanf`, or other external stdin readers. Applications should give one reader ownership of stdin rather than interleave those facilities.

Allocation exhaustion during line or string-token growth follows Standard's process-termination policy in both exception-enabled and exception-free configurations. The returned resource-limit identity covers the documented byte caps, not heap exhaustion.
