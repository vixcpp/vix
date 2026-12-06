# Vix diagnostics Phase 5B: controlled production convergence

Status: **partial controlled migration; not final diagnostic qualification.** Baseline canonical commit: `b0f6f4e8bd903db9103e6a01c9930c82ca90ab86`. Implementation submodule commits: Engine `bdc12ba`, CLI `de919c9`. This report records Linux x86_64 execution. Windows and macOS jobs are prepared but have not run. No push or release action occurred.

## Architecture

The [Phase 5A foundation](vix-diagnostics-production-foundations.md) remains the single CLI-internal semantic model, provisional catalog, and `present_diagnostic` entry point. Engine provides process facts independently of CLI presentation. Standard `Error` and `Result` are unchanged. Specialized GCC/Clang parsing and native domain issue types remain in use. There is no universal parser.

```text
external log ─┬─ bounded GCC/Clang parse ──────┐
native build ─┘                                ├─ Diagnostic + catalog ─ renderer ─ stderr
native install structured issues ─ adapters ──┘
unrecognized build/runtime routes ─ existing owners
Engine observe ─ separate streams/status/bounded evidence; not in runtime routes yet
```

Implementation references: `modules/cli/include/vix/cli/diagnostics/{Diagnostic,Catalog,Presentation,IssueAdapters,SanitizerEvidence}.hpp`, `modules/cli/src/ErrorHandler.cpp`, `modules/cli/src/commands/BuildCommand.cpp`, `modules/cli/src/project/native/NativePackageInstallCommand.cpp`, and `modules/engine/src/Process{Posix,Windows}.cpp`. Focused executable tests are `vix_cli_diagnostic_foundations_tests`, `vix_cli_clang_gcc_parser_tests`, `vix_cli_native_package_command_runtime_tests`, `vix_cli_sanitizer_evidence_tests`, and `vix_engine_process_observation_tests`.

Recognized compiler/linker errors return immediately after shared rendering, preventing duplicate legacy output. `ErrorHandler::printBuildErrors` serves external CMake; native `vix build` calls the same bounded adapter for build failures. External build-log reads are capped at 1 MiB plus one byte, leaving complete raw logs in the backend directory. The extra byte makes incomplete parsing visible. Native `NativeDevelopmentResult` still retains merged output without a capture cap; that is an open gate.

## Provisional catalog

The 27 entries have unique codes, semantic identities, descriptions, and documentation references checked by C++ tests. `C/L/R/B/M/P/G/T/A0000` remain category fallbacks. These additional meanings are proposed from recognized rules and issue types; **all numbers are provisional** until human approval and must never be reassigned after publication.

| Codes | Established meaning and owner |
| --- | --- |
| C0001, C0002 | Missing header; narrow syntax cases. GCC/Clang parser and `HeaderNotFoundRule`. |
| C0003, C0004 | Type conversion; no matching overload. GCC/Clang output and related candidate notes. |
| C0005, C0006 | Unused declaration warning; undeclared name. |
| L0001, L0002 | Unresolved symbol; duplicate symbol. Existing linker rules; L0002 not migrated yet. |
| R0001–R0003 | ASan use-after-free, UBSan signed overflow, TSan race. Existing runtime rules; **inactive without corroboration**. |
| B0001, T0001 | Missing CMakeLists; missing compiler. Existing interpreters, not migrated. |
| M0001, M0002 | TOML syntax; missing manifest. Native parser/install route. |
| P0001, P0002 | Missing package lock; offline content unavailable. Native package issues. |
| G0001 | Invalid Registry directory. Registry issue. |

Unknown backend findings use the category's `0000` code with their original text. Assignment follows semantic predicates, never source-file or rule-registration order. Adapters retain the original `ParseErrorCode`, `NativePackageInstallIssueCode`, and `RegistryDirectoryErrorCode` in `domainCode`, plus package/Registry subjects and manifest field paths. No explain command was added.

## Exact presentation evidence

The renderer has severity and code headings, consistent `-->` locations, aligned gutters, source excerpts and underline ranges, verified inline labels, related roles and locations, ordered notes/help, and locationless output. Control bytes are escaped in every rendered text field, including evidence names. Carets require a reported non-inferred column and an ASCII excerpt whose byte alignment is verified. Unknown columns remain unknown. Source files are not reopened to fabricate a frame. Verbose mode can show evidence references; defaults stay concise. Tests compare exact plain and colored C++ goldens, including a multiline label and related source frame.

