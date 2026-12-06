# Vix diagnostics: Phase 1 architecture and behavior audit

Date: 2026-12-06. Scope: canonical `next` at `b0f6f4e8bd903db9103e6a01c9930c82ca90ab86`; CLI submodule at detached `6295e51b782f8de7275af4c4b2b1f4e3fd42dd5f`. This is an investigation, not a proposed replacement design. No production source, contracts, or existing tests were edited. The pre-existing CLI-local `.vix/` remains untouched. Raw experiment files are in ignored `.vix/diagnostics-research/`.

## Method and reproducibility

The CLI was built from the current local source with `cmake --build .vix/builds/phase6-cli --target vix_cli -j2`. The build succeeded. The tested binary was copied to `.vix/diagnostics-research/vix` (SHA-256 `7fb844bf0dbaf20f836e538dc61168903921995d3b9537df6e67e6f42f72cfbc`). `capture.py`, `capture_native.py`, and their JSON results preserve argument vectors, working directories, exit codes, stdout and stderr verbatim, including ANSI escapes. Fixture sources and manifests are in `fixtures/`. The capture scripts overwrite only their ignored fixture files as scenarios advance. `captures-extra.json` holds four additional command cases. All captured commands had `timeout: false`.

The existing standalone CLI build tree registers **zero CTest tests** (`ctest --test-dir .vix/builds/phase6-cli -N`). Thus these observations are process-level fixture evidence, not a claim that the full CLI test suite passed. The source test inventory below is inspected, not executed here. All runtime observations below are Linux x86_64; they do not qualify another OS.

Single-source `vix run file.cpp` could not reach compilation in this managed workspace. `DirectScriptRunner.cpp:1225-1242` creates `HOME/.vix/cache/scripts`, outside the permitted canonical project root. Setting `XDG_CACHE_HOME` inside the project did not redirect that path. Both direct build and run returned `Failed to create direct script cache directory.` A lower-level `--local-cache` option exists in `RunFlow.cpp:350`, but the public normalizer in `RunCommand.cpp:780-900` rejects it as `Unknown run option: --local-cache` (exit 2). The raw captures are in `captures.json` and `captures-direct.json`. This is an execution limitation and an option-path inconsistency; it is not evidence about direct-script compiler rendering. No external cache path was created to evade the restriction.

For reproducibility from the captured scripts, run `python3 .vix/diagnostics-research/capture.py` and `python3 .vix/diagnostics-research/capture_native.py` from the project root after building the CLI. The second script stages native source variants and external CMake variants in sequence. In the JSON, `argv`, `cwd`, `exit`, `stdout`, and `stderr` are the authoritative exact observations. The report excerpts below remove ANSI control bytes for legibility; the `.stderr` files and JSON retain them exactly.

The sanitizer debug reruns are in `captures-debug.json`: the harness staged the same ignored native fixtures, set `VIX_LOG_LEVEL=debug`, and invoked explicit `--ubsan`, `--asan`, and `--tsan`. Their exit codes were 1, 134, and 66, with no timeout. This exposed original backend excerpts alongside the Vix summaries.

## Existing architecture

