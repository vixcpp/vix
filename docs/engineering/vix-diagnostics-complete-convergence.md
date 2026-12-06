# Vix diagnostics Phase 5C: production convergence status

Status: **partial convergence; final diagnostic qualification is blocked.** This is the authoritative Phase 5C execution record, not a claim that one presentation boundary has been reached for every CLI command. Baseline: canonical `de5e734841323fc583a7699e6e690d6a1ea3e786`, CLI `de919c95845e7d284a8b558a120361a1f7e358f7`, Engine `bdc12ba2186c26f5abf95707014a35bd307935dd`. Validated implementation commits: CLI `448719979e1b85ddf3e135878a4b30503e2b6eb1`, `64db0568124cb5d1b7110c0b35b80b8fc204c4c2` and `aed2cf99cb84d8ff13c8eaeee4e9127b99ab4470`; Engine `1da9d3cce2decf0f6b445ba8265af97958d56d4f` and `bf2f87ae8039ded72c68495fbb4e5a26a2b73881`. The canonical report commit is the commit containing this file.

The [Phase 5B report](vix-diagnostics-production-convergence.md) remains the historical baseline. The semantic model, catalog, `present_diagnostic()` renderer, bounded GCC/Clang parser, domain issue adapters, private sanitizer destination and Engine observer remain the internal foundations. Standard `Error` and `Result` did not change. No new command, public flag, universal parser or renderer was introduced.

## Corrected behavior and exact captures

Native CMake builds now use Engine's separate-stream observer, retain at most 1 MiB of diagnostic evidence in their command result, and write full observed streams to `vix-build-stdout.log` and `vix-build-stderr.log` in the backend build directory. CMake/Ninja can itself merge a compiler's stderr into its stdout, so semantic interpretation examines both observed streams. Recognized compiler lines are removed from displayed progress once; full backend logs remain on disk. Capture truncation is reported instead of silently claiming a complete interpretation. This is an evidence retention limit, not a hard bound on the raw log files or child output.

`vix build` now presents native successful-build warnings with the same bounded semantic adapter used by external CMake. The graph executor's warning summary also uses that adapter. The native and external `#warning` fixtures exited 0 and emitted `warning[C0000]` on stderr; unused declaration warnings emitted `warning[C0005]`. An actual native warning capture is:

```text
warning[C0000]: #warning "phase5b warning" [-Wcpp]
  --> .../warning/native/src/main.cpp:1:2
  |
1 | #warning "phase5b warning"
  |  ^~~~~~~
```

The bounded linker adapter now recognizes unresolved and duplicate symbols. Native GNU and external mold duplicate-symbol fixtures each exited 1 and emitted one `error[L0002]` without repeating the link error on stdout. The existing syntax, missing-header, type, undeclared-name, template/overload and unresolved-symbol fixtures retained their Phase 5B semantic identities. A real direct-source compilation in the permitted process environment exited 1 with `error[C0001]` at the compiler-reported `phase5c-direct-error.cpp:1:10` for a missing header. This closes the earlier **execution evidence gap** for that narrow direct-source case, not the route's complete migration.

The confirmed false sanitizer diagnosis was reproduced before correction: a program that merely printed sanitizer-shaped text and exited 7 was presented as a use-after-free. Raw program text is no longer accepted as authoritative sanitizer evidence. A signal alone yields the observed signal status without a speculative diagnosis. The current direct-source fixture exits 7 and produces exactly these redirected streams with `NO_COLOR=1`:

```text
stdout: fake.cpp:3:59: runtime error: signed integer overflow
stderr: ERROR: AddressSanitizer: heap-use-after-free
stderr: program exited with status 7
```

The first two lines are ordinary child output. No `R0001`, `R0002` or definitive sanitizer finding is issued. Real ASan output remains visible as raw evidence; it is **not yet semantically classified** without a correlated report destination. A nonzero application exit is presented neutrally on the corrected direct-source and `RunCommand` paths. This intentionally gives up speculative legacy explanations until corroborated report ownership can be wired into those routes.

POSIX passthrough runtime now drains a separate stderr pipe while preserving interactive PTY stdout. It forwards all observed bytes and retains at most 16 MiB combined evidence in the ordinary live path. The 1, 20 and 40 MiB per-stream controlled runs exited 0 and forwarded the exact expected A bytes to stdout and B bytes to stderr, with no cross-stream bytes. Maximum RSS was respectively 27,504, 49,560 and 49,432 KiB. This plateau supports bounded retained evidence on that path; it does not establish a process-wide memory bound. PTY line discipline can still transform terminal control and newline bytes, so byte-for-byte stdout fidelity is not established for arbitrary binary data on this runtime route. Engine observation separately tests binary stream preservation.

