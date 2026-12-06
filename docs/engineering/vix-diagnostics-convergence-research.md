# Vix diagnostics: Phase 2 convergence research

Date: 2026-12-06. Repository: canonical `next`, baseline `b0f6f4e8bd903db9103e6a01c9930c82ca90ab86`; CLI submodule source at `6295e51b782f8de7275af4c4b2b1f4e3fd42dd5f`. This report extends [the Phase 1 audit](vix-diagnostics-architecture-audit.md) without changing production code, contracts, formatting, command behavior, or tests. All new fixtures and exact byte captures are in ignored `.vix/diagnostics-research/`. The pre-existing untracked `modules/cli/.vix/` and all CLI source state were preserved.

## Evidence basis

Read `docs/VIX_CLI_CONTRACT.md`, `docs/VIX_CLI_CONTRACT_RESEARCH.md`, `docs/VIX_DEFAULT_DIAGNOSTICS_RESEARCH.md`, the Phase 1 report, diagnostic headers/implementations, process capture code, and Phase 1 raw captures. The CLI binary from the current local source is the Phase 1 build at `.vix/diagnostics-research/vix` (SHA-256 `7fb844bf0dbaf20f836e538dc61168903921995d3b9537df6e67e6f42f72cfbc`). `phase2_capture.py`, `captures-phase2.json`, `captures-phase2-verbose.json`, `captures-phase2-fake-ubsan.json`, `.stdout`/`.stderr` files, and `.backend.log` copies are the new exact evidence. `phase2_capture.py` uses isolated project fixtures, `XDG_CACHE_HOME` within `.vix/`, and `CCACHE_DISABLE=1` to avoid the host ccache's unwritable cache; it does not access an external registry. Each capture records exit code, both streams and whether it timed out. All Phase 2 fixture commands completed without timeout.

An appropriate standalone CLI test tree was configured in `.vix/diagnostics-research/cli-tests` with `cmake -S modules/cli -B .vix/diagnostics-research/cli-tests -G Ninja -DCMAKE_BUILD_TYPE=Debug -DVIX_CLI_BUILD_TESTS=ON`. Six diagnostic-related targets built successfully. `ctest --test-dir .vix/diagnostics-research/cli-tests -R '^vix_cli_(clang_gcc_parser|cmake_build_errors|code_frame_style|compiler_diagnostic_presentation|native_development_runtime|runtime_diagnostics)_tests$' --output-on-failure -j2` passed **6/6**, zero failures, 0.19 s reported total. The tree's CTest log remains under its ignored `Testing/Temporary/`. This is focused component evidence, not a full CLI or cross-platform qualification claim.

## Verified abstraction inventory