| Responsibility | Actual component and entry points | Representation / output |
| --- | --- | --- |
| Command dispatch and argument errors | `modules/cli/src/main.cpp:18-34`, `src/CLI.cpp:257-375`, `src/commands/RunCommand.cpp:780-900`, `include/vix/cli/util/Ui.hpp` | Integer exit; direct `std::cerr` via `util::err_line`, `style::error`, or local formatting. Main's exception fallback prints `[FATAL]`. |
| Compiler diagnostic parsing | `src/errors/ClangGccParser.cpp:602`; `include/vix/cli/errors/CompilerError.hpp` | `CompilerError` has path, 1-based line/column, optional end column, message and raw line. |
| Compiler interpretation and rendering | `src/ErrorHandler.cpp:260-445`, `src/errors/ErrorPipeline.cpp`, `src/errors/rules/*`, `src/errors/template/*`, `src/errors/CodeFrame.cpp:180` | `ErrorContext` carries source file/context/build log; focused rules or generic renderer write directly to `std::cerr`. `CodeFrame` reopens source files. Default compiler batch presentation is concise; `--verbose` expands it. |
| Linker and sanitizer interpretation | `src/errors/RawLogDetectors.cpp:590-705,973-1045`, `src/errors/runtime/*`, `src/errors/runtime/RuntimeRuleUtils.cpp:394-465` | Linker symbol heuristics and runtime rules render directly to `std::cerr`; runtime location is chosen from report frames. Debug/trace may print a bounded raw excerpt. |
| CMake/Ninja configure/build interpretation | `src/errors/build/CMakeBuildErrors.cpp`, `src/errors/build/BuildErrorDetectors.cpp`, `src/build/BuildOutputParser.cpp:311`, `src/build/BuildLiveSession.cpp`, `src/build/BuildLiveRenderer.cpp` | Separate `BuildDiagnostic`, `BuildLocation`, `BuildCodeFrame`, `BuildWarning` in `include/vix/cli/build/BuildStyle.hpp`; `BuildEvent` represents live progress, not semantic failure. CMake-specific detectors call `print_build_diagnostic`. |
| External CMake orchestration | `src/commands/BuildCommand.cpp:4387,4822` | Captured configure/build logs feed `ErrorHandler::printBuildErrors`; logs remain in external build backend files. Live progress uses `BuildLiveSession`/`BuildLiveRenderer`. |
| Native project orchestration | `src/project/native/NativeDevelopmentRuntime.cpp:55-73,845-875,985-1012`; `include/vix/cli/project/native/NativeDevelopmentRuntime.hpp:22-52` | `NativeDevelopmentResult` contains `exitCode`, unstructured diagnostic string, output string, enum error code, optional project error and artifact path. Native build/run call sites in `BuildCommand.cpp:5270-5292` and `RunCommand.cpp:1042-1071` print raw failure strings through `style::error`; runtime sanitizer evidence alone is passed to `RawLogDetectors`. |
| Subprocess capture and exit | `modules/engine/include/vix/engine/Process.hpp:35-54`, `src/ProcessPosix.cpp:193,375` (platform-specific counterpart: `src/ProcessWindows.cpp`); CLI native runtime `execute` at `NativeDevelopmentRuntime.cpp:439-462` | `Command.mergeStdErr` defaults to true. Native execution returns merged output and an exit status; command policy decides whether to print program output and how to return the code. |
| Manifest/package/registry errors | `src/project/native/NativeDevelopmentRuntime.cpp:466-760`, `src/project/native/NativePackageInstallCommand.cpp:65-183`, `src/project/native/PackageCommandRuntime.cpp:153-178,578-712`, registry-facing source in `src/project/native/` | Native manifest/load failures become result strings; install, dependency and registry command paths often write `vix:` text directly to stderr, sometimes with numeric issue codes. |
| Installation/upgrade and miscellaneous filesystem errors | `src/commands/UpgradeCommand.cpp:106-199`, `src/commands/NewCommand.cpp:22-54`, `src/commands/InitCommand.cpp:22-62`, `src/commands/run/RunScript.cpp:2563-2584` | Local strings and direct stderr; no common semantic diagnostic object. |
| Terminal styling | `include/vix/cli/Style.hpp`, `include/vix/cli/util/Ui.hpp`, `src/build/BuildStyle.cpp`, `CodeFrame.cpp`, each renderer | ANSI constants and several formatting functions; styles are emitted even when stdout/stderr are pipes in these captures. |

