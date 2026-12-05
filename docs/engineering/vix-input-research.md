# Vix Input: initial experimental evidence

Repository `next` baseline `2b99fa9d058ffb7300e33da2f7387057e3634b67`. No public Input implementation was added. The private benchmark and raw samples are in `.vix/input-research/`.

## Architecture and candidate contract

Standard is header-only and independent of Files, Process, and other domains. `Result<T>` and `Error` are already available in Standard; Print uses a C stdout stream and a call-level mutex. Files/Process operations are separate domain contracts. Conversion provides `from_chars` facilities in another module and cannot become a Standard dependency.

A candidate should distinguish a complete line from a whitespace token. The proposed zero-argument `input()` is naturally a line read; typed `input<T>()` needs a specified token rule. Returning `std::optional<T>` loses the distinction between EOF, invalid syntax, overflow, and I/O failure. A `Result<T>` plus distinct error identities can represent those outcomes, but EOF needs an explicit representation, such as `Result<std::optional<T>>`; this is a design question, not an approved API. Invalid input must not become a default value or trigger implicit retry.

A prompt must be written and explicitly flushed before waiting for interactive input. That flush may discover a delayed Print failure. An Input implementation must not hold Print's output mutex while blocked on stdin. Mixing C stdio input with `std::cin` after either has buffered bytes is unsafe without a shared ownership rule; switching line and token modes inside one reader needs explicit unread-byte state.

## Measured integer baseline

GCC 13.3.0, C++20 `-O2`, Linux x86_64. The private program reads equivalent signed decimal values and prints a checked 64-bit wrapping sum. Three repetitions per case; table gives median wall time in milliseconds, including process launch and transfer of identical bytes through a pipe. Modes: 0 default cin, 1 unsynchronized cin, 2 scanf, 3 getchar plus from_chars token, 4 64 KiB fread direct integer parser. Every mode produced the same sum. Raw nanoseconds and output are retained in `raw.json`.

| Count | cin | optimized cin | scanf | getchar/from_chars | fread/direct |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 2.510 | 2.197 | 2.013 | 2.001 | 2.102 |
| 100,000 | 22.692 | 7.222 | 8.807 | 6.269 | 6.871 |
| 1,000,000 | 183.365 | 57.030 | 69.962 | 30.368 | 19.544 |

Reproduce with `g++ -std=c++20 -O2 .vix/input-research/bench.cpp -o .vix/input-research/bench`; the adjacent raw file and generated input files contain the exact workload. This benchmark does not establish a safe Input implementation: its direct parser does not check overflow, and the getchar mode has no line/token mixing contract. A block-based fread reader may wait for more data on an interactive terminal or pipe; it should not be selected for interactive line input without a demonstrated prompt-response test.

## Checked private reader experiment

The private `reader.cpp` adds a character-oriented stdio reader, a 64 KiB `fread` variant, complete-line extraction, token extraction with one unread delimiter, `from_chars` conversion for signed/unsigned 64-bit integers and `double`, and explicit `ok`, `eof`, `invalid`, `range`, `io` statuses. It rejects valid numeric prefixes followed by junk. Integer conversion detects signed/unsigned overflow and underflow without changing the output value. It does not introduce a public API. Its string token is rebuilt per call, so this is a correctness prototype, not an allocation-optimized design.

`measure.py` passed 9 deterministic cases: empty line, CRLF line, UTF-8 byte preservation, empty-stream EOF, token-to-line transition preserving two spaces, signed minimum and unsigned maximum, signed/unsigned overflow plus floating range error, trailing-junk rejection, and a 100,000-byte line. In the mixed case `12  tail\n`, the token reader leaves the first space unread and the line reader returns the remaining `  tail`; this is a precise but potentially surprising contract. A typed token skips leading ASCII whitespace and retains exactly one following delimiter. The line reader strips LF and a single preceding CR, and returns a partial final line at EOF. Further design work must decide whether the token delimiter should be consumed and whether an empty final line is distinguishable from EOF.