| Abstraction | Owns and depends on | Consumers and actual responsibility | Assessment |
| --- | --- | --- | --- |
| `CompilerError` (`include/vix/cli/errors/CompilerError.hpp`) | Value strings for file/message/raw and integer line, column, optional end column; no process evidence or source snapshot | `ClangGccParser`, `ErrorHandler`, `ErrorPipeline`, `CodeFrame`, compiler rules; runtime helpers also convert locations into it | Useful parsed compiler record. No severity, notes list, provenance, or confidence; `column=0` is possible but some producers substitute 1. Preserve its parser-facing role pending a richer presentation boundary. |
| `ErrorContext` (`include/vix/cli/errors/ErrorContext.hpp`) | Source-file hint, context string, full build log copied by value at `ErrorHandler.cpp:340` | Rule evaluation and source-frame printing | Context and evidence are mixed; `CodeFrame::printCodeFrame` explicitly ignores the context object. Avoid treating it as a universal diagnostic. |
| `ErrorHandler` (`src/ErrorHandler.cpp:260-445`) | Static build-log entry point; parses compiler errors, picks focused rule, linker/runtime/CMake fallback, deduplicates, renders to `std::cerr` | Direct-source and external CMake build routes | Valuable mature build interpretation. It also owns presentation policy and output, so making it the universal command entry would widen coupling. |
| `ErrorPipeline`, `IErrorRule`, `ITemplateErrorRule` (`src/errors/ErrorPipeline.cpp`, `include/vix/cli/errors/*Rule.hpp`) | Dynamically allocated ordered rule objects per constructed pipeline; matches `CompilerError`, `handle` prints directly | Focused compiler/template explanations | Preserve matching/interpretation knowledge. Current `bool handle` contract couples interpretation, rendering and sink. It cannot return structured notes or defer rendering without adaptation. |
| `BuildLocation`, `BuildCodeFrame`, `BuildDiagnostic` (`include/vix/cli/build/BuildStyle.hpp`, `src/build/BuildStyle.cpp:383-400,527`) | Paths, unsigned line/column, copied source lines, title/message/error/hint | CMake configure/build detectors such as `src/errors/build/CMakeBuildErrors.cpp:1453-1466` | Useful for CMake-specific summaries. `BuildLocation::valid()` tests only nonempty file, so line/column zero can coexist with a valid location. `BuildCodeFrame` stores lines but no explicit first-line index or source version. Preserve specialized interpretation, inspect rendering assumptions before reuse. |
| `BuildWarning` (`BuildStyle.hpp`, `BuildStyle.cpp:749-971`) | File/line/column, kind, symbol, message, hint, flag and raw warning | `BuildCommand.cpp:3078-3183`; external compiler warning summary on stdout | Separate warning pipeline has useful humanization and raw line. It need not be rewritten simply because it differs from error parsing. It has no relation to `CompilerError` notes or common severity. |
| `NativeDevelopmentResult` (`include/vix/cli/project/native/NativeDevelopmentRuntime.hpp:22-52`) | Exit code, plain diagnostic and output strings, native error enum, optional `ProjectError`, artifact path | `BuildCommand.cpp:5270-5292`, `RunCommand.cpp:1042-1071`, `TestsCommand.cpp:475-507` | Correctly carries native command outcome and domain code; does not carry parsed compiler/location or separate child streams. Native build logs and manifest issue location can be flattened into the string. Preserve outcome model; do not mistake `diagnostic` for a complete diagnostic object. |
| `RawLogDetectors` / `RuntimeCrashEvidence` (`include/vix/cli/errors/RawLogDetectors.hpp`, `src/errors/RawLogDetectors.cpp`) | Static string pattern checks, signal marker, linker heuristic, runtime rule dispatch and direct rendering | `ErrorHandler`, `RunCommand`, `TestsCommand`, direct-source `RunScript` | Useful classifiers and rules, but text provenance is weaker than the header comment suggests when streams are merged. Preserve genuine backend pattern knowledge; test provenance before classifying arbitrary user text. |
| Runtime rules and `RuntimeRuleUtils` (`include/vix/cli/errors/runtime/IRuntimeErrorRule.hpp`, `RuntimeRuleUtils.hpp`, `src/errors/runtime/*`) | `RuntimeLocation` path/line/column, source hint patterns, frame/file search, rendering helpers | ASan, UBSan, TSan and general runtime explanation | Some rules select meaningful descriptions/hints. `handle` writes to stderr and `RuntimeRuleUtils` also performs source resolution and code-frame rendering. Separation is possible, but existing rules do real work worth preserving. |
| `CompilerDiagnosticPresentation` (`include/vix/cli/errors/CompilerDiagnosticPresentation.hpp`) | Only shown/hidden counts; default first error, verbose all | `ErrorHandler.cpp:387` | Small, deterministic policy that can remain independent of the representation. It is not a renderer. |
| `CodeFrame` (`include/vix/cli/errors/CodeFrame.hpp`, `src/errors/CodeFrame.cpp:180-280`) | Reads current source file, expands tabs, crops long lines and draws caret on `std::cerr` | Compiler and runtime renderers | Reusable source presentation, but it owns file I/O and sink, and assumes integer column means a precise caret. An absent/unreadable/generated file simply produces no frame. Current file contents can differ from compiled contents. |
| `Style` / `Ui` (`include/vix/cli/Style.hpp`, `util/Ui.hpp`) | ANSI constants and direct stream functions; no semantic diagnostic | Command-local errors, status, hints, help, progress | Appropriate low-level UI helpers. They are not a semantic model. ANSI constants are unconditional, including redirected output. |
| Project and package issues | `ProjectError.hpp` enum; `TomlParser.hpp` `ParseIssue` has code/field/message/optional `ValidationLocation`; `Validation.hpp` `ValidationIssue` similarly; lock, resolver, content, installation and Registry issue types own specific codes/subjects/messages | Native preparation, install and package commands | Domain-specific identities and subject fields carry information a generic text error cannot replace. Some carry source locations that are lost only when lifted to `NativeDevelopmentResult.diagnostic`. Prefer adapters over rewriting these types. |

