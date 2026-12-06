# Vix diagnostics Phase 5A: production foundations

Status: **internal foundations implemented for review; command migration has not begun.** Linux x86_64 execution evidence is recorded below. Windows implementation has source coverage but no native execution evidence. The catalog and visual format remain provisional.

## Scope and architecture

This work follows the [architecture audit](vix-diagnostics-architecture-audit.md), [convergence research](vix-diagnostics-convergence-research.md), [semantic contract](vix-diagnostics-semantic-contract.md), and [experimental validation](vix-diagnostics-experimental-validation.md). It preserves existing command routes, specialized interpreters, domain issue types, Standard `Error`/`Result`, and the established `process::execute` behavior.

```text
child process -- Engine process::observe (opt in; separate streams/status)
                    | retained evidence and stream callback
                    v
existing specialized parsers / domain-owned issues / sanitizer evidence check
                    | future command adapters (not yet implemented)
                    v
CLI-internal Diagnostic + provisional Catalog --> present_diagnostic --> stderr sink
```

Engine owns process capture and has no CLI diagnostic dependency. The CLI-internal [semantic model](../../modules/cli/include/vix/cli/diagnostics/Diagnostic.hpp), [catalog](../../modules/cli/include/vix/cli/diagnostics/Catalog.hpp), and [renderer](../../modules/cli/src/diagnostics/Presentation.cpp) separate data, code assignment, and presentation. The model keeps original domain codes, claim basis, origin, optional coordinates, related locations, notes, help, and references to evidence; it does not embed raw logs. Process exit status is separate from severity. `DiagnosticBatch` marks bounded results incomplete rather than claiming an exact omitted count.

## Provisional diagnostic catalog

Inventory of current source families: compiler/parser and linker handling; runtime and sanitizer interpretation; build system and CMake failures; manifest/TOML issues; package and Registry issues; toolchain failures; and CLI argument validation. The existing domain identities remain authoritative. The current table assigns generic fallbacks `C0000`, `L0000`, `R0000`, `B0000`, `M0000`, `P0000`, `G0000`, `T0000`, and `A0000`, plus `C0001` missing header, `C0002` syntax error, `L0001` unresolved symbol, and `M0001` TOML syntax. Each entry has a category, semantic identity, description, and documentation reference. These **13 codes are provisional**, including their numbering. No precise code is assigned to an insufficiently classified backend message; it uses its category fallback. The uniqueness test checks identities, category letters, five-character code syntax, description and reference presence, and duplicate codes. Human approval is required before publication; after publication, codes must not be reused for different meanings. There is no explain command.

## Renderer examples

The C++ renderer accepts semantic data and an `ostream`; it does not parse evidence. These are exact golden outputs from `DiagnosticFoundationsTests.cpp`:

```text
error[C0002]: expected primary-expression
  before ';'
  --> main.cpp:12:9
   |
12 | int x = ;
   |         ^
  = related (candidate): candidate declared here
  --> header.hpp:4
  = note: type mismatch
  = help: check the expression
  = evidence: build.log @20 +80 (incomplete)
```

```text
error[C0000]: backend rejected translation unit
  --> generated.cpp:8
```

The second example has an unknown column and no caret. The captured UBSan coordinate remains `main.cpp:2:59`, not column 1. A caret appears only for a reported, verified byte column in an ASCII source excerpt; inferred locations, tabs, Unicode, unavailable source, and unverified column conventions do not receive a precise caret. Control bytes in titles, paths, and excerpts are escaped. On terminals, color is used only when supported; `NO_COLOR` overrides even forced color, and redirected output is plain. The colored golden begins `\x1b[1;31merror[C0002]\x1b[0m: ...`; the test compares the full colored output byte for byte. The format is intentionally still reviewable.

## Bounded parsing and measured cost