Incremental pipe tests wrote `abc`, kept the producer open, then wrote newline. Character-oriented line reading and the prompt mode returned within a 400 ms observation window. The 64 KiB `fread` mode did **not** return before producer close. A pseudo-terminal test observed `Name: ` before input, then observed `ok 3` after `xyz\n`; terminal echo and CRLF were observed separately. Prompt flushing happened once before the blocking read, with no output mutex held. This only tests the private prompt, not integration with Print's mutex or failure behavior.

Five-run median timings for the checked reader on the existing million-integer workload, GCC 13.3.0 `-O2`, identical sum `18446744073709051616`:

| Reader | Pipe, ms | Regular-file stdin, ms |
| --- | ---: | ---: |
| Character stdio + checked `from_chars` | 44.973 | 40.084 |
| 64 KiB `fread` + checked `from_chars` | 27.698 | 27.968 |

Raw samples are in `checked-raw.json`. This comparison is fairer than the preliminary unchecked direct parser, because both checked readers validate complete tokens and range. The prior `fread/direct` baseline remains explicitly unchecked and should not be compared as an equivalent implementation. `time` reported 3,800 KiB peak RSS for one checked block-reader file run; the process includes C/C++ runtime allocations. `strace -c -e read` recorded 72 read syscalls for that run outside the ptrace-restricted sandbox. The private reader object contains a 65,536-byte byte array plus bookkeeping and needs a corresponding stack/ownership decision. One isolated GCC `-O2` compilation of this multi-mode experimental program took 0.94 s and used 98,436 KiB peak compiler RSS; the unstripped executable was 22,320 bytes. These are whole-program figures, not marginal API costs. Allocation count and marginal executable size remain unmeasured.

## Design review status

A single implementation has not yet met both interactive and bulk objectives. The character stdio variant satisfies the observed interactive progress but is slower in the measured bulk workload. The `fread` variant is faster for this workload and fails the open-producer line test. A private reader using C stdio also needs an explicit ownership rule for interleaving with `std::cin`, `scanf`, or any other stdin consumer, since each may retain unread bytes. `Result<std::optional<T>>` remains a plausible representation of success, EOF, and operational or parse errors, but would require a new Input-owned error identity policy and careful usability evaluation. No return type is approved.

The requested full matrix is incomplete: unsigned and floating throughput, large matrices, mixed-whitespace timing, invalid/truncated benchmarks, allocation counts, marginal binary size, Windows/macOS/Android/WASI toolchains and runtime, and line/token concurrency remain unmeasured. The current evidence is sufficient to reject naive large-block `fread` for interactive line input; it is not sufficient to select or approve a public Input primitive.

## Focused character-reader candidate

`candidate.cpp` is the private baseline. It uses C stdio's existing buffering and a shared mutex across each complete Input operation. Its portable path calls `fgetc`; a POSIX/macOS experiment holds `flockfile` once per operation and uses `getc_unlocked`. The latter is guarded in source and falls back to `fgetc` on other platforms. It does not configure global stdin buffering or add a private read-ahead buffer. Direct signed and unsigned integer parsing uses cutoff arithmetic, consumes the entire token before returning a syntax or range error, and leaves the next delimiter unread via `ungetc`. Thus an invalid token can be followed by another call predictably. The caller's numeric value changes only on success. A lone sign is invalid; a leading plus sign is currently invalid by policy. Floating conversion uses `from_chars` on a fixed 256-byte token buffer. Longer float tokens are fully consumed and return `limit`, without silent truncation. Lines are capped at 1 MiB in this prototype; the remainder of an overlong line is consumed and `limit` returned. These bounds require design approval; they are not public contracts.