`BuildEvent`/`BuildLiveRenderer` represent live stage/progress events. They are not errors. Likewise child program stdout, progress, technical logs, and raw backend evidence are distinct from a user-facing diagnostic even if emitted through the same stream today.

### Responsibility and dependency map

```mermaid
flowchart LR
  CP[Compiler / CMake / linker output] --> Capture[Build capture and backend logs]
  Capture --> Parse[ClangGccParser / CMake detectors / RawLogDetectors]
  Parse --> Rules[ErrorPipeline / runtime rules]
  Rules --> Render[CodeFrame / BuildStyle / direct stderr]
  Native[NativeDevelopmentRuntime] --> NR[NativeDevelopmentResult]
  NR -->|raw diagnostic string| Style[Style error]
  NR -->|recognized runtime text| Rules
  TOML[TOML parser / validators] --> Issues[ParseIssue / ValidationIssue]
  Issues -->|first message only| NR
  Process[Engine process capture] -->|one output string + exit| NR
  Live[BuildEvent] --> LiveR[BuildLiveRenderer]
  LiveR --> Stdout[stdout/progress]
  Render --> Stderr[stderr/diagnostics]
```

The potential convergence seam lies **after backend evidence capture and specialized parsing**, but **before terminal rendering and command-local string flattening**. This is an assessment of current boundaries, not an approved `Diagnostic` class or API. Existing helpers already separate some work: `ClangGccParser` produces data; `CompilerDiagnosticPresentation` is pure policy; project/manifest issue types preserve codes and locations. Other interpretation rules currently print while matching.

## Exact causes and location fidelity

**UBSan column 59 → 1.** The debug capture contains the original prefix `.../main.cpp:2:59: runtime error: signed integer overflow`. `IntegerOverflowRule.cpp:132-145` calls `find_best_runtime_location`. That function in `RuntimeRuleUtils.cpp:394-454` skips every line without `#`; it therefore ignores this exact source-style prefix and selects the subsequent `#0 ... main.cpp:2` stack frame. `parse_location_at` (`RuntimeRuleUtils.cpp:132-168`) sets `int column = 1` when no column is present. `RuntimeLocation` itself defaults column 1 (`RuntimeRuleUtils.hpp:22-31`), with `valid()` checking only path and line. The rule converts that to `CompilerError` (`IntegerOverflowRule.cpp:146-158`, `RuntimeRuleUtils.cpp:522-533`); `CodeFrame.cpp:250-275` draws a caret at column 1. The precision is lost during runtime location selection/defaulting, not in ANSI formatting. The raw report was not lost: `VIX_LOG_LEVEL=debug` displayed it. Any future change needs to distinguish **known** column 59 from an **unknown** column; defaulting to 1 presents an invented precision.

**Manifest location loss.** `TomlParser.cpp:240-255,790-794` creates a `ParseIssue` with an optional TOML source region (source, line, column). `NativeDevelopmentRuntime.cpp:523-529` retains only `manifest.issues.front().message` in a `std::string diagnostic`; `BuildCommand.cpp:5290-5292` prints that string. The malformed manifest fixture rendered no file or line despite the lower-level issue type being location-capable. Whether this particular parser error carried a populated location was not inspected at runtime; the source path shows where such metadata would be discarded.

**Compiler notes and ranges.** `CompilerError` has only one primary location and optional inclusive end column. `ClangGccParser.cpp:600-805` sometimes appends template/instantiation notes to `raw`, and may remap a virtual/pending error to a note location, but notes are not modeled as separate related locations. In the real `std::vector<int>::push_back("wrong")` fixture, GCC's backend log contained candidate notes at `stl_vector.h:1281` and `:1298`; Vix's normal and `--verbose` views displayed primary errors and hints without those candidate notes. The original log was copied to `captures/external_template_verbose.backend.log`. Default presentation hid one additional parsed error; verbose showed both. A second fixture produced three primary errors; default showed one plus a hidden-count notice, verbose showed all three. These policies are functioning as coded, but related-note presentation is absent.