Native CTest failure output is now printed once from the captured CTest result, followed by one locationless `error[R0000]: native tests exited with status 8` on stderr. The failing fixture's marker appears once on stdout and never in the summary. Native development lifecycle expectations were corrected to require program stderr on stderr after stream separation.

Hosted macOS ARM64 run **47645748929** exposed a portability defect before the focused diagnostic step: Apple Clang/libc++ on that runner does not provide `std::stop_token`, but Engine's observation options required it. The Engine observation cancellation option now borrows a `const std::atomic<bool>*` for the synchronous `observe()` call. The caller retains the flag through completion and publishes cancellation with release/acquire ordering. This preserves cancellation behavior without a platform-specific library facility or an internal worker. Linux Engine observation passed 1/1 in ordinary and ASan/UBSan/LeakSanitizer builds after this correction; macOS and Windows runtime results for the corrected revision are pending.

Hosted run **47646689039** then exposed two further build defects. MSVC's `windows.h` macros expanded `std::min` and `std::max` in `ProcessWindows.cpp`; the Windows provider now defines `NOMINMAX` before including it. Linux ARM64 and both macOS native diagnostic steps failed strict compilation because `NativePackageCommandRuntimeTests.cpp` used `assert`, which Release compiles out, leaving checked variables unused and the assertions inactive. Its 98 checks are now always-on `CHECK` calls that abort and report the failing source line. The corrected package contract passed **1/1** in local Debug and **1/1** in a separately configured Release build, with zero compiler warnings. These fixes do not claim native runtime qualification until a hosted rerun completes.

Run **47667512985** confirmed the `NOMINMAX` correction advanced Windows MSVC to the diagnostic renderer, where `/WX` rejected `std::getenv` (C4996). `Presentation.cpp` now checks `NO_COLOR` using `GetEnvironmentVariableA` on Windows and retains `std::getenv` on POSIX; the focused Linux renderer test passed 1/1 after this change. The same run's macOS x86_64 diagnostic step passed CLI tests but its standalone Engine configuration retried an already-fetched `nlohmann_json` clone and failed when GitHub DNS was unavailable. The workflow now passes the existing CLI fetch directory to that Engine configure step; no production dependency or parser behavior changed.

Raw captures and local fixture runners are in ignored `.vix/diagnostics-research/`; the checked-in regression cases are `BuildDiagnosticParityContractTest.sh`, `TestsCommandContractCliTest.sh`, `RunSanitizedOutputCliTest.sh`, `RuntimeDiagnosticsTests.cpp` and the existing parser, foundation and lifecycle tests.

## Provisional catalog

The 27 unique entries in `modules/cli/include/vix/cli/diagnostics/Catalog.hpp` remain provisional. Each has an identity, category code, description and documentation reference checked by `catalog_is_unique()` and the foundation test. Classification is by semantic predicate, never rule order. The category fallbacks `C0000`, `L0000`, `R0000`, `B0000`, `M0000`, `P0000`, `G0000`, `T0000`, `A0000` apply when a precise claim is unsupported; their examples include an unknown compiler warning, linker text, observed program signal/CTest status, generic build failure, unknown manifest issue, package issue, Registry issue, toolchain issue and invalid CLI argument respectively.

| Codes | Classification requirement and example | Current use |
| --- | --- | --- |
| C0001–C0006 | Compiler-reported missing header, syntax, type mismatch, overload failure, unused declaration, undeclared name. Examples: the direct-source missing header and native/external Phase 5B fixtures. | Migrated in bounded compiler adapter. |
| L0001–L0002 | Linker-reported unresolved or duplicate symbol. Examples: native GNU and external mold fixtures. | Migrated in bounded linker adapter. |
| R0001–R0003 | Corroborated ASan use-after-free, UBSan signed overflow or TSan race. A report-shaped child stream is insufficient. | Proposed meanings only; production report correlation is not wired. |
| B0001, T0001 | Verified missing `CMakeLists.txt` or compiler. | Existing interpretation; semantic migration open. |
| M0001–M0002 | TOML syntax or missing manifest, with domain source metadata where available. | Representative install route migrated. |
| P0001–P0002, G0001 | Missing lock, offline content, invalid Registry directory with domain issue identity and subject. | Representative install route migrated. |