Actual redirected native CLI stderr for the syntax fixture (external differs only in its source path):

```text
error[C0002]: expected ‘,’ or ‘;’ before ‘return’
  --> /home/softadastra/vixcpp/vix/.vix/diagnostics-research/phase5b-fixtures/native-syntax/src/main.cpp:4:3
  |
4 |   return value;
  |   ^~~~~~
```

The actual pseudo-terminal file `.vix/diagnostics-research/phase5b-native-syntax.tty` starts with `\x1b[1;31merror[C0002]\x1b[0m:` and has the same diagnostic text with terminal CRLF. A malformed-manifest `vix install` emitted:

```text
error[M0001]: Error while parsing table header: expected ']', saw '\n'
  --> /home/softadastra/vixcpp/vix/.vix/diagnostics-research/phase2-fixtures/manifest/vix.toml:4:11
```

An offline install with a required absent lock emitted `error[P0001]` and a `subject: .../vix.lock` note, exit 1. Invalid install arguments emitted `error[A0000]`, exit 2. These are retained raw captures, not conceptual examples. `NO_COLOR` and redirected diagnostic output are plain; legacy progress output may still contain ANSI codes and is separately inventoried.

## Build-route execution

The offline private runner `.vix/diagnostics-research/phase5b_build_capture.py` generated native and external CMake fixtures and saved stdout, stderr, and actual exit codes. It used a workspace-local `CCACHE_DIR`; the first external attempt had failed before compilation because ccache's default path was read-only. The final 16 executions in `phase5b-build-results.json` gave:

| Fixture | Native | External | Shared semantic result |
| --- | ---: | ---: | --- |
| Syntax | 1 | 1 | C0002, reported 4:3, excerpt and underline |
| Missing header | 1 | 1 | C0001, reported 1:10 |
| Type conversion | 1 | 1 | C0003 |
| Undeclared name | 1 | 1 | C0006, reported location and established hint |
| Template overload | 1 | 1 | C0004 and C0003, compiler candidate notes with locations |
| Unresolved symbol | 1 | 1 | L0001; backend GNU/mold wording retained, no invented caret |
| Compiler warning | 0 | 0 | External `warning[C0000]` on stderr; **native remains raw on stdout** |
| Unused function warning | 0 | 0 | External `warning[C0005]` on stderr; **native remains raw on stdout** |

The template notes include reported `/usr/include/c++/13/bits/stl_vector.h` coordinates. The old specialized compiler rules and CMake/linker interpreters remain in source; the shared route reuses the mature parser and existing hint mapping. Some `ErrorPipeline` explanations are still legacy-only and require data-producing adapters before full semantic parity can be claimed.

## Capture, resources, and sanitizer evidence

Engine `observe` now accepts a C++20 stop token. Linux tests request stop after receiving `READY`; the child is retired with actual termination status and `interrupted=true`. After the direct child exits, a default one-second drain grace prevents inherited descendant pipes from blocking indefinitely; expiration sets `descendantPipeRetained` and marks capture/evidence incomplete. The synchronous sink callback must return promptly. Sink closure stops forwarding while draining continues. Legacy `execute` callers are unchanged. Ten repeated Engine observation runs passed after this change; its UBSan-only instrumented test passed.

Windows has corresponding source code using separate reader threads, `TerminateProcess`, bounded post-exit waits, and `CancelSynchronousIo`; **native execution is unavailable**. The existing canonical CI native matrix now has a focused CLI/Engine diagnostic step for Linux ARM64, macOS ARM64/x86_64, and Windows x86_64 MSVC. It has not run, and its remote gitlink reachability check will require accessible submodule commits before hosted execution. This task did not authorize pushing them.

Source review found that both Windows reader threads could update the shared evidence-completeness flag while the main thread applied the post-exit drain grace. That flag now uses atomic publication and is copied into the result only after reader joins. This removes the shared-result data race by construction; it is **not** a Windows runtime or ThreadSanitizer result. A sink callback that does not return can still delay observation, and a failed `CancelSynchronousIo` needs native qualification.