**Other location confidence.** `CompilerError`, `BuildLocation` and `RuntimeLocation` have no explicit provenance/confidence field. `BuildLocation::valid()` needs only a path, `RuntimeLocation::valid()` needs path and line. `RawLogDetectors.cpp:498-550` can choose the **last textual occurrence** of a linker symbol in the caller-supplied source file, a useful standalone heuristic that is not proof of the linker reference. In the external linker fixture, the caller supplies `CMakeLists.txt`, so no source frame was shown. `CodeFrame` opens current source text; generated/unavailable files produce no frame, and post-build source edits can make an excerpt stale. TSan has at least two conflicting access stacks; first usable frame selection (`RuntimeRuleUtils.cpp:394-454`) cannot express both. ASan allocation/free frames and template chains likewise remain raw-log context, not related semantic locations. A future presentation must not produce a caret when only file or line is trustworthy.

## Subprocess output ownership

```mermaid
flowchart TD
  Child[Child stdout + stderr + exit] --> POSIX[ProcessPosix / ProcessWindows]
  POSIX --> Result[engine::process::Result: output string, errorMessage, exitCode]
  Result --> Native[NativeDevelopmentResult: output, diagnostic, code, exitCode]
  Native --> Run[RunCommand]
  Native --> Test[TestsCommand]
  Native --> Build[BuildCommand]
  Run -->|ordinary output| O[CLI stdout]
  Run -->|style error or runtime rule| E[CLI stderr]
  Test -->|result.output| O
  Test -->|result.diagnostic| E
  Build -->|raw failure string| E
```

`engine::process::Command::mergeStdErr` defaults to true (`modules/engine/include/vix/engine/Process.hpp:35-54`). On POSIX, `ProcessPosix.cpp:250-278` duplicates the stdout pipe onto stderr when true; when false it uses two pipes, but `:340-380` still appends both reads into the same `Result.output`. `Result` has no separate stderr field or signal metadata; POSIX normalizes signals to `128 + signal` (`:179-190`). On Windows, `ProcessWindows.cpp:238-290` **always** attaches both standard handles to one pipe; it does not consult `mergeStdErr`. Thus the flag changes POSIX pipe mechanics but no current engine return type can preserve separate streams, and Windows has no corresponding false branch. These are source-level findings; Windows behavior was not executed here.

Native `execute` (`NativeDevelopmentRuntime.cpp:439-462`) leaves merge at the default and adds sanitizer environment options. `run_native_project` (`:985-1012`) appends captured child output to prepared output, derives a diagnostic from `errorMessage` or exit code, and preserves the normalized child exit. `RunCommand.cpp:1059-1071` recognizes sanitizer-shaped text only for a nonzero native result in a diagnostic mode; otherwise it prints a style error and forwards the merged output to CLI stdout. Phase 1's exit-7 fixture indeed put `PROGRAM_STDERR` and `PROGRAM_STDOUT` together on stdout while returning 7.

Native `test_native_project` (`NativeDevelopmentRuntime.cpp:1015-1080`) runs CTest through the same engine helper. On a failed CTest, it sets both `diagnostic` and `output` to `result.output`; `TestsCommand.cpp:499-506` writes output to stdout and prints the diagnostic again to stderr. The Phase 2 `smoke` fixture returned CTest exit **8**, with the full failure log on stdout **and again** inside `✖ native tests failed: ...` on stderr. This is an exact, reproducible duplicate. External CTest paths also use `mergeStdErr=true` (`TestsCommand.cpp:338-342,430-439`), but were not compared with the same test fixture here. Native `dev` delegates to `RunCommand::run_watched`; POSIX watch code in `RunScript.cpp:2550-2590` can inherit child streams, a separate path whose behavior was not exercised. Compiler and linker subprocesses also use captured strings; native command rendering does not reparse their content, whereas external CMake uses backend logs and `ErrorHandler`.

`RawLogDetectors::hasAuthoritativeRuntimeEvidence` (`RawLogDetectors.cpp:973-979`) accepts either signal evidence or recognized sanitizer-shaped text. The native engine result does not carry signal provenance, and native `RunCommand` passes an empty `RuntimeCrashEvidence`. A controlled program with **no undefined operation** only wrote `fake.cpp:2:3: runtime error: signed integer overflow` to stderr and returned 7. When built/run with `--ubsan`, Vix presented it as `runtime error: signed integer overflow`, with no ordinary program output, and CLI exit 7 (`phase2_fake_ubsan.py`, `captures-phase2-fake-ubsan.json`). The same text from a program returning 0 appeared unchanged on stdout and CLI exit 0. No UB was present in either source. This confirms that text from a failing program can be mistaken for sanitizer evidence; the mode plus nonzero status narrows but does not establish provenance. The separate attempted ASan-shaped fixture was inconclusive because this environment's LeakSanitizer terminated the process during that run; it is not used as proof of this behavior.