`ErrorHandler::printBuildErrors` is a meaningful central **build-log** interpreter, but no universal diagnostic entry point, semantic representation, or renderer exists. `CompilerError`, `BuildDiagnostic`, `NativeDevelopmentResult`, project/package issue types, runtime rule state, and plain strings are independent forms. `BuildEvent` is a separate progress/event abstraction and should not be mistaken for a diagnostic. Rendering is coupled to interpretation in `ErrorHandler`, `RawLogDetectors`, CMake build detectors, and command-local code.

### Actual flow

```mermaid
flowchart TD
  CLI[CLI dispatch / option validation] -->|local error| UI[Ui / Style / direct stderr]
  CLI --> External[External CMake configure/build]
  External --> Logs[Captured configure/build logs]
  Logs --> EH[ErrorHandler]
  EH --> Parser[ClangGccParser / CompilerError]
  EH --> Raw[RawLogDetectors]
  EH --> CMake[CMake build detectors / BuildDiagnostic]
  Parser --> Rules[ErrorPipeline / CodeFrame]
  Rules --> Err[stderr]
  Raw --> Err
  CMake --> Err
  CLI --> Native[NativeDevelopmentRuntime]
  Native --> Result[NativeDevelopmentResult]
  Result -->|build or ordinary run failure| UI
  Result -->|recognized sanitizer evidence| Raw
  Result -->|merged program output| Out[stdout]
  External --> Live[BuildLiveSession / BuildEvent / LiveRenderer]
  Live --> Out
```

The direct-source path (not executed past cache setup here) calls `ErrorHandler` at `RunScript.cpp:1068,1160,1622,2489`, and `RawLogDetectors` at `RunScript.cpp:1306,1370,2238`. External `RunCommand.cpp:421-449` and native `RunCommand.cpp:1042-1071` are distinct runtime branches. `TestsCommand.cpp:503-505` likewise tries runtime interpretation on native test output, then forwards unhandled output to stdout.

## Observed behavior and exact output excerpts

All paths under `P` below mean `/home/softadastra/vixcpp/vix/.vix/diagnostics-research/fixtures`. The raw records contain the full path and exact ANSI bytes. Empty stdout/stderr are stated explicitly. The exit code is the actual process exit code.