The sanitizer destination continues to reject stale, mismatched, symlink, malformed, oversized, and changed artifacts. Tests distinguish fake UBSan-shaped child stdout/stderr from per-invocation reports and retain two recovering UBSan findings. Phase 5A measurements remain applicable: on a 10,000-diagnostic log, sampled Massif peak heap plus overhead was 34,951,992 bytes for legacy parsing versus 1,713,088 bytes bounded; a 40 MiB two-stream observer forwarded all bytes while retaining only its configured 64 KiB or 16 MiB. These are peak-live/RSS measurements, distinct from cumulative allocated bytes. **The sanitizer runtime can grow its report on disk before inspection**; the 16 MiB inspection cap is not a disk quota. Runtime routes are not activated. A report path establishes operational correlation, not authentication against same-privilege child code.

## Test results and platform limits

- GCC 13.3.0 C++20 strict CLI/Engine builds completed with zero warnings. Clang 17.0.6 strict semantic-model/parser/renderer compilation and execution passed after correcting signedness warnings in control-byte loops.
- Focused CLI tests passed for parser, semantic foundations, sanitizer evidence, package issue adapters, runtime diagnostic, compiler presentation, and code-frame style. The issue adapter test verifies exact manifest output and package/Registry code and subject preservation.
- Five existing CLI contract cases passed after strengthening two expectations to require `C0001` missing-header and `M0002` missing-native-manifest diagnostics. The first run exposed their old-format assertions; the assertions were updated to the new exact identities without disabling coverage. The passing cases were public-option coverage, global contract, build core, external build execution paths, and install reconciliation.
- The broader `vix_cli_all_contracts` initially failed four single-source/runtime checks inside the managed sandbox because its LeakSanitizer runtime emitted `LeakSanitizer does not work under ptrace`; the legacy raw-text interpreter then displayed `runtime error: memory leak`. The identical test passed outside that sandbox (1/1, 33.82 seconds), without disabling leak detection. This does not resolve the independent fake sanitizer-text classification defect in production runtime routes.
- The final selected CLI suite passed **12/12** in that approved environment (38.25 seconds): seven focused diagnostic executables plus global, aggregate, build-core, build-execution, and install-reconciliation contracts. This is the definitive result for those selected tests; it is not a complete CLI or cross-platform qualification run.
- Engine process and observation tests passed; observation repeated **10/10**. The UBSan-only Engine observation CTest passed without findings.
- Real CLI captures cover 16 native/external build cases, plus manifest, package, and argument errors. A colored pseudo-terminal and plain redirected capture are saved under `.vix/diagnostics-research/`.
- The managed sandbox itself reports `LeakSanitizer does not work under ptrace`. The approved out-of-sandbox execution of rebuilt parser/renderer, Engine observer, and sanitizer-evidence ASan/UBSan/LeakSanitizer binaries passed with leak detection enabled. This is focused Linux evidence, not a full CLI sanitizer campaign. Windows/macOS runtime checks have not run.

## Migration inventory and remaining gates

| Route | Status | Required next action |
| --- | --- | --- |
| Native/external failed compiler/linker builds | Recognized subset migrated | Adapt remaining specialized explanations; qualify pathological logs end to end. |
| External successful compiler warnings | Migrated to stderr | Test other warning kinds and watch/history routes. |
| Native successful compiler warnings | Open | Separate merged progress and compiler stderr without duplicate output or evidence loss. |
| Direct-source build | Adapter reached through `ErrorHandler`; execution blocked | Approved cache-root policy or explicitly permitted environment. |
| Native install manifest/package/Registry/argument issues | Representative route migrated | Migrate other structured issue owners without flattening metadata. |
| Missing toolchain and generic CMake errors | Catalog proposed; legacy renderer active | Adapt existing facts at presentation boundary. |
| Runtime/sanitizer and native CTest failures | Unmigrated | Corroborated report, separate stream ownership, disk-growth policy, native platform tests, UBSan column fidelity, ASan/TSan related locations, and CTest deduplication. Existing sanitizer-shaped-text false positive remains a product gate. |
| Watch, warning history, installer, SDK, other operational paths | Unmigrated | Audit each output boundary while retaining ordinary output and progress. |

The observer's stop and grace policy does not bound a blocked sink callback. Native successful-build output still lacks a retention cap. The unverified routes and sanitizer disk-growth limit are precise blockers, not passed requirements. Formal catalog approval, Windows/macOS execution, and runtime/test migration remain before final diagnostic qualification.