Ordinary child output, diagnostic evidence, rendered errors, progress, and technical logs therefore need distinct conceptual ownership. Preserving the child's actual exit status and raw bytes is necessary even if a friendly diagnostic is displayed. Merging streams before provenance checks makes arbitrary user stderr indistinguishable from tool output in the native path.

## New runtime observations

The exact captures include full paths and ANSI bytes; excerpts below remove ANSI only. `P2` abbreviates `/home/softadastra/vixcpp/vix/.vix/diagnostics-research/phase2-fixtures/`. `phase2_capture.py` records the full argument vector and working directory for every case.

| Fixture | Actual exit; streams | Developer-visible result and captured backend evidence |
| --- | --- | --- |
| External CMake compiler warning | 0; stdout only | `warning 1 compiler warning`, `main.cpp:1:18`, `unused variable: unused`, hint; then `Finished dev`. Warning has a separate success-path summary (`BuildWarning`), not `ErrorHandler` failure rendering. |
| Type mismatch | 1; stdout progress, stderr error | `error: invalid conversion from ‘const char*’ to ‘int’`, `--> P2/external/main.cpp:2:21`, source frame. |
| Template mismatch | 1; stdout progress, stderr error | `error: no matching function for call to ‘push_back(const char [6])’`, `--> ...:2:45`, hint; one more parsed error hidden by default. GCC candidate notes exist in copied raw backend log but are absent from rendered output. |
| Multiple compiler errors | 1; stdout progress, stderr error | First error at `...:1:22`; `2 more compiler errors hidden. Run with --verbose to see them.` Verbose rerun showed all three primary errors, without raw candidate-note rendering. |
| Missing header | 1; stdout progress, stderr error | `error: header file not found`, `--> ...:1:10`, excerpt and hint. |
| Linker failure | 1; stdout progress, stderr error | `link error: function has no implementation`, symbol `absent()`, hint, no inferred source caret. Raw linker log retained separately. |
| Successful external run with two program streams | 0; stdout `EXTERNAL_STDOUT\r\nEXTERNAL_STDERR\r\n`, stderr empty | External execution also coalesced program streams in this fixture. |
| Native registered test failure | 8; both streams populated | Full CTest output including `NATIVE_TEST_STDERR` and `NATIVE_TEST_STDOUT` was written to stdout and repeated inside a stderr failure message. |
| Malformed manifest | 1; stderr only | `✖ native build failed: Error while parsing table header: expected ']', saw '\n'`; no source frame. |
| Package requirement without lock | 1; stderr only | `✖ native build failed: package requirements exist but vix.lock is missing`; no network operation. |
| `vix install` with missing lock | 1; stderr only | `vix: install error 2 [P2/package/vix.lock]: install requires a valid current lock; lock state is 1`. Domain code becomes a numeric display, outside `ErrorHandler`. |
| Missing external C++ compiler | 1; stdout progress, stderr diagnostic | `error: compiler not found` and hint to install compiler or set `CMAKE_CXX_COMPILER`; CMake configure log copied. This used `CXX` set to a nonexistent path in an isolated new fixture. |
| Redirected output with `TERM=dumb`, `NO_COLOR=1` | 1; stderr only | Unknown-command text still contained two ESC sequences. `Style.hpp` constants are unconditional. This is a Linux pipe observation, not a Windows terminal claim. |
| Fake UBSan-shaped program text | 7; stderr rendered diagnostic | A program without UB printed a source-style `runtime error:` line; Vix classified it as overflow when the program failed under `--ubsan`. With exit 0 the same text passed through as ordinary stdout. |

Representative exact uncolored renderings (the raw files include ANSI):

```text
warning 1 compiler warning
  • main.cpp:1:18
    unused variable: unused
    hint: remove it or mark it [[maybe_unused]]
  hint: run vix build --warnings to view all warnings
```

```text
error: no matching function for call to ‘push_back(const char [6])’
--> P2/external/main.cpp:2:45
1 | #include <vector>
2 | int main() { std::vector<int> v; v.push_back("wrong"); }
  |                                             ^^^^^^^^^
hint: Check argument types, overloads, const qualifiers, and references.
1 more compiler error hidden. Run with --verbose to see them.
```