The existing GCC/Clang parser remains the production parser. Its new opt-in `parse_bounded()` checks numeric coordinates and caps its input at 1 MiB, individual lines at 8 KiB, retained findings at 64, messages at 4 KiB, raw excerpts at 8 KiB, and include frames at 16. It marks incomplete results. The old `parse()` retains its existing behavior, including its historical unknown-column convention, so no command output changes yet. The semantic batch separately caps findings at 64 and per-finding related items, notes, help, and evidence references at 16 each, with 4 KiB text atoms. These are internal provisional limits, not public diagnostic guarantees.

Measured on Linux x86_64 with GCC 13.3.0, three repetitions per mode; raw samples are in `.vix/diagnostics-research/phase4/phase5a-parser-measurements.json`. The ordinary workload repeats a captured syntax log 1,000 times. The pathological workload parses 10,000 diagnostic lines three times. Times below are ranges across repetitions.

| Workload and parser | Findings retained | Wall time | Max RSS | Cumulative `new` bytes |
| --- | ---: | ---: | ---: | ---: |
| Ordinary legacy | 1,000 | 0.0757–0.0822 s | 4,076–4,208 KiB | 31,934,171 |
| Ordinary bounded | 1,000 | 0.0752–0.0754 s | 4,104–4,220 KiB | 31,934,171 |
| 10,000-line legacy | 30,000 | 0.249–0.262 s | 36,404–36,432 KiB | 445,428,207 |
| 10,000-line bounded | 192, incomplete | 0.0020–0.0035 s | 4,960–5,016 KiB | 3,735,567 |

Valgrind Massif, one pathological parse, sampled maximum heap plus allocator overhead of **34,951,992 bytes** for legacy and **1,713,088 bytes** for bounded (`phase5a-massif-summary.json`; raw Massif files alongside it). Cumulative allocated bytes are not peak live memory; RSS includes process and allocator state. The benchmark gives the parser an already materialized `std::string`, so a future route must pair bounded parsing with bounded evidence capture. Retention limits never imply a precise count of omitted errors.

## Process capture foundation

Engine [Process.hpp](../../modules/engine/include/vix/engine/Process.hpp) now exposes an opt-in internal `observe` operation with independent stdout/stderr evidence, byte counts, process ID, exit code, POSIX signal, capture completeness, evidence completeness, and sink-closure state. Existing merged `execute` callers are unchanged; `mergeStdErr` remains intentional when requested. POSIX uses two pipes and `poll` to drain both concurrently, with pre-fork launch preparation and an unwind guard that closes descriptors and reaps the child. Windows uses two pipes and concurrent `ReadFile` threads, preserving separate stream identity and handling reader creation failure. The callback must return promptly and must not throw; a closed sink stops forwarding while pipes continue draining. No total order between independent streams is claimed.

Linux tests cover binary bytes, partial writes, 40 MiB simultaneous output, sink closure, blocked callback/release, incremental progress before exit, failed spawn, signal termination, and a descendant holding an inherited descriptor. The default drain array is 64 KiB per stream; retained evidence is capped at 16 MiB per invocation, while forwarded output remains uncapped. Three 40 MiB runs each (`phase5a-observe-measurements.json`): legacy merged capture had max RSS **69,112–69,236 KiB**; separate observation retained at 64 KiB had **3,860–3,940 KiB** max RSS and forwarded all 20,971,520 bytes of each stream; observation retained at 16 MiB had **28,032–28,324 KiB** max RSS. These are process RSS, not isolated capture allocations. The observer test includes no explicit cancellation/deadline mechanism; an inherited descendant that never closes its descriptors can keep observation open. This is a migration gate for interruptible command routes, not a claim of completion. Windows behavior requires native tests.

## Sanitizer evidence