| Fixture / command | Exit and streams | What the developer sees (ANSI omitted here) | Interpretation and renderer |
| --- | --- | --- | --- |
| `vix frobnicate` | 1; stdout empty | `  ✖ unrecognized subcommand "frobnicate"` | CLI dispatch / UI, no `ErrorHandler`. |
| `vix run P/absent.cpp` | 1; stdout empty | `  ✖ C++ file not found: P/absent.cpp` | Direct argument/filesystem validation, before compiler. |
| `vix --verbose --quiet build` | 2; stdout empty | `  ✖ --verbose and --quiet cannot be used together` | CLI global validation / UI. |
| `vix add` | 2; stdout empty | `vix: usage: vix add <publisher>/<package> ...` | Package command local stderr, different prefix. |
| `vix upgrade` without receipt | 1; stdout empty | `vix: installation receipt is unavailable; reinstall through a managed distribution before using upgrade.` | Upgrade command local stderr. |
| `vix build --dir P/malformed_manifest` | 1; stdout empty | `  ✖ native build failed: Error while parsing table header: expected ']', saw '\n'` | Native parser issue -> native result string -> style error, no manifest location. |
| `vix run --dir P/native --diagnostics=off`, syntax error | 1; stdout empty | `✖ native run failed: [1/2] Building CXX object ...` followed by full compiler and Ninja log, including `P/native/src/main.cpp:4:3: error: expected ‘,’ or ‘;’ before ‘return’` | Native build failure text is wrapped directly; no Vix code frame/hint. |
| Same native command, missing header | 1; stdout empty | Raw compiler text includes `P/native/src/main.cpp:1:10: fatal error: missing_diagnostic_fixture.hpp: No such file or directory` | Same native raw path. |
| Same native command, unresolved symbol | 1; stdout empty | Raw linker text includes `undefined reference to 'missing_symbol()'` and `collect2: error: ld returned 1 exit status` | Same native raw path. |
| Same native command, program exits 7 | 7; stdout `PROGRAM_STDERR\nPROGRAM_STDOUT\n` | stderr `  ✖ native run failed: program execution failed with exit code 7` | Native process merges program stderr into its captured output; CLI writes that output to stdout after its own error. |
| Same native command, successful program | 0; stdout `SUCCESS_STDOUT\n`; stderr empty | Only program output | Correct separation of normal output from a Vix diagnostic in this fixture. |
| Native UBSan signed overflow | 1; stdout empty | `runtime error: signed integer overflow`; `--> P/native/src/main.cpp:2:1`; code frame; two hints; `at: ...:2` | Recognized runtime evidence -> `RawLogDetectors` / code frame. |
| Native ASan use-after-free | 134; stdout empty | `runtime error: use-after-free`; `--> P/native/src/main.cpp:2:1`; code frame; two hints | Same runtime branch. |
| Native TSan data race | 66; stdout empty | `runtime error: data race between concurrent writes`; `--> P/native/src/main.cpp:3:1`; code frame; two hints | Same runtime branch; reported column 1, while relevant access occurs later on the one-line fixture. |
| `vix build --cmake P/external`, syntax error | 1; stdout `Compiling external (dev)` | `error: missing ';'`; `--> P/external/main.cpp:4:3`; lines 3–4, caret; hint; `at: ...:4:3` | Build log -> `ErrorHandler` / parser / focused rule / code frame. |
| Same external CMake project, missing symbol | 1; stdout `Compiling external (dev)` | `link error: function has no implementation`; explanatory sentence about `missing_symbol()`; hint | Build log -> linker detector; no source location in this capture. |
| External CMake configure `message(FATAL_ERROR ...)` | 1; stdout `Compiling external_config_error (dev)` | `error: CMake configure failed`; `at: CMakeLists.txt:3`; `reason: CONFIGURE_FIXTURE_FAILURE`; hint to configure log | CMake build detector / `BuildDiagnostic`. |
| External successful program | 0; stdout contains `SUCCESS_STDOUT`; stderr empty | Normal program output | No diagnostic. |

For an exact uncolored external compiler example, the observed stderr text after removing ANSI was:

```text
error: missing ';'
--> P/external/main.cpp:4:3
3 |   int value = 1
4 |   return value;
  |   ^^^^^^
hint: add a semicolon at the end of the statement, often on the previous line
at: P/external/main.cpp:4:3
```

The displayed `P` is only a report abbreviation; the raw capture has the full path. Conversely, the native syntax capture contains compiler and Ninja output verbatim inside one `native run failed:` string. External CMake writes logs into its `.vix/build/.../backend/` directory, which subsequent builds may overwrite. The audit reran syntax and link cases with `CCACHE_DISABLE=1` and copied their original backend logs to `captures/external_syntax_raw.build.log` and `captures/external_link_raw.build.log`. Runtime sanitizer evidence is interpreted from a captured process string; default rendering gives a summary and frame rather than the full original report. `RawLogDetectors.cpp:180-200,280-315` provides debug/trace technical excerpts, so the raw trace is available conditionally, not entirely absent. The native runtime reports in this capture were not separately persisted by the CLI.

For exact bytes, these are JSON-escaped captures; `\u001b` denotes an actual ESC byte and `\n` an actual newline. The exit-7 native run recorded stdout `"PROGRAM_STDERR\nPROGRAM_STDOUT\n"`, stderr `"  \u001b[1;91m✖ native run failed: program execution failed with exit code 7\u001b[0m\n"`, and exit code 7. The malformed manifest recorded empty stdout, stderr `"  \u001b[1;91m✖ native build failed: Error while parsing table header: expected ']', saw '\\n'\u001b[0m\n"`, and exit code 1. The full exact compiler, linker and sanitizer strings are preserved as `captures/*.stderr` and JSON records; they are long enough that the scenario table excerpts are easier to compare.