The second excerpt abbreviates the path only in this report; `captures/external_template.stderr` has the exact complete bytes. The native test duplication and fake UBSan case are preserved byte-for-byte in their `.stdout`/`.stderr` captures. No fixture timed out. The missing-compiler case is deliberately local and did not require package or registry access.

## Convergence alternatives

| Alternative | Preserved code and required change | Benefits and duplication risks | Information, dependencies, testing, performance, portability |
| --- | --- | --- | --- |
| **A. Reuse `ErrorHandler` as common entry** | Keep parser, rules, CMake detector, code frame. Route native build logs and perhaps native command strings into `printBuildErrors`. To cover manifest/package/runtime, expand its dispatch and input context. | Fastest path to native/external compiler parity. Risks making build-log heuristics responsible for unrelated domain errors and duplicating command-specific decision logic. | Native log strings are already available, so first parity step is feasible; flattened manifest locations, child stream identity, and signal provenance cannot be recovered by this entry point. It renders directly, complicating deterministic sink tests and nonterminal output. Regex/rule allocation cost stays roughly current and scales with log size. Windows compiler formats remain constrained by existing parsers. |
| **B. Shared semantic presentation boundary, specialized interpreters** | Retain `ClangGccParser`, `BuildWarning`, CMake detectors, project/package codes and runtime matching knowledge. Adapt rule output from direct `stderr` writes to data; separate evidence, classification, location confidence and rendering. Native and external build logs use the same compiler/linker interpreters where applicable. | Strongest basis for consistent presentation without rewriting proven parsers. Migration must avoid two concurrent renderers and duplicated text templates while rules are converted. | Can preserve raw bytes, exit, stream origin, related notes and location confidence if captured before flattening. More value objects/strings and possibly allocations; can use bounded summaries with raw log references rather than copying full logs repeatedly. Interpreter tests can assert data; renderer tests assert bytes. CLI-internal dependency direction is preferable to domain models depending on UI. Requires explicit POSIX/Windows stream policy and compatibility tests. |
| **C. Adapt existing representations at one presentation boundary** | Keep `CompilerError`, `BuildDiagnostic`, native result, issue types and most rule handlers; add adapters that normalize their outputs just before display. | Incremental and lower initial code churn; can consolidate style, sink and color behavior. But adapters around already-rendered strings or flattened native errors duplicate formatting/parsing and may conceal missing provenance. | Cannot reconstruct TOML location after `NativeDevelopmentResult` keeps only message, candidate notes after parser drops structure, or stdout/stderr after engine merges. Cheap adapters for structured issue types; expensive/reparse-prone for raw logs. Sink tests easier only where renderers return data. Cross-platform terminal decisions can be centralized, but platform capture differences remain. |

**Recommended direction for contract design:** investigate **B as an internal, incremental boundary**, using **C-style adapters only where existing types still retain the required facts**. Retain specialized parsing, warning humanization, CMake interpretation, domain issue codes, and established code-frame behavior until a concrete parity or fidelity test justifies adaptation. Native/external build parity could begin with the existing `ErrorHandler` logic, but A alone does not solve location provenance, native stream loss, or package identities. This is a direction for human review, not a frozen data model, public API, or authorization to implement.

## Decisions required before designing a contract

1. Which failures are Vix-owned diagnostics, and which are child-program output even when written to stderr or shaped like a sanitizer report?
2. Must child stdout and stderr be separately available for native run/test on all supported platforms? If so, what ordering and memory bounds are promised? POSIX and Windows engine behavior currently differ internally while both return one string.
3. What evidence establishes a precise location or caret: compiler-reported column, sanitizer source prefix, stack frame, textual symbol search, or source-pattern hint? How should unknown columns and related locations render?
4. Should raw backend logs be retained on every failure, and how should default/verbose/debug output reveal them without duplication or unbounded terminal output?
5. Which domain issue identities should remain stable machine-readable values across command boundaries, especially manifest, package, Registry and process errors?
6. What is the intended color and output-sink contract for redirected output, Windows consoles, CI logs, and user-selected verbosity?
7. What is the authorized direct-source cache-root policy? The public CLI contract excludes `--local-cache`, while the current direct path uses `HOME/.vix/cache/scripts`. Phase 2 could not execute direct-source compilation inside the project-only workspace without changing that policy or using an environment that permits the documented cache location.

This phase stops at evidence and architectural tradeoffs. Linux fixture observations do not qualify Windows behavior. No replacement class, public API or production correction is approved by this report.
