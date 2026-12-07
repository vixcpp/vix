# Vix diagnostics Phase 6: technical qualification, proposed catalog and presentation

Status: Phase 6 implementation and technical qualification completed within the documented scope. Complete local CLI Debug/Release suites and focused sanitizer checks passed; the final five-platform native matrix passed on the refined renderer and catalog implementation. Proposed catalog assignments, visual presentation and documentation are ready for human review. Public catalog approval and stability freeze remain pending.

## Revisions and scope

Review baseline `655acd1`, tested implementation `b767b01`, CLI `2b75e95`, Engine `64b42a6`. Accepted five-platform evidence: [run 47775132421](https://github.com/vixcpp/vix/actions/runs/47775132421) and [Phase 5C report](vix-diagnostics-complete-convergence.md). The accepted [semantic contract](vix-diagnostics-semantic-contract.md) supplies the review invariants; its historical defect descriptions are not current implementation claims.

Phase 6.1 build/test correction revision: `a72ee03621982f7aab268afe763b83072ba5edab`, CLI `76df7db`, Engine `96afccd97186c6af80b527fd8bfaf66b9702614d`, Error dependency `ad3714089abf08912df1fcf55c31bd293ee431ac`. Changes are confined to build integration, test configuration, and removal of empty translation units. At that technical baseline, diagnostic parsers, interpretation rules, semantic model, codes, presentation and command behavior were unchanged. The later renderer and catalog-documentation changes are described separately below. Standard Error/Result contracts are unchanged. Existing private CLI artifacts are preserved.

## Consolidated final regression

Final local renderer/catalog source: CLI `cfb7132fcb94744435eb89fab021a925e04c0248`. Canonical implementation commit: `d600952f5c60a26c95ad681174cc1e472b0f2b4a`. Final focused native run: [47874114589](https://github.com/vixcpp/vix/actions/runs/47874114589), passed on all five platforms without a rerun. CLI and Engine gitlinks were remotely reachable before canonical push.

| Execution | Result |
|---|---|
| Complete Debug CLI suite | 98/98 passed, 118.59 s |
| Focused Clang ASan + UBSan + LeakSanitizer | 8/8 passed, 10.04 s, leak detection enabled; no findings |
| Complete Release CLI suite | 98/98 passed, 115.02 s |

Final focused native matrix at `d600952` (all five jobs use CLI `cfb7132`, Engine `7a4c84a`, Error `ad37140`):

| Platform / job | Diagnostic foundations | Engine process | Error / pre-exec | Real CLI execution | Result |
|---|---|---|---|---|---|
| Linux x86_64 / 146821278418 | 15/15, 0.51 s | 2/2, 1.08 s | 1/1 + 1/1 | 4/4, 9.36 s | Passed; no compiler-warning lines |
| Linux ARM64 / 146821278637 | 15/15, 0.71 s | 2/2, 1.25 s | 1/1 + 1/1 | 4/4, 11.37 s | Passed; no compiler-warning lines |
| macOS ARM64 / 146821278297 | 15/15, 1.55 s | 2/2, 1.00 s | 1/1 + 1/1 | 4/4, 21.23 s | Passed; no compiler-warning lines |
| macOS x86_64 / 146821278339 | 15/15, 3.15 s | 2/2, 1.14 s | 1/1 + 1/1 | 4/4, 55.74 s | Passed; no compiler-warning lines |
| Windows x86_64 MSVC / 146821278303 | 15/15, 0.93 s | 2/2, 0.37 s (early check also 2/2) | 1/1; POSIX pre-exec inapplicable | 2/2, 9.28 s; standalone control probe passed | Passed; no Vix compiler warnings |


Full final hosted logs are retained as `.vix/diagnostics-research/phase6-final-hosted.zip`, SHA-256 `de86a332c79e5dc10fd6ad9b2d9af174007246e91feabec2ef522863a026e299`; the adjacent `.summary.json` records per-entry hashes, CTest results and warning lines. Counts above use each aggregate job log once, not duplicated step logs. All four POSIX logs have zero compiler-warning lines. Windows has **1008 upstream OpenSSL compiler-warning lines** (817 C4267, 87 C4244, 66 C4133, 36 C4334, 2 C4319), all before the native CLI build begins, plus one MSVC setup-action Node deprecation warning. There are zero D9025 warnings and no compiler warnings from the native CLI/foundation builds. Dependency provisioning also retains 116 Strawberry Perl uninitialized-value diagnostic lines. These upstream/tooling concerns remain visible; the entire workflow is not advertised as warning-free.

The final matrix required no retries, assertion weakening or timeout increases. All skipped conditional steps remain inapplicable/skipped rather than passing capabilities. The evidence zip stays local and is not committed or uploaded elsewhere.

This is focused native qualification, not the full 98-test suite on every platform. POSIX real-command checks cover direct-source sanitizer/stream ownership, native runtime, compiler backend parity and external CTest failure behavior. Windows uses its own real-command/control fixtures; POSIX sanitizer attribution is not inferred there. Network jobs were deliberately skipped because no Network source changed, and are not counted as passing. The previous unexplained Network stalls remain separately tracked.

The two additional registered tests are catalog example goldens and catalog documentation/inventory coverage. The sanitizer selection adds catalog example rendering to the seven previously qualified components. Engine/Error production code is unchanged from the verified technical baseline; its complete suites and native evidence are reused. Logs use `phase6-final-*` under the existing private evidence directory. Final focused native execution tests the coherent implementation commit above. Earlier native runs remain historical correction evidence, not substitutes for this final run.

Actual ASan stderr excerpt (paths shortened **only in this report**, full captures retained):

```text
error[R0001]: use of freed heap memory
  --> …/cli-captures/uaf.cpp:1
  = related (deallocation)
  --> …/cli-captures/uaf.cpp:1
  = related (allocation)
  --> …/cli-captures/uaf.cpp:1
  = help: check dangling pointers and ownership
  = help: prefer smart pointers and avoid storing raw pointers/views into freed storage
```

No column or caret is invented for those line-only locations. The genuine report is not replayed by default. The fake report-shaped child's stdout/stderr and status 7 remain ordinary output/process evidence.

All final local configure/build logs contain no compiler warning lines. `phase6-final-evidence-index.json` records SHA-256, sizes and observed test summaries for 60 local artifacts, including exact command captures.

## Guarantee review

| Invariant | Implementation / regression evidence | Qualification boundary |
|---|---|---|
| One semantic presentation boundary | `diagnostics/Presentation.cpp::present_diagnostic`; `DiagnosticPresentationBoundary.cmake`; 129 migrated compiler/template/CMake/runtime rules | Compatibility helpers delegate to the same boundary. Ordinary output, progress and raw evidence are intentionally separate. Source checks are regression guards, not a proof about arbitrary future code. |
| Conservative provenance | `SanitizerEvidence.cpp::inspect`, `SanitizerDiagnostic.cpp`; evidence and real-command negative fixtures | Exact owned-child report inspection precedes sanitizer construction. Report-shaped stdout/stderr and a nonzero exit are insufficient. Same-privilege child forgery is not cryptographically prevented. Windows attribution remains unsupported. |
| Accurate locations | `ErrorHandler.cpp::reported_source_line`, compiler adapter, `SanitizerDiagnostic.cpp`; foundation/runtime tests | Unknown columns remain unknown; UBSan column 59 and related ASan lifetime/TSan access roles are covered. No renderer source-file reopening. Exact carets require evidence-backed ASCII byte columns; tabs/Unicode/unknown units receive conservative presentation. No universal build-time source snapshot guarantee. |
| Compiler/linker consistency | Bounded `ClangGccParser`, specialized rules, common ErrorHandler presentation; native/external/direct-source parity fixtures | GCC/Clang-style parsing and recognized linker rules; unrecognized backend diagnostics use category fallback with original evidence, not an invented precise code. Do not infer a complete MSVC diagnostic grammar from native runtime qualification. |
| Child streams and status | Engine `observe`, RunProcess adapters, real CLI runtime/test fixtures | Separate stdout/stderr and actual process outcome; no promise of total ordering across streams. A normal nonzero application exit is not automatically a Vix operational error. Native and script interruption completion retain their existing distinct contracts. |
| No duplicate semantic/full-log rendering | Compiler deduplication and single route ownership; recovering sanitizer and native/external CTest fixtures | Distinct findings remain distinct. Raw fallback remains when semantic interpretation is unavailable. |
| Bounded parsing and retained findings | `BoundedParseLimits`, `DiagnosticLimits`, observation/evidence tests | Compiler input 1 MiB, line 8 KiB, 64 findings, 4 KiB messages, 8 KiB per-finding raw text, 16 related notes/include frames. Semantic fields 4 KiB, 64 findings, 16 related/notes/help/evidence entries. Overflow marks incompleteness; omitted counts are not guessed. These are component limits, not a global memory or disk quota. |
| Terminal/NO_COLOR behavior | `Presentation.cpp`; exact plain/colored golden and real redirected CLI tests | Automatic color requires a supported terminal; NO_COLOR overrides explicit color. Untrusted fields are escaped. Windows requires console VT processing already enabled; no global terminal reconfiguration. |
| Public CLI contracts | Complete registered CLI suite plus accepted real-command fixtures | No new command, option or code assignment introduced; presentation refinements below are explicitly covered. Exact execution results are listed below; compilation alone is not runtime evidence. |

## Confirmed build and qualification defects

1. **Missing presenter linkage in the complete test build.** `vix_cli_native_new_project_tests` compiles NewCommand and InitCommand, and `vix_cli_dev_command_forwarding_tests` compiles DevCommand; both omitted Diagnostic/Catalog/Presentation sources after their migration. The complete Debug build reproduced undefined references to `present_diagnostic`. Both CMake targets now include the existing implementation; no alternate renderer was added.
2. **Release tests compiling away assertions.** The complete Release build reproduced `ProjectMutationTests.cpp::read` unused under `-Werror` because NDEBUG removed its callers and checks. CLI and Engine test targets now undefine NDEBUG in Debug and Release (`-UNDEBUG` on GCC/Clang; a private forced-include prelude on MSVC). Production compilation policy is unchanged. This restores checks rather than suppressing warnings. New-project, mutation and foundation Release tests passed 3/3 after the correction.
3. **Vix-owned empty archive.** Error's three `.cpp` files contained only header includes and defined no external symbols. Removing those empty translation units selects its existing header-only CMake branch, retaining `vix::error` and its exported headers. Standalone tests and installed/relocated consumers pass. No artificial anchor symbol or warning suppression was introduced.
4. **Vix-owned duplicate link entries.** CLI's CMake 3.20 policy baseline retained traditional static-library repetition even on capable Apple linkers. Guarded CMP0156 NEW enables linker-aware deduplication; guarded CMP0179 NEW preserves the first occurrence. Older CMake retains its existing behavior. This changes link generation, not warning flags or dependency ownership. Both final native macOS logs verify the correction; see hosted results below. References: [CMP0156](https://cmake.org/cmake/help/latest/policy/CMP0156.html), [CMP0179](https://cmake.org/cmake/help/latest/policy/CMP0179.html).

Follow-up revision `a4957ae`, CLI `18826ee`, corrects a second duplicate-library cause: Requests and Crypto independently discovered OpenSSL in sibling CMake scopes, creating distinct imported targets for the same archive. Discovery now occurs in their common CLI scope. A local before/after link-command comparison reduced libcrypto occurrences from two to one; both final native macOS logs confirm duplicate warnings are absent. The Dev forwarding, New and mutation Release tests pass 3/3 in 0.09 s. Their assertions remain active.

**Complete-suite fixture drift:** the first full Release run exposed two older assertions that still required an `error:` heading or raw `heap-use-after-free` wording. Captured commands correctly emitted `error[C0000]` with the compiler location and `error[R0001]: use of freed heap memory` with access/deallocation/allocation locations. The assertions now require the accepted semantic output on stderr, with source, related-role, no-duplicate and no-raw-replay checks. Both corrected real-command fixtures executed successfully; no production renderer change was needed.

**Windows unsupported utility contract:** run 47829744780 failed `ProjectMutationTests` at `recovery.acquired()` after Release assertions were restored. `util/ProjectMutation.cpp` explicitly rejects Windows acquisition with "Project mutation lock is not implemented on this platform." The test now checks that exact fail-closed result, leaves interrupted bytes/journal untouched, and retains all transaction publish/rollback checks; POSIX recovery/exclusion assertions remain intact. There are no production callers of this utility class in the inspected tree. This is an explicit unsupported internal capability, not newly implemented Windows recovery or a diagnostic runtime failure. Final fixture revision: canonical `c420e9f61de9773c7f0b2e1999a47b5c7b07c020`, CLI `5ef07a1e5839c45b1eacdd33826e72befa5411b6`; its changes from `a4957ae` are tests only.

Windows OpenSSL conversion warnings (for example C4267 in `providers/implementations/encode_decode/encode_key2any.c`, `ml_dsa_codecs.c` and KDF sources) originate in dependency provisioning and remain separately tracked. The captured provisioning also reports Strawberry Perl uninitialized-value warnings; GitHub reports the existing MSVC setup action's Node 20 deprecation. These upstream/tooling release-hygiene findings are not diagnostic implementation defects. They are not suppressed or attributed to Vix source. Historical Network stalls remain an independent release concern: targeted later passes did not establish their cause.

The full Windows archive scan additionally found 16 Vix-owned D9025 command-line warnings in the test builds: MSVC warns when `/DNDEBUG` and `/UNDEBUG` are combined. All tests passed, but that does not make the configuration warning-free. The correction replaces only MSVC test `/UNDEBUG` with `/FI` of a private prelude that undefines NDEBUG before includes. Production flags and non-MSVC test flags are unchanged; no warning suppression is used. A local `-DNDEBUG` forced-include probe verifies an assertion executes. Correction revision: canonical `ac50f2b0a8e2ee5cc05ecd5768e8c09622c1c758`, CLI `cf71216ea4028f2992b9cd02d839150bcd9848ee`, Engine `7a4c84a83c1536c75f405706e8da04b356f9e46d`; native run 47841451225 passed with zero D9025 warnings. Its Windows log contains 1008 upstream OpenSSL warning lines and one CI-action deprecation warning; no Vix-owned compiler warning remains in that run.

## Technical-baseline local qualification (retained evidence)

Local complete CLI builds use GCC 13.3.0 and system OpenSSL 3.0.13 headers/libraries; the unrelated `openssl` executable on PATH reports 1.1.1w and is not the linked dependency. This is CLI diagnostic qualification, not HTTP/TLS backend qualification or a change to its supported dependency policy. Hosted qualification provisions verified OpenSSL 3.5.9.

Technical-baseline artifacts are under `.vix/diagnostics-research/phase6-1-*`. The following 96-test results precede the two new catalog tests; final 98-test executions are recorded under Consolidated final regression. Initial failed builds remain retained alongside correction results.

| Configuration / scope | Observed result |
|---|---|
| Engine complete Debug suite | 20/20 passed, 1.75 s (final test configuration) |
| Engine complete Release suite, assertions active | 20/20 passed, 2.10 s |
| Engine complete ASan + UBSan suite, leak detection enabled | 20/20 passed, 3.89 s (final test configuration), outside ptrace sandbox |
| Error standalone Debug | 1/1 passed |
| Installed and relocated Error consumer | Existing Error test program compiled with C++20 warnings-as-errors, ran successfully, and verified imported target is INTERFACE_LIBRARY; original installation moved before relocated configuration |
| CLI complete Debug | 96/96 passed, 217.30 s |
| CLI complete Release | 96/96 passed, 102.11 s; initial 94/96 exposed the two corrected fixture mismatches, retained as evidence |
| CLI focused Clang ASan + UBSan + LeakSanitizer | 7/7 passed, 10.67 s after final configuration (earlier run 8.83 s); Clang 17, ASAN_OPTIONS=detect_leaks=1 and UBSAN_OPTIONS=halt_on_error=1, outside ptrace; no findings |

Complete suites are not replaced by selected-test counts. Unsupported, blocked, skipped and not-run cases must be recorded distinctly. Existing Phase 5C sanitizer experiments are reused where source is unchanged, including genuine ASan/UBSan/TSan and recovering UBSan captures; replay/parser checks are not new genuine sanitizer executions.

## Reproduction and coverage

Existing caches preserve all configured dependencies under the canonical workspace. Representative commands (run real-process/sanitizer fixtures outside ptrace sandbox):

```sh
cmake -S modules/cli -B .vix/diagnostics-research/cli-tests -DCMAKE_BUILD_TYPE=Debug -DVIX_CLI_BUILD_TESTS=ON
cmake --build .vix/diagnostics-research/cli-tests --parallel 4
ctest --test-dir .vix/diagnostics-research/cli-tests --output-on-failure
cmake -S modules/cli -B .vix/diagnostics-research/cli-release -DCMAKE_BUILD_TYPE=Release -DVIX_CLI_BUILD_TESTS=ON
cmake --build .vix/diagnostics-research/cli-release --parallel 4
ctest --test-dir .vix/diagnostics-research/cli-release --output-on-failure
ASAN_OPTIONS=detect_leaks=1 UBSAN_OPTIONS=halt_on_error=1 ctest --test-dir .vix/diagnostics-research/engine-asan-ubsan --output-on-failure
ASAN_OPTIONS=detect_leaks=1 UBSAN_OPTIONS=halt_on_error=1 ctest --test-dir .vix/diagnostics-research/phase6-1-cli-asan --output-on-failure -R '^vix_cli_(diagnostic_foundations|sanitizer_evidence|clang_gcc_parser|runtime_diagnostics|backend_capture|child_setup|cmake_build_errors)_tests$'
```

The sanitizer caches use `-fsanitize=address,undefined`; CLI uses Clang 17, Engine GCC 13.3. The relevant final configure/build/test logs and the initial failed runs are retained under `phase6-1-*`; `phase6-1-local-evidence-index.json` records byte lengths, SHA-256 and CTest summaries. The Debug/Release inventory JSON files each record all 96 registered CLI tests. The aggregate contract executable also invokes nested shell fixtures; these are not added again to the CTest count.

Concrete covered cases include catalog uniqueness, exact colored/plain presentation, escaping, unknown/inferred coordinates, UBSan column 59, compiler warnings and candidate notes, overflowing coordinates, 10,000-line parser caps, long-message/input rejection, missing/mismatched/unsafe report artifacts, recovering reports, fake sanitizer-shaped output, ordinary child streams, compiler/backend parity, and test-output duplication. Engine observation exercises binary stream separation, 20 MiB per stream with bounded evidence, incremental progress, returning backpressure sinks, cancellation, timeout, descendant-held pipes and POSIX signal evidence. Assertions in test targets remain active in Release. Error's standalone test uses explicit checks unaffected by NDEBUG.

No new broad HTTP/TLS, Network, Print, Input, Args, fuzz or memory campaign was run. Prior real sanitizer execution evidence remains scoped to its actual platform/runtime; no fresh blanket TSan qualification is claimed.

## Technical-baseline native evidence and capability matrix

Technical-baseline focused qualification uses [run 47841451225](https://github.com/vixcpp/vix/actions/runs/47841451225), canonical `ac50f2b`, CLI `cf71216` and Engine `7a4c84a`. The preceding [run 47835787880](https://github.com/vixcpp/vix/actions/runs/47835787880) at `c420e9f` passed on all five platforms, but complete warning readback exposed the MSVC D9025 issue described above. Prior [run 47829744780](https://github.com/vixcpp/vix/actions/runs/47829744780) exposed the remaining duplicate OpenSSL target and Windows unsupported-recovery assertion. Follow-up [run 47833974267](https://github.com/vixcpp/vix/actions/runs/47833974267) verified warning removal on both macOS architectures at identical production/build source `a4957ae`, but still failed the old Windows assertion. Those failures are correction evidence, not final passes. The final test-only correction passed on all five native platforms below. Network qualification was intentionally skipped and is not counted as a pass.

Technical-baseline run `47841451225` at `ac50f2b`: the 13-test CLI foundation selection comprises the retained ten plus New-project, mutation and Dev-forwarding tests. It is not the complete 96-test CLI suite.

| Native job | Foundations | Engine process | Error dependency | Pre-exec | Real-command checks | Result |
|---|---|---|---|---|---|---|
| Linux x86_64, 146706054158 | 13/13, 0.63 s | 2/2, 1.00 s | 1/1 | 1/1 | 4/4, 12.88 s | Passed; no compiler-warning lines |
| Linux ARM64, 146706054180 | 13/13, 0.49 s | 2/2, 1.01 s | 1/1 | 1/1 | 4/4, 8.15 s | Passed; no compiler-warning lines |
| macOS ARM64, 146706054267 | 13/13, 1.08 s | 2/2, 1.10 s | 1/1 | 1/1 | 4/4, 25.00 s | Passed; no compiler/linker-warning lines |
| macOS x86_64, 146706054291 | 13/13, 2.24 s | 2/2, 1.08 s | 1/1 | 1/1 | 4/4, 41.93 s | Passed; no compiler/linker-warning lines |
| Windows x86_64 MSVC, 146706054360 | 13/13 | 2/2, 0.29 s (also passed before provisioning) | 1/1 | Not applicable | 2/2 runtime/control | Passed; D9025 absent; upstream warnings retained |


| Capability | Linux x86_64 / ARM64 | macOS ARM64 / x86_64 | Windows x86_64 MSVC |
|---|---|---|---|
| Semantic foundations, rule/location/renderer tests | Verified in Phase 5C | Verified in Phase 5C | Verified in Phase 5C |
| Native and script runtime stream/status/control behavior | Verified in Phase 5C, POSIX terminal semantics | Verified in Phase 5C, POSIX terminal semantics | Verified actual binary pipe, stdin/argv/env/cwd/exit and CTRL_BREAK fixtures in Phase 5C |
| Corroborated sanitizer destination inspection | POSIX implementation and executed fixtures; exact runtime capability remains toolchain-specific | POSIX implementation and executed supported fixtures; no blanket sanitizer-runtime equivalence claim | Unsupported; preserve raw backend evidence |
| Genuine TSan reports | Prior Linux real-process evidence retained; not a fresh universal runtime guarantee | Do not infer genuine TSan execution from parser or other sanitizer cases | No corroborated attribution |
| New build-warning corrections | Verified local builds and both native Linux jobs | Both final macOS jobs passed with empty-archive and duplicate-library warnings absent | Fixtures and header-only checks passed; D9025 absent after the correction |
| Full registered CLI and Engine suites in this phase | Local x86_64 results above; do not extrapolate full-suite evidence to ARM64 | Focused evidence only | Focused evidence only |

Android, WASI, Windows ARM64 and other unexecuted combinations receive no new diagnostic runtime qualification in this phase.

## Preserved resource and operational limitations

- Observation retains at most the configured combined evidence budget (default 16 MiB) while forwarding separately; bounded retention does not truncate ordinary forwarded bytes. Sink closure and capture incompleteness are explicit.
- Synchronous sinks/callbacks must return promptly. There is no universal nonblocking-output or cancellation-latency guarantee while a sink blocks.
- Descendant-held descriptors use the existing post-exit drain grace and explicit incomplete-capture state; no promise to wait indefinitely for all descendants.
- Sanitizer inspection is bounded to 16 MiB and 64 retained findings; this is **not** a disk quota. General native backend and sanitizer files can grow on disk while their producers run.
- Normal teardown attempts cleanup. Abnormal termination or cleanup failure can leave private artifacts; later invocations do not adopt stale reports. Guaranteed crash cleanup and global temporary-file sweeps are not claimed.
- Interactive PTYs can transform bytes and merge terminal behavior; they are not binary-equivalent to pipe capture.
- No authentication against malicious same-privilege child code, universal source snapshot, universal Unicode column interpretation, or universal sanitizer support is claimed.

## Proposed definitive catalog and documentation

The [catalog](../diagnostics/README.md) retains all 27 existing assignments across C, L, R, B, M, P, G, T and A. No new number is assigned and every entry remains provisional. Category `0000` fallbacks deliberately cover both unrecognized backend findings and established specialized explanations without a justified separate stable identity. No code is assigned from rule/file/registration order.

The [source inventory](../diagnostics/rule-inventory.md) maps all 129 components: 12 compiler rules, 39 template rules, 39 runtime interpreters and 39 CMake classifiers. Compiler suggestions do not independently select identity; the existing bounded compiler adapter does. Runtime rule matches do not establish sanitizer provenance; the corroborated-report adapter remains authoritative for R0001–R0003. CMake first-match configuration context remains explicit. No interpreter knowledge or domain issue identity was removed.

Each of the 27 code pages documents meaning, exact attribution conditions, causes, reproduction, correction guidance, related codes and backend/platform limitations. Backend wording heuristics and route-specific coverage are stated rather than advertised as universal classifications. Fallback codes have no fabricated universal fix. Structured replay examples are labeled separately from real command/sanitizer execution.

The C++ catalog now points to the corresponding code page. Regression checks require matching code/identity, all seven documentation sections, provisional status, complete source inventory and valid local documentation links. Approval rules prohibit reassignment of published meanings; freezing those assignments requires human review.

## Visual refinement and executable examples

The existing `present_diagnostic()` remains the only semantic renderer. Changes are limited to presentation:

- Continuation lines align with the message text for headings, notes, help and related messages.
- Multiline inline labels account for the full verified range width. The previous continuation indentation was too short even for a one-character caret.
- Identical related role/message text is printed once, preserving the semantic role.
- Note severity uses cyan rather than the error red accent; warning yellow and error red remain distinct.
- Existing verbose policy exposes available origin, original domain issue code and claim basis alongside evidence references. These fields are escaped like all other untrusted fields.

No source files are reopened, coordinates invented, sanitizer attribution weakened or output streams merged. Plain/ANSI text parity, NO_COLOR, source fidelity and resource limits remain regression requirements.

The new `vix_cli_diagnostic_catalog_examples_tests` renders all 27 codes into exact tracked [plain](../../modules/cli/tests/golden/diagnostic-catalog.plain.txt) and [ANSI](../../modules/cli/tests/golden/diagnostic-catalog.ansi.txt) goldens. These are executed renderer examples built from explicitly constructed semantic data, not claims that a live backend emitted every example. Existing foundation goldens independently verify range-width alignment, unknown columns, roles, color, controls and verbosity. Native manifest/package adapter tests additionally verify precise versus fallback identity preservation.

Example output from the executable fixture:

```text
error[C0002]: expected an expression
              before ';'
  --> example.cpp:12:13
   |
12 | int value = ;
   |             ^  an expression is required
                    provide the intended value
  = note: the compiler reported this source range
          no source search was performed
  = help: check the initializer
          choose the value required by the program
```

The [presentation policy](../diagnostics/presentation.md) documents terminal behavior, provenance, source annotations and known limitations. The documentation compiler/linker examples were checked with GCC 13.3.0 using C++20: **18 compiler/linker invocations passed their expected outcomes** (nine failing/warning examples and nine corrected examples). Raw stdout/stderr, commands and statuses are retained in `.vix/diagnostics-research/phase6-catalog/compile-examples/results.json`. This is actual compiler/linker execution, distinct from constructed semantic goldens and actual Vix command capture. The overload example uses a function template because a simple missing non-template argument can produce an unsupported "too few arguments" wording and correctly fall back to C0000. Seven additional actual Vix direct-source commands passed their expected outcomes: syntax C0002 (exit 1), missing header C0001 (1), unresolved symbol L0001 (1), healthy separate stdout/stderr (0), fake sanitizer-shaped output (7, no R diagnosis), genuine ASan use-after-free R0001 (134, one finding with allocation/free roles), and UBSan overflow R0002 (1). `phase6-catalog/cli-captures/results.json` retains commands/status/byte counts and separate exact stdout/stderr files. All captures used NO_COLOR, with no raw ANSI escape bytes in stderr. Compiler prose remains backend-owned; escaped backend control sequences may remain visible rather than being executed. Specialized help is heuristic guidance, not a guaranteed correction for every source program.

## Remaining release concerns and review boundary

- **No unresolved diagnostic product defect was found in the completed Phase 6 checks.** This conclusion is bounded by the tested routes and configurations; it is not a proof of all future behavior.
- **Unsupported capabilities:** Windows sanitizer report attribution; Windows recovery/exclusion in the dormant `util::ProjectMutationLock`; unexecuted platforms/runtime combinations. These are not passing capability results.
- **Resource limitations:** disk growth, blocking sinks, abnormal-termination cleanup and PTY transformations remain as documented above.
- **Separate release-hygiene concerns:** upstream Windows OpenSSL/Perl and CI-action warnings, plus the historical unexplained Network stalls. Passing later Network investigation did not explain those stalls. None was hidden by suppression or arbitrary timeout changes.


Phase 6 stops for human review of the proposed definitive catalog and visual refinement. Numeric assignments remain provisional until public approval and stability freeze. No new public command, option, release publication or default-branch push is introduced.

Final readback edits change documentation only: they record run 47874114589 and clarify reproduction commands. They do not alter the tested CLI, Engine, Error or workflow revision. Existing private artifacts and unrelated CLI `.vix/` files remain preserved. No default branch, tag, public code freeze or release was pushed.