Five exact-output checks passed for signed minimum/unsigned maximum, signed/unsigned/floating range errors, invalid trailing junk, a lone sign, and ordinary values. `12  tail\n` followed by a line read returned the two spaces and `tail`; the typed read preserved one delimiter. Both line and prompted-line reads completed after `abc\n` on an open incremental pipe. The pseudo-terminal returned a visible `Name: ` before input and completed after a newline. Twenty four-thread shared-FILE trials consumed exactly 10,000 tokens each with no duplicates or errors. This establishes call-level serialization in the private prototype; it does not qualify concurrent access by external stdin users. The input mutex is not Print's mutex, and the prompt path releases its own lock only after the read; it does not hold Print's mutex while waiting.

Five-run medians with GCC 13.3.0 `-O2`, same million signed integers and checked sum as the earlier experiment:

| Path | Pipe, ms | Regular file, ms |
| --- | ---: | ---: |
| Portable `fgetc`, checked direct integer | 47.159 | 55.182 |
| Operation-locked `getc_unlocked`, checked direct integer | 70.112 | 64.545 |
| Earlier `fgetc` plus allocated token and `from_chars` | 44.973 | 40.084 |

The operation-locked variant was slower in this build and is not selected. The earlier allocated-token variant was faster on the file workload; the direct parser's main benefit here is eliminating per-token allocation, not measured throughput. Five-run pipe medians for 100,000 values were 12.077 ms for unsigned integers and 18.844 ms for double tokens; their verified sums were `49950000` and `49975000`. Raw samples are `targeted-raw.json` and `typed-raw.json`. These are separate workloads, not equal-byte cross-type speed comparisons. No full matrix or competitive-programming superiority claim follows.

An isolated minimal direct-integer consumer compiled in 0.62 s with 85,444 KiB compiler peak RSS; an empty consumer took 0.06 s and 22,240 KiB. Unstripped binaries were 16,904 versus 15,776 bytes (1,128 marginal), stripped binaries 14,568 versus 14,336 bytes (232 marginal). `-fstack-usage` reported 96 static bytes for the integer parser and 64 for its minimal `main`; the line and floating paths have separate stack costs. Valgrind reported two allocations, two frees, 77,824 total bytes, zero retained bytes, and zero errors for the minimal reader, including C/C++ runtime initialization; no per-token allocation was observed in that isolated integer path. One million-integer file execution used 3,808 KiB peak RSS. `strace -c -e read` counted 1,051 read syscalls; the syscall measurement required execution outside the ptrace-restricted sandbox. These measurements are Linux x86_64 only.

## Contract recommendation and remaining gates

The minimal direction is one function name with line reading by default, typed whitespace-token reading, optional prompt text flushed once before blocking, and a result that distinguishes EOF, invalid syntax, range, read failure, prompt failure, and a resource limit. `Result<T>` with an Input-owned EOF identity gives a direct branch for every outcome; `Result<std::optional<T>>` treats EOF as successful absence but makes interactive examples require two checks. Both can preserve valid empty strings and zero. No return shape is approved. Input-owned identities would be needed without changing existing Result or Error semantics.

A typed read should skip leading ASCII whitespace, consume the complete token, and preserve the first following delimiter. A following line read therefore starts with that delimiter; if it is newline, the line result is empty. This avoids silent data loss but should be tested against user expectations before approval. External `scanf`, `std::cin`, or direct `read` calls can have their own buffering and cannot safely interleave with a Vix reader without explicit stream ownership. Prompt output must flush to establish visibility; a flush failure is a separate prompt-output outcome. Nonprompt numeric reads never flush stdout.

The portable `fgetc` baseline compiled with GCC 13.3 and Clang on Linux x86_64. No Windows MSVC, macOS, Android, or WASI native compilation/runtime was performed. `flockfile`/`getc_unlocked` are optional POSIX-like paths; floating `from_chars` availability on each required standard library is still unverified. The current prototype uses `std::mutex`; threadless WASI requires a separate availability decision. Long-line limits, concurrent prompt/output ordering, operational read-error injection, and exact error identity ownership remain design gates. This private candidate is ready for contract review, not public integration.