In the UBSan debug capture, the original evidence gives `main.cpp:2:59: runtime error: signed integer overflow`, whereas the rendered summary gives `main.cpp:2:1`. The ASan debug capture includes allocation and free stack traces; the TSan debug capture includes conflicting access traces. The complete raw excerpts, including addresses and full paths, are retained in `captures/ubsan_debug.stderr`, `asan_debug.stderr`, and `tsan_debug.stderr`. These observations confirm that runtime evidence survives capture but that the default presentation reduces location precision.

## Confirmed findings

1. **Native/external diagnostic divergence.** Identical compiler and linker classes reach different rendering paths. External CMake reaches `ErrorHandler` (`BuildCommand.cpp:4387,4822`); native build/run prints `NativeDevelopmentResult.diagnostic` (`BuildCommand.cpp:5290-5292`, `RunCommand.cpp:1060-1071`). This is confirmed by syntax, missing-header, and link fixtures. The native result's structured error code does not carry compiler source locations into its command renderer.
2. **Merged native program streams.** `Process.hpp` defaults `mergeStdErr=true`; the native runtime captures one output string and `RunCommand.cpp:1070` writes it to CLI stdout. The exit-7 fixture's `PROGRAM_STDERR` appeared on stdout, before `PROGRAM_STDOUT`. This is a real stream-contract difference and can make downstream tooling misclassify program diagnostics. Whether changing it is desirable is a design decision.
3. **Multiple renderers and representations.** `CompilerError`, `BuildDiagnostic`, `NativeDevelopmentResult`, runtime rules, and package/registry issue strings do not converge into one semantic diagnostic. `Style`, `Ui`, `BuildStyle`, `ErrorHandler`, runtime rules and command-local `std::cerr` each render. This is an architectural fact, not proof that every path should be unified.
4. **Source precision varies.** The external syntax case gets a real compiler column and source excerpt. Native build text contains the original compiler location but no Vix excerpt. Sanitizer fixtures get lines but rendered column 1, including cases where the operation is later in the line. The TSan frame-selection concern is also recorded in `docs/VIX_DEFAULT_DIAGNOSTICS_RESEARCH.md:220`; the single-line TSan fixture confirms imprecision but does not prove which stack frame is optimal.
5. **ANSI bytes in piped output.** All styled diagnostic captures contain escape sequences even though Python captured pipes, matching unconditional constants in `include/vix/cli/Style.hpp`. This can affect CI log processing. Terminal detection and cross-platform behavior were not qualified here.
6. **Direct-source cache path blocks this workspace.** This is a reproducible environment restriction. The public rejection of the lower-level `--local-cache` flag is separately confirmed. Neither establishes that direct-source diagnostic handling itself fails.

No observed fixture produced duplicate rendered diagnostics, a false success message, a lost nonzero exit status, or a timeout. This is limited to the tested scenarios, not a universal absence claim. No source-location claim is made for package, registry, installation, or missing-toolchain paths that were not exercised to that stage.

## Coverage of the active Toolchain