These numbers are not published or frozen. The precise rule predicates, descriptions and documentation references remain in the internal catalog and Phase 5B report. Unrecognized backend diagnostics receive a category `0000` fallback; no precise code is fabricated.

## Migration inventory

| Route or owner | Current presentation | Remaining requirement |
| --- | --- | --- |
| Native and external CMake compiler errors and warnings, linker errors | Shared bounded `ErrorHandler` semantic adapter and `present_diagnostic`; native raw logs retained. | Adapt remaining `ErrorPipeline` explanations and related notes to data; test broader compiler/linker dialects and pathological end-to-end logs. |
| Direct-source compilation | Shared adapter reached; one missing-header case executed. | Qualify all equivalent semantic cases and its capture bounds. |
| Native build graph, warning history, watch | Graph warnings call shared adapter; other history/watch presentation remains local. | Migrate remaining watch/history routes without losing progress. Public `vix build --warnings` is rejected by option normalization and was not added. |
| Native install manifest/package/Registry/argument issues | Representative structured adapters from Phase 5B. | Cover all issue variants and other command handlers; preserve domain codes. |
| Toolchain discovery, generic CMake configure, installer, SDK, filesystem/process errors | Existing `Style`/`Ui`/command-local errors. | Migrate Vix-owned semantic failures, retaining technical evidence and legitimate progress. |
| Direct-source and ordinary POSIX runtime | Fake text no longer causes sanitizer diagnosis; stderr separated on passthrough path; observed exit status retained. | Integrate per-invocation report ownership, exact stream/status semantics on all runtime paths, semantic ASan/UBSan/TSan findings and bounded evidence. |
| Native test CTest process failure | One CTest output plus one `R0000` semantic summary. | Migrate structured test issues and verify all native test modes. |
| External CTest, Windows runtime and non-passthrough `RunScript` | Legacy and/or merged/unbounded capture paths. | Separate streams, bound retention, migrate Vix-owned semantic errors. |

`RawLogDetectors` retains interpretation rules but can only make a definitive finding when its caller supplies corroborated report evidence. Those rules can still render through their legacy path; therefore **one presentation boundary is not yet enforced**. `ErrorPipeline`, `CompilerDiagnosticPresentation`, `CodeFrame`, `Style` and `Ui` still have legitimate or legacy callers. They must be retired only after equivalent semantic construction is tested. Normal child output, progress and technical logs remain outside `present_diagnostic()`.

## Resource and sanitizer guarantees

Engine `observe` has separate stream identity, bounded retained evidence, incremental sink forwarding, cancellation and inherited-descriptor grace tests from Phase 5B. Native build sink files are private backend artifacts and are removed with that build tree, but their on-disk growth is not bounded by the 1 MiB retained evidence limit. POSIX passthrough runtime retains at most 16 MiB while forwarding complete output; other runtime paths are not yet bounded. The `SanitizerReportDestination` foundation rejects stale, mismatched, symlinked, malformed, oversized and changed artifacts and cleans its private directory. Its 16 MiB **inspection cap is not a runtime disk quota**. A hard sanitizer report-size guarantee has not been established. Direct child PID correlation is not available through the current shell/PTY runtime wrapper; automatically accepting a report file without that binding would risk false attribution. Windows report permissions and sanitizer mechanisms remain unqualified. A report destination provides operational correlation, not authentication against arbitrary same-privilege child code.

## Executed validation and platform evidence

GCC 13.3.0 Debug C++20 CLI build completed with zero compiler warnings. After the final native-stream inspection change, build parity, build execution and aggregate contract cases passed **3/3** in 34.12 seconds. After the Engine cancellation portability correction, the CLI aggregate, build parity and diagnostic-foundation cases passed **3/3** in 40.50 seconds; Engine observation passed **1/1** in ordinary and ASan/UBSan/LeakSanitizer builds. An earlier selected Linux CLI run passed **11/11 CTest executables** in 39.70 seconds outside the managed ptrace sandbox, including aggregate contracts, native development lifecycle, native CTest contract, build parity, runtime diagnostics, sanitized output and run execution paths. The CLI sanitizer-artifact test passed 1/1. A real sanitized use-after-free fixture and the negative fake-output fixture both passed in `RunSanitizedOutputCliTest.sh`. The managed sandbox cannot run LeakSanitizer child processes (`LeakSanitizer does not work under ptrace`); the selected CLI suite ran in the approved unrestricted process environment without suppressing leaks. This is focused Linux evidence, not a complete sanitizer or native-platform matrix.