The CLI-internal [destination](../../modules/cli/src/diagnostics/SanitizerEvidence.cpp) creates an absolute, owner-private per-invocation directory on POSIX and inspects only a report matching the observed child PID. It rejects absent, stale, mismatched, symlink, nonregular, wrong-owner, oversized, changed-during-read, and malformed artifacts. It caps retained report bytes at 16 MiB and finding references at 64, with explicit completeness. The directory is removed by its owner after inspection. A fake program that emits UBSan-shaped stdout and stderr and exits 7 produces no sanitizer finding. Two findings in a recovering UBSan report are retained. A filesystem timestamp-domain mismatch found in repeated tests was corrected by comparing report mtime against the directory's initial mtime; GCC recovering UBSan then passed 50/50 runs and Clang recovering UBSan 20/20. The final path normalization correction was followed by successful GCC and Clang recovering UBSan and GCC ASan integration runs.

Actual GCC and Clang ASan/UBSan report files were exercised. GCC TSan report discovery was exercised earlier; Clang TSan in this host exited with `unexpected memory mapping` and no report, correctly classified as runtime initialization failure rather than a finding. Apple Clang behavior is unverified. Windows returns `unsupported` until a native private-directory/ACL and runtime report mechanism is qualified; MSVC support is not claimed. A configured report destination gives operational correlation, not authentication against arbitrary same-privilege child code. The 16 MiB limit bounds inspection and retained memory, **not** the runtime's on-disk report growth before inspection. No production route uses this facility yet.

## Test execution and limitations

Linux CMake builds of CLI and Engine targets completed with **zero compiler warnings**. Focused CLI CTest: **6/6 passed** (new foundations and evidence tests plus compiler parser, runtime diagnostic, source-frame style, and compiler presentation regressions). Focused Engine CTest: **2/2 passed** (existing process and new observation tests). Strict UBSan-only builds of foundations, observer, and sanitizer evidence tests passed. AddressSanitizer/LeakSanitizer execution in this environment was blocked before test logic by `LeakSanitizer does not work under ptrace`; this is **not** recorded as a sanitizer pass. The report and raw captures remain local under `.vix/diagnostics-research/`. No Windows or macOS runtime qualification was available; POSIX results do not establish those platforms' behavior.

Reproduce the configured focused suites from the repository root with:

```sh
ctest --test-dir .vix/diagnostics-research/cli-tests --output-on-failure -R 'vix_cli_(diagnostic_foundations|sanitizer_evidence|clang_gcc_parser|runtime_diagnostics|compiler_diagnostic_presentation|code_frame_style)_tests'
ctest --test-dir .vix/diagnostics-research/engine-tests --output-on-failure -R 'vix_engine_process(_observation)?_tests'
```

The actual runtime report test was also run against the GCC 13.3.0 and Clang 17.0.6 recovering UBSan fixtures and the GCC ASan fixture using `vix_cli_sanitizer_evidence_tests <private-parent> <fixture-executable> <ubsan|asan>`. These fixtures and the complete raw measurement JSON are in `.vix/diagnostics-research/`; the test sources in `phase4/sanitizer-source/` are the reproducible inputs. The report does not infer sanitizer success from a successful compile.

## Required review before Phase 5B

1. Approve or revise provisional identities, numeric assignments, descriptions, and the visual format. Keep domain issue codes distinct from display codes.
2. Add adapters from native, external CMake, direct-source, manifest, package, Registry, and operational paths. Route each finding through exactly one renderer; preserve source stream identity and actual process status. Keep ordinary program stderr as ordinary output absent corroboration.
3. Define interruption and descendant-descriptor behavior for command routes that need cancellation; qualify Windows observation and sanitizer destination support natively.
4. Decide evidence storage and disk limits before enabling sanitizer report collection in commands. Preserve raw evidence without duplicate terminal dumps.
5. Run end-to-end route tests only after migration, including negative fake sanitizer output and source-location fidelity. Current production routes and renderers remain active and unchanged.

The work is left as local reviewable changes in the CLI and Engine submodules. Existing CLI local artifacts and the four accepted investigation reports were preserved. There is no public diagnostic API, no new CLI command or flag, and no command route currently invokes the new presentation path.