| Area | Source path and current behavior | Runtime evidence in this audit / gap |
| --- | --- | --- |
| CLI arguments and unsupported commands/options | `CLI.cpp`, `RunCommand.cpp`, `Style.hpp`, `Ui.hpp`; local validation and direct stderr | Unknown command, missing source, conflicting global options, unsupported `--target` option and `add` usage captured. No exhaustive option matrix. |
| Compiler errors and warnings | `ClangGccParser`, `ErrorHandler`, `ErrorPipeline`, `CompilerDiagnosticPresentation`, `CodeFrame`; warning representation also in `BuildStyle` | Native/external compiler errors captured. Warning rendering was source-inspected, not induced. |
| Linker | `RawLogDetectors::handleLinkerErrors` | Native/external unresolved symbol captured. External symbol inference lacks a frame in this fixture. |
| Runtime / ASan / UBSan / TSan | `RawLogDetectors`, runtime rules, `RuntimeRuleUtils`, `RunCommand`, `TestsCommand` | Native exit 7 and three sanitizer categories captured. Single-source path blocked; native test command not run. |
| Native build and CMake/Ninja | `NativeDevelopmentRuntime`, `BuildCommand`; external `BuildLiveSession`, `BuildOutputParser`, `ErrorHandler` | Native raw failure and external interpreted compile/link/configure captured. Live watch/progress modes not tested. |
| Manifest, package, dependency and Registry | Native parser/model/result path; `NativePackageInstallCommand`, `PackageCommandRuntime`, publication paths use direct strings/issue codes | Malformed manifest and `vix add` usage captured; install without lock returned `nothing to install` (valid no-op). No online registry or installation failure was forced; network effects excluded. |
| Toolchain, filesystem, process, SDK/install | Local `error`/`err_line` and project/result paths; `UpgradeCommand`, `NewCommand`, `InitCommand`, `Process` | Missing source and upgrade receipt captured. Native program exit captured. Missing compiler, SDK relocation and cross-platform failure rendering not executed. |

The package and registry scope includes many operational failure branches, but static call-site inspection is not equivalent to runtime verification. The same applies to Windows process behavior: `ProcessWindows.cpp` exists, while this audit ran only on Linux. `BuildLiveRenderer` emits progress intentionally; direct writes of normal program output, test output, help, status, logging and progress are not automatically diagnostic bypass defects. Raw backend logs are valuable diagnostic evidence even when a concise renderer also exists.

## Existing tests and gaps

The CLI test CMake file registers parser tests (`ClangGccParserTests.cpp`), code-frame style tests, `CompilerDiagnosticPresentationTests.cpp`, CMake build error tests, `RuntimeDiagnosticsTests.cpp`, native development runtime tests, public-option and command contracts, and `RunSanitizedOutputCliTest.sh` (`modules/cli/tests/CMakeLists.txt:1-70,71-80,618-686,802-827,1007-1023,1164-1194`). `RuntimeDiagnosticsTests.cpp` directly calls `RawLogDetectors` with synthetic logs; `CompilerDiagnosticPresentationTests.cpp` checks concise/verbose counts and stale linker precedence. These are useful component tests. The present configured CLI build did not register them, so they were not rerun as part of this audit.

The observed integration gaps most relevant for design review are: parity of native and external compiler/linker rendering; source-location fidelity for sanitizer frames; CLI/program stdout/stderr contract; conditional versus default access to raw sanitizer evidence; manifest/package/registry/install diagnostic shape; color/no-color behavior in redirected output; and end-to-end test assertions across command modes rather than component-only parser tests. These are gaps in this audit's execution or in evident coverage, not blanket statements that the repository has no tests.

## Architectural assessment and design questions

The architecture is **fragmented by command/backend boundary**, with a strong existing build-log interpreter for external CMake and direct-source routes, plus independent native-result, runtime, build-progress, package, and command-local paths. A more unified pipeline is worth considering because actual equivalent native and external failures differ materially. The investigation does not establish that progress events, ordinary program output, or every low-level package issue should become one object or one renderer.

Questions for the next design review:

1. Which command/backend failures must share a semantic diagnostic model, and which raw evidence should remain separately accessible?
2. Should native process stdout and stderr remain merged, and what is the promised exit-status relationship between the child and CLI?
3. What minimum source-location confidence is needed before rendering a caret, especially for sanitizer traces and linker symbol searches?
4. Should color be conditional on terminal/explicit flags, and how should Windows and redirected output behave?
5. How should package, registry, manifest and SDK/install errors expose stable classification without losing their current issue details?
6. What is the intended supported cache-root policy for direct-source execution within restricted or hermetic workspaces?

This report makes no implementation proposal and closes at the observed architecture and behavior.