The private native/external fixture runner produced 16 compiler/linker/warning cases in Phase 5B and two additional duplicate-symbol cases here. Actual redirected and PTY captures are retained locally. `NO_COLOR=1` and redirected semantic diagnostics are plain. The current fake runtime capture confirms stream separation and actual exit 7. The local `gh` credential reports an invalid token, but authorized Git transport worked. CLI commit `aed2cf9` and Engine commit `bf2f87a` are on their dedicated `integration/diagnostics-qualification` branches. Canonical CI push run **47644935332** initially failed checkout because Engine commit `bdc12ba` was not remotely reachable. Run **47645245259** passed checkout, then HTTP/TLS jobs stopped at a stale check hardcoded to the older CLI Phase 6 branch. Run **47645748929** passed that check and exposed the macOS ARM64 `std::stop_token` compile failure. Run **47646689039** passed the corrected macOS CLI build but found the MSVC macro collision and Release-only test defect described above. Run **47667512985** passed the complete pinned-CLI contract job and the Linux x86_64, Linux ARM64 and macOS ARM64 jobs, including the focused diagnostic step on the latter two. Its macOS x86_64 diagnostic step passed CLI tests but failed standalone Engine configuration when a second `nlohmann_json` clone could not resolve GitHub. Its Windows build reached the renderer and failed the MSVC C4996 warning described above. The workflow now reuses the previously fetched CLI source, and the renderer uses the Windows environment API. **Run 47669974053** is executing those final corrections; Windows and macOS x86_64 diagnostic steps were still pending at the last observation. A queued or running step is not a pass.

## Exact blockers before final qualification

### Network timeout investigation (continuation from `3dfcb86`)

Run 47669974053 independently timed out `vix_network_phase2d_test` after 180 seconds in Linux x86_64 ASan/UBSan and macOS ARM64 Foundation jobs. These failures are unresolved, not classified as harmless or environmental. The fixture uses blocking native peer socket calls, coroutine completion waits, provider shutdown, and a spawned contract-violation child. Source inspection covered those paths and Network continuation-pool retirement in `domains/network/src/Engine.cpp`. The hosted output did not identify the active phase, so `set_phase()` now emits and flushes its existing phase label to stderr. Assertions and timeout are unchanged; no production Network correction is claimed.

The current local sanitizer target was rebuilt and executed outside the ptrace sandbox with leak detection enabled: 20/20 repetitions passed in 2.54 seconds, followed by 500/500 in 62.93 seconds, using the unchanged 180-second limit. Raw stress output is retained at `.vix/diagnostics-research/phase5c-network-repeat.log`. This does not reproduce or resolve the two hosted stalls. The next targeted hosted reproduction must retain phase output and, if stalled, capture thread stacks before termination. macOS runtime reproduction remains outstanding.

1. Corroborated sanitizer destinations must be connected to actual runtime child ownership, including multiple recovering findings, UBSan exact columns, ASan allocation/free and TSan conflicting locations. The current shell/PTY wrapper does not expose a verified direct instrumented child PID for report correlation. A report inspection cap does not limit disk growth.
2. Remaining operational, watch, history, test and runtime routes still use legacy rendering or merged/unbounded capture. Completing them requires per-route migration and end-to-end checks; no claim of one authoritative production renderer is warranted.
3. Windows MSVC and macOS x86_64 diagnostic results on the final workflow revision remain pending. Linux ARM64 and macOS ARM64 focused steps passed in run 47667512985. Hosted runs exposed and corrected an inaccessible Engine gitlink, a stale CLI branch check, missing Apple `std::stop_token`, an MSVC macro collision, Release-disabled contract assertions, MSVC C4996 in the renderer and duplicate dependency fetching. No result is inferred from prepared jobs or POSIX behavior.
4. Engine's sink callback can still block observation if it never returns. PTY stdout can transform bytes; arbitrary binary runtime fidelity is not established on that route.

No release, tag, default branch or public Standard contract was changed. The canonical workspace and existing private artifacts were preserved. Phase 6 final diagnostic qualification must not start from a claim that these gates passed.
