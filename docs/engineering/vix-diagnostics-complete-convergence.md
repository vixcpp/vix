# Vix diagnostics Phase 5C: production convergence review

Status: **Phase 5C implementation and the five-platform focused native execution gate are complete within the documented scope. Ready for human review before Phase 6.** Diagnostic codes remain provisional; visual identity is unchanged. This is not full-suite release qualification, a warning-free build claim, sanitizer capability parity, or publication approval.

## Authoritative final state (2026-12-07)

Tested canonical revision: **`b767b01bd3bb04cfab90ae161a59a053229cfd50`** on `next`, with CLI **`2b75e95b3776382c5bfeb015f4a5019f89dd5049`** and Engine **`64b42a60fcc1df4836001f974b1c397c5a85fd22`**. The report-only closure commit retains exactly these implementation/test/workflow revisions and is the proposed Phase 6 review baseline. No Phase 6 implementation has begun. Only authorized `integration/diagnostics-qualification` remote branches were updated; submodule commits were reachable before canonical pushes.

Run [47775132421](https://github.com/vixcpp/vix/actions/runs/47775132421) completed successfully on all five native platforms:

| Platform | Job | Foundation / Engine / pre-exec / real-command results |
|---|---|---|
| Linux x86_64 | 146480528543 | 10/10 (0.64 s); 2/2 (1.01 s); 1/1 (0.01 s); 4/4 (13.93 s) |
| Linux ARM64 | 146480528571 | 10/10 (0.69 s); 2/2 (1.30 s); 1/1 (0.01 s); 4/4 (11.32 s) |
| macOS ARM64 | 146480528599 | 10/10 (1.16 s); 2/2 (1.07 s); 1/1 (0.01 s); 4/4 (19.69 s) |
| macOS x86_64 | 146480528494 | 10/10 (2.77 s); 2/2 (1.12 s); 1/1 (0.01 s); 4/4 (42.15 s) |
| Windows x86_64 MSVC | 146480528557 | 10/10 (0.74 s); 2/2 (0.33 s); POSIX pre-exec inapplicable; runtime observation/control 2/2 (9.10 s) |

Windows additionally passed the early Engine selection (2/2, 0.36 s) and the directly compiled runtime-control executable. These repeats are not additional unique test cases. Each POSIX job has 17 selected CTest entries; Windows has 14 unique entries, with early repeated checks. No selected test failure or timeout remains in the final run. Unrelated Network/Foundation and HTTP/TLS campaigns were not rerun.

### Actual execution coverage

`tests/WindowsRuntimeObservation.py` executed **both native Vix projects and CMake-backed scripts** through the real CLI. For each route it requires READY before supplying stdin, exact literal arguments containing spaces/quotes/shell metacharacters, an inherited environment value, the same existing working directory, exact application stderr, 300,000 bytes of stdout and a 300,000-byte stderr prefix containing NUL/LF, and actual exit status 7. A separate READY-gated invocation keeps stdin open while sending CTRL_BREAK: native exit 130 and script exit 0 preserve the existing distinct command contracts, with interruption progress and no false semantic runtime error. The fixture passed in **8.00 s**; success output is hidden by CTest's normal output-on-failure policy, so the hosted passing assertion result—not an invented terminal transcript—is the evidence.

`WindowsRuntimeControlTests.cpp` passed in **1.09 s**: timeout returns public 124 while retaining native termination 130 and child identity/progress; readiness-gated cancellation returns 130, retains incomplete evidence, and emits no false operational failure. Engine process/observation tests cover empty-environment isolation, overrides, stream/process ownership and retirement. These focused cases do not prove every possible console topology or scheduling interleaving.

The four POSIX real-command fixtures cover build diagnostic parity, execution paths (including companion artifacts), corroborated runtime sanitizer output and negative fake-report cases, and test-command output. The 10 foundation tests include semantic/catalog/renderer, bounded parser/capture, evidence ownership, domain adapters, runtime location/rule regressions, CLI validation and the presentation boundary. Accepted prior sanitizer and migration evidence remains applicable; this final focused matrix is not a new full sanitizer campaign.

### Corrections that closed the native gate

- CLI `772b67e`: launch-only hooks now resolve real CMake executable artifacts through existing `nameOnDisk` selection and validate backend ownership/file existence. Companion/debug artifacts no longer prevent native startup. A real-command regression reproduced the old failure before passing after the fix.
- CLI `d2c14fd`: the Windows cwd fixture checks absolute directory identity with `samefile`, retaining the exact-directory requirement while accepting equivalent 8.3/long path spellings.
- CLI `0004db3`: Windows script CMake configure/build use existing structured RuntimeLaunch/Engine observation instead of incompatible `cmd.exe`/CRT quoting and shell build redirection. Jobs use CMake `--parallel` for the selected Ninja backend. Instrumentation options remain intact.
- CLI `2b75e95`: generated script source/dependency/include/library paths use generic filesystem separators. A minimal CMake reproduction confirmed native backslashes caused the reported `Invalid character escape '\U'`. The hosted final fixture verifies configure, build and execution with these corrections. Its USERPROFILE cache is isolated and bounded failure dumps include generated CMake files.

Run 47761079732 is retained as the original completed evidence: four POSIX passes, Windows successful native CMake build followed by artifact-selection failure. Runs 47765066722, 47768566490 and 47772053367 exposed successive cwd-fixture, shell-launch and generated-path failures. They are not counted as Windows passes; detailed chronology below preserves each result.

### Evidence and remaining limitations

Full final hosted logs are retained locally at `.vix/diagnostics-research/phase5c-final-47775132421-logs.zip`, SHA-256 **`97c21aa69e47de40a47239a90aacd7308caf3d98f5d88e441be042c9be5c3a3f`**. Earlier failure logs and local before/after regressions remain under the same research directory. Private CLI artifacts are preserved.

Windows sanitizer report attribution remains **unsupported**. Requested instrumentation/raw backend behavior is not evidence of corroborated report ownership; this fixture explicitly uses instrumentation off to qualify transport independently. Native GCC/Clang/Apple/MSVC sanitizer equivalence is not claimed. Sanitizer and general backend-log disk growth, blocking sinks, abnormal-termination cleanup and PTY transformations remain the explicit limitations below. Windows script build retained logs now use the existing 16 MiB combined observation bound; this is not a quota for arbitrary backend or application files.

Both Linux job logs contain no compiler-warning lines. Each macOS job retains one empty-archive warning and three duplicate-library linker warnings. Windows OpenSSL provisioning emits upstream conversion warnings; no warning suppression or blanket warning-free qualification is claimed. These build-hygiene observations remain for release review, separately from the closed native execution gate. Historical Network stalls remain unexplained despite passing targeted investigation; no new Network claim is made here.

### Consolidated presentation inventory

| Path | Classification and current implementation |
|---|---|
| 51 compiler/template rules, 39 CMake classifiers, 39 runtime rules | **Migrated.** Specialized semantic construction; common presentation boundary. Prior accepted regression evidence remains applicable; runtime source suffix correction receives targeted coverage. |
| Compiler/linker, native/external/direct-source errors and warnings | **Migrated.** Existing bounded parser, domain adapters, fallback codes and common presenter. Original evidence is separate from diagnostic titles. |
| Watch and warning history | **Migrated semantic output.** Existing bounded history remains; watch redraw, interruption, successful termination and navigation are ordinary output. |
| Standalone diagnostic `Style::hint` calls | **Migrated.** 41 adjacent error/help groups now construct one diagnostic with help; 28 remaining diagnostic tips/warnings use the existing semantic model. The 12 remaining hint sites are allowlisted ordinary navigation, user interruption, successful status, routing help or technical graph fallback. Architectural checks reject additions outside that inventory. |
| POSIX pre-exec setup failures | **Migrated.** A close-on-exec pipe transmits a fixed stage/errno record to the parent. Only the parent allocates/presents the diagnostic. EOF means successful exec; truncated records are capture failure. Parent collection occurs after child retirement, so it does not block cancellation progression. Existing post-fork environment preparation is not claimed to be wholly async-signal-safe. |
| CLI validation, toolchain, manifest, package, Registry, installer/SDK and orchestration issues | **Migrated through existing adapters and compatibility delegation.** Domain codes/subjects are retained where supplied. String-only legacy failures use category fallback; no invented detailed identity. Init additionally retains filesystem error category/value and manifest write subject. Normal help, installation progress and success output remain ordinary. |
| Normal nonzero application exit | **Legitimate process status.** Displayed as `program exited with status N`, preserving actual exit status; it is not automatically error[R0000]. Genuine Vix launch/capture failures remain semantic. |
| Windows runtime | **Verified on MSVC x86_64.** Engine owns structured launch, separate streams and process status. Real native/script stdin, argv, environment, cwd, binary streams, exit and console-interruption assertions passed. Adapter timeout is 124 with underlying termination status retained; readiness-gated cancellation preserves incomplete evidence without a false operational diagnosis. Windows CMake script configure/build now use structured Engine launch. |
| Windows sanitizer report attribution | **Explicitly unsupported.** Requested instrumentation and raw backend evidence remain intact; arbitrary output is not attributed to a sanitizer. |
| Ordinary output / help / progress / technical logs | **Legitimate non-diagnostic output.** Not routed through semantic presentation. |

`DiagnosticPresentationBoundary.cmake` now covers the remaining hint inventory, bans child-local setup renderers and Windows CMake full-file replay/system launch, in addition to all 129 interpreters. No new model, renderer or catalog was added. Source-level checks are regression guards, not a proof about every possible future code path.

### Capture bounds and retention policy

Windows `CMakeBuild.cpp::run_process_live_to_log` now uses Engine observation with structured argv/environment instead of parent environment mutation, shell execution and full-file replay. It forwards incrementally to the existing observer and binary backend log, retaining only 4 KiB for summary. Sink/log failure marks capture incomplete; child status is retained. Backend query capture on both platforms retains at most 1 MiB and explicitly reports incompleteness; consumers refuse incomplete query results. The focused fixture forwards and logs all **4 MiB** while verifying the separate 1 MiB capture cap.

Native backend logs are replaced for the selected build context on the next invocation and retained in that context for inspection until context cleanup. A crash may leave a partial log, which is not evidence of capture completeness. Full backend log disk size is **not bounded**. POSIX live build presentation now flushes newline-free display fragments at 64 KiB (at most one 16 KiB read beyond that threshold before flushing). Continuations bypass progress classification; the regression verifies exact 4 MiB display bytes without synthetic newlines. Synchronous output callbacks can block; the system does not promise cancellation latency while a caller blocks inside its sink.

Sanitizer report directories remain private per invocation, with exact child ownership, safe artifact inspection and bounded retained/inspected evidence. Normal teardown attempts cleanup. Forced termination, host failure or cleanup failure can leave stale directories: subsequent invocations neither adopt them nor treat them as evidence. Manual removal must establish ownership and inactivity; no broad shared-temp sweep is introduced. A 16 MiB inspection limit is **not a disk quota**. Runtime report growth remains unbounded while the instrumented process runs. No global file-size restriction is applied to the application. PTY text/terminal transformations remain distinct from binary pipe capture.

### Preserved actual terminal capture at CLI 9fe78fe

`vix run --not-a-vix-option` exits **2**, with empty stdout and this exact stderr:

```text
error[A0000]: Unknown run option: --not-a-vix-option
  = help: Use: vix run --help
```

The corresponding build command has the same code/help structure and exit 2. Unknown top-level commands exit 1 with `error[A0000]: unrecognized subcommand`. Captures are retained in `phase5c-final-gates-terminal-captures.json`. The refreshed source-level inventory is `phase5c-final-gates-emission-inventory.json`; ordinary stderr and raw evidence entries are not automatically diagnostic defects.


## Historical evidence — superseded checkpoints

All pending/open-gate statements below describe their named earlier revisions. The authoritative final status and current limitations are above; these records are retained to avoid losing failures or retroactively claiming success.

### Generated script path correction

Run **47772053367**, canonical **edf6f68** / CLI **0004db3**, compiled the Windows correction and again passed the complete native runtime fixture. Script configure now reached CMake but failed at generated `CMakeLists.txt:144` (`add_executable`). A local minimal CMake reproduction using the generator's quoted, doubled-backslash Windows source path produced `Invalid character escape '\U'`, confirming that source-path re-evaluation still rejects native backslashes. Script source, dependency, include and library-directory fields now emit filesystem generic spellings. Arbitrary compiler options are not rewritten. The Windows fixture also isolates USERPROFILE (its supported cache root) and includes generated CMake files in bounded failure captures; previously script evidence lived outside the fixture's HOME-only root.

Local strict build had no compiler warnings. Parity, execution-path and architectural-boundary regressions passed. The script dependency-path test initially encountered the documented LeakSanitizer/ptrace sandbox incompatibility, then passed **1/1 in 0.54 s** outside that sandbox without disabling leak detection. Raw evidence: `phase5c-windows-edf6f68.log`, `script-cmake-backslash/configure.log`, `phase5c-script-path-build.log`, and `phase5c-script-path-tests.log`. The corrected script route requires another native execution result before closure.

### Windows script follow-up

Run **47768566490** passed all four POSIX jobs. Windows job **146459349919** passed the complete native fixture: readiness before stdin, literal argv, environment, cwd identity, exact 300,000-byte stdout and stderr prefixes with embedded NUL/LF, exit 7, and READY-gated CTRL_BREAK with stdin kept open and native status 130. The timeout/cancellation adapter passed too. The script configure step then failed before compilation with `The filename, directory name, or volume label syntax is incorrect.` This is retained in `phase5c-windows-ad17410.log`; script execution remains unqualified at this checkpoint.

The Windows script configure route passed shell syntax through Engine's CRT argv quoting into `cmd.exe /C`; cmd.exe does not implement that argument-quoting grammar. Configure and build now launch CMake directly through the existing RuntimeLaunch/Engine observation path, with structured arguments and cwd. Build uses CMake's portable `--parallel` option instead of MSBuild `/m` for a Ninja generator. Existing instrumentation options are preserved. Windows script build evidence now uses the existing bounded observation retention rather than shell redirection; no disk-quota claim is made for other backend/sanitizer paths. POSIX behavior is unchanged. The local build emitted no compiler warnings; diagnostic parity, execution paths and architectural boundary passed **3/3 in 4.98 s**. Native Windows execution of the correction is still required.

### Current native qualification checkpoint

Run [47765066722](https://github.com/vixcpp/vix/actions/runs/47765066722), canonical **cee0e2d** / CLI **772b67e** / Engine **64b42a6**, passed all four POSIX jobs. Each passed 10 diagnostic foundations, 2 Engine tests, 1 pre-exec test and 4 real-command tests. Real-command durations were 9.59 s (Linux x86_64), 11.83 s (Linux ARM64), 21.67 s (macOS ARM64), and 42.76 s (macOS x86_64).

Windows job **146448300105** verified the production artifact-selection correction: the native executable started and passed readiness, stdin, literal argument and environment assertions. The cwd fixture then failed because `std::filesystem::current_path()` retained the valid `C:/Users/RUNNER~1/...` spelling while Python `resolve()` expanded it. CLI **d2c14fd** requires exactly one absolute reported cwd and checks `os.path.samefile` against the expected existing directory. It does not accept a different directory or remove the cwd requirement. Python compilation passed. The hosted failure's output is retained in `phase5c-windows-cee0e2d.log`. Engine tests and the timeout/cancellation runtime-control test passed; binary bulk and console scenarios were not reached, so the native gate remains open at this checkpoint.

Run [47768566490](https://github.com/vixcpp/vix/actions/runs/47768566490), canonical **ad1741080d1987b2428604055ae123b80a1071ea** / CLI **d2c14fdc42e968804d1b6d9e2ecde1aeb8d74c29**, is the revision-specific follow-up. Production source is unchanged from cee0e2d; only the cwd fixture changed.

### Final native execution follow-up

Run [47761079732](https://github.com/vixcpp/vix/actions/runs/47761079732), source revision **ad779fb** / CLI **3cc5fc4** / Engine **64b42a6**, completed with all four POSIX jobs successful. Windows successfully configured and linked the native `app.exe`, verifying the CMake path correction, then failed before launch: `runnable target must have exactly one observed TargetArtifact`. Its early Engine/process and timeout/cancellation checks passed; subsequent foundation steps were skipped, not passing results.

CLI **772b67e** corrects this distinct production defect. A launch-only hook was incorrectly treated as an injected configure/build snapshot. Real CMake builds can report companion artifacts; launch-only hooks now use the existing `nameOnDisk` executable resolver and backend ownership/file-existence validation. Injected build snapshots retain their existing strict contract. A real CLI regression adds a representative companion artifact to genuine CMake File API metadata: it failed with the exact hosted message before the correction, then passed. Native runtime, execution-path and presentation-boundary tests passed **3/3 in 3.05 s**; the captured rebuild had no compiler warnings. This scripted companion-artifact regression does not claim that Linux naturally emits MSVC debug artifacts.

Raw evidence: `.vix/diagnostics-research/phase5c-final-windows-job.log`, `phase5c-companion-before.log`, `phase5c-companion-after.log`, and `phase5c-companion-build.log`. The new source revision requires its own hosted result before closure. Prior macOS logs contain linker duplicate-library and empty-archive warnings; Windows OpenSSL provisioning contains upstream conversion warnings. These are not represented as warning-free builds.

### Previous qualification chronology (superseded by the follow-up above)

Run [47698604006](https://github.com/vixcpp/vix/actions/runs/47698604006), canonical **2f0d728**, CLI **d504bf5**, Engine **64b42a6**, completed. Linux x86_64/ARM64 and macOS x86_64/ARM64 passed their complete focused jobs, including the portable pre-exec fixture, diagnostic foundations and real CLI regressions. This resolves the previous macOS fixture qualification gate. Windows passed **10/10** diagnostic foundation tests, **2/2** Engine process/observation tests, and the runtime-control fixture (timeout and cancellation). The Windows source-coordinate overflow correction is now natively verified.

Windows job **146237237310** failed the real-command fixture before application startup:

```text
AssertionError: ('native', [b''], b'',
 b'error[B0000]: Native run build failed\r\n'
 b'  = help: run with --verbose to inspect the retained build output\r\n')
```

The remaining Windows native/script execution gate is **unresolved**, not an environmental waiver. The fixture previously deleted the failed project and omitted child status. It now retains failed files, reports actual status, and prints bounded tails of backend logs (64 KiB/file, 256 KiB total). Successful fixture cleanup is unchanged. No assertion or timeout is relaxed.

CLI **8c8581f** also corrects confirmed loss of structured native configuration/setup context: RunCommand invoked the compiler fallback on empty captured streams, while `from_native_failure` discarded every build-failure diagnostic under the assumption that it was already forwarded. Empty-stream failures now go through the existing domain adapter; their context is retained with a 4 KiB presentation bound and explicit incompleteness. Failures with backend output continue using specialized parsing and do not replay the context. Domain code and optional project identity remain intact. Unit coverage checks both paths and the bound. Linux strict rebuild and **4/4** focused regressions passed in 4.49 s (`phase5c-native-context-build.log`, `phase5c-native-context-tests.log`). The underlying native build cause is identified and corrected below; the rerun must verify that correction and then exercise stdin/argv/environment/cwd/binary output/status and console interruption. Existing Windows sanitizer-attribution limitations remain unchanged.

The added local end-to-end missing-compiler fixture exposed a second presentation inconsistency: native run/test passed runtime category to the presenter for build failures, overriding their semantic build identity. CLI **7b42a85** selects the build category for these results and adds an actual native-run regression requiring exactly one B0000, retained missing-compiler context, and no runtime error heading. Unit/context tests remain intact. The parity regression passed (2.32 s); the native test and parity contracts passed together outside the tracing sandbox (**2/2**, 4.68 s). A private retained sandbox reproduction confirms `LeakSanitizer does not work under ptrace` in `ctest-context-sandbox/native-failure/stdout`; assertions and leak detection were not disabled.

Run [47756373374](https://github.com/vixcpp/vix/actions/runs/47756373374) at canonical **b8f54c9** / CLI **8c8581f** has passed Linux x86_64, Linux ARM64 and macOS ARM64. macOS x86_64 subsequently passed too; the Windows failure is detailed below. CLI 7b42a85 is a later local category correction, not retroactively covered by those results.

The completed Windows job **146420629939** in run 47756373374 passed its ten diagnostic foundation tests, both Engine tests and runtime control, then exposed the native build cause exactly:

```text
CMake Error at CMakeLists.txt:4 (add_executable):
  Syntax error in cmake code when parsing string
    C:\Users\RUNNER~1\...\native\native.cpp
  Invalid character escape '\U'.
```

`PackageBuildGraph.cpp` emitted native `path::string()` spellings into generated CMake. It now uses `generic_string()` for source, include and package-prefix paths. Linux graph generation/build/run, diagnostic parity and execution-path regressions pass **3/3**, 5.66 s (`phase5c-cmake-paths-tests.log`). This corrects a demonstrated production portability defect; Windows verification remains required. The raw hosted failure excerpt is retained as `phase5c-windows-native-build-hosted.txt`.

A readiness-gated actual Linux native `vix run --diagnostics=off` SIGINT probe preserved exit **130**, empty stderr and ordinary interruption progress. Its PTY bytes are explicitly `READY\r\n`, not binary pipe LF. The Windows fixture had incorrectly assumed the script route's legacy zero interruption exit for native runs too. It now requires native **130** and script **0** separately; no production status normalization was changed. This is a fixture-contract correction backed by native execution and the existing command call paths, not Windows execution evidence. The Windows command test is moved ahead of foundation target compilation on the next run to expose its remaining failures earlier; all foundation coverage remains.

Current implementation revision is canonical **ad779fbdefc9d402968a9202b572e0fc6a7b412e**, CLI **3cc5fc4a8d2e0ec5c80a79b73f5397d9c97b2ce1**, Engine **64b42a60fcc1df4836001f974b1c397c5a85fd22**. Run [47761079732](https://github.com/vixcpp/vix/actions/runs/47761079732) is executing this revision. Windows runtime execution now precedes the foundation target builds, with all foundation tests retained afterward. Native success for this revision is pending; no closed Phase 5C claim is made.

This section supersedes older pending statements below. No complete Phase 5C qualification is claimed until the real Windows command fixture passes or a precise capability blocker is established.

### Windows defects and revision-specific evidence

Engine `64b42a60fcc1df4836001f974b1c397c5a85fd22` corrects a production environment isolation defect. `ProcessWindows.cpp::execute` previously passed a null environment pointer when the explicit environment map was empty, even with inheritance disabled. `CreateProcessW` interprets null as parent inheritance. The correction supplies a double-NUL empty block and `CREATE_UNICODE_ENVIRONMENT`. Tests retain the requirement that parent PATH is absent and additionally exercise explicit overrides and the observation path. This is not environment normalization or a relaxed fixture.

Run [47692910854](https://github.com/vixcpp/vix/actions/runs/47692910854), at **5e51a27**, completed successfully on Linux x86_64, Linux ARM64, macOS ARM64 and macOS x86_64. Both macOS results verify the C++20 manifest fixture correction. Windows job **146219289932** instead failed `RuntimeDiagnosticsTests: overflowed source line accepted` (8/9 CLI tests passed); Engine and real Windows command steps were not reached. Do not conflate this with the preceding run's environment failure.

The runtime source suffix check now uses the literal filename suffix rather than Windows `filesystem::path::extension` alternate-data-stream interpretation. Otherwise retrying a later colon could reinterpret an overflowing line number as part of a source filename and accept the following column as a line. Existing overflow assertions are retained, with an additional project-mode case lacking a source hint. Windows foundation tests in run 47698604006 subsequently verified this correction.

### Executed focused validation and remaining gates

- Linux Engine process/observation: **2/2 passed**, 1.21 s (`phase5c-env-tests.log`). This does not execute Windows environment code.
- Strict GCC CLI/installer and affected test builds: no compiler warnings in retained build logs.
- Latest contract, boundary, child-setup and backend-capture selection: **7/7 passed**, 2.17 s (`phase5c-gates-final-focused.log`).
- Actual CLI CTest output, sanitizer output/negative attribution, build parity and execution paths: **4/4 passed**, 17.52 s (`phase5c-gates-final-real.log`).
- Child setup fixture under Clang ASan/UBSan with LeakSanitizer enabled: exit 0, no diagnostics (`phase5c-child-setup-asan.log`).
- Runtime source-suffix and architectural boundary tests: **2/2 passed**, 0.19 s (`phase5c-source-suffix-tests.log`). Newline-free display and boundary regressions: **2/2 passed**, 0.49 s (`phase5c-display-tests.log`).
- Windows native qualification is not counted as passing. The workflow now tests Engine environment isolation and the real runtime-control adapter before expensive CLI dependency provisioning. Full CLI native/script binary stream, stdin, argument/environment/cwd, exit and console tests follow in the same focused workflow.

Exact current terminal behavior includes ordinary `program exited with status 7` for fake-sanitizer application failure, semantic capture-incompleteness diagnostics for bounded query overflow, and parent-owned setup diagnostics with the original errno. Raw regression captures remain local under `.vix/diagnostics-research/`; genuine sanitizer renderings from accepted prior revisions are preserved below.

Updated local source validation: the first post-commit sandbox rerun failed because LeakSanitizer explicitly rejected ptrace, not because the healthy fixture emitted a sanitizer finding. This blocked execution is retained in `phase5c-gates-commit-real.log`. The authorized untraced rerun, with leak detection unchanged, passed **4/4**, 16.47 s (`phase5c-gates-commit-real-untraced.log`). Neither run is hidden or relabeled.

Current qualification revision: canonical **b5171b4debee083e33f0e1241dfabc7f246e4f19**, CLI **9fe78fe**, Engine **64b42a6**. Submodule commits were pushed and reachable before the canonical branch. Focused run [47697161421](https://github.com/vixcpp/vix/actions/runs/47697161421) is in progress; no result is inferred from job creation. Network and unrelated foundation campaigns were skipped.

Windows job **146232687166** at b5171b4 now passed both Engine tests (**2/2**), including explicit empty environment isolation and overrides through execute/observe. The early runtime-control link then failed because the manually compiled fixture used the default static CRT while the CMake Engine library used `/MD`. The qualification command is corrected to `/MD`; no library conflict suppression is used. This fixture link failure does not qualify runtime-control execution. The workflow change is included in scope detection so its correction is actually exercised.

The final location-parser probe also passed Clang ASan/UBSan/LeakSanitizer with leak detection enabled (`phase5c-final-suffix-asan-tests.log`). An initial isolated link omitted the existing Env library; the corrected command links it, with no production dependency change.

Final focused Linux foundation selection: **10/10 passed**, 1.48 s (`phase5c-final-foundations-tests.log`). The new backend capture/display fixture also passed Clang ASan/UBSan with leak detection enabled (`phase5c-final-backend-asan-tests.log`); its capture/display and semantic sources were instrumented, while existing Engine/Env static libraries in this isolated probe were not rebuilt with sanitizers. Existing Engine sanitizer evidence remains separate.

Workflow correction revision **1a9916c75156aa99a91742c290c8937b980f8335** retains the same CLI/Engine implementation and is executing in [47697701899](https://github.com/vixcpp/vix/actions/runs/47697701899). Full native results remain pending. No release or default branch was pushed.

Windows job **146234438251** compiled the corrected adapter and passed Engine **2/2** again, then reproduced a false operational diagnostic on requested cancellation. Engine deliberately reports `captureComplete=false` on interruption on both platforms (covered by its existing regression). The Windows adapter now retains incomplete evidence without classifying requested cancellation itself as an output failure; explicit sink/callback/descendant failures remain reportable. The new fixture's original expectation of complete evidence was incorrect and is replaced by explicit assertions for incomplete evidence, preserved READY bytes, cancellation status and no false error. Engine semantics and existing assertions are unchanged. Native rerun remains required.

Run **47697161421** passed the complete focused job on Linux x86_64 and ARM64. macOS ARM64 passed diagnostic/Engine foundations, then failed the new pre-exec fixture's exact-exit assertion. Its success case assumed `/bin/true`; the portable fixture now execs itself instead, with explicit scenario/status/stage/errno failure output. Local self-exec regression passes; native confirmation is still required and the previous failure is not counted as a pass. This check now precedes dependency provisioning on POSIX, as the Windows control check already does.

At canonical **f0636330750d7afd7bfceff765b1d9b3e68e2e70**, CLI **f7b9c60c0f89865a11a44da1ff6424f245a01d84**, run [47698219285](https://github.com/vixcpp/vix/actions/runs/47698219285), Windows job **146236034207** passed the early Engine and runtime-control step. This verifies empty environment isolation, stream/process observation, timeout status/diagnosis and readiness-gated cancellation with incomplete evidence retained. Full real CLI native/script/console tests are still pending; the early adapter fixture is not substituted for them. Subsequent CLI **d504bf5** changes only the portable pre-exec fixture; its canonical gitlink is recorded by the commit containing this report.

**Remaining review gates:** verify the corrected Windows native CMake generation and full real-command fixtures on the final source revision. Location/environment/control gates already have native evidence. Final changes are being checked on all five native runners; catalog assignments remain provisional for human review. Resource limitations above remain explicit and must not be marketed as bounded disk growth or nonblocking sinks. Phase 6 readiness is not claimed.

The [Phase 5B report](vix-diagnostics-production-convergence.md) remains the historical baseline. The semantic model, catalog, `present_diagnostic()` renderer, bounded GCC/Clang parser, domain issue adapters, private sanitizer destination and Engine observer remain the internal foundations. Standard `Error` and `Result` did not change. No new command, public flag, universal parser or renderer was introduced.

## Historical continuation: runtime-rule and operational convergence

This section supersedes older statements below that the 39 runtime rules still render independently. Historical failures remain below as revision-specific evidence. This continuation starts at canonical `f567824` / CLI `a0b5a55`; fixture revisions are canonical `39c900e1446c06d80f3d812b7a91c0269f649c85`, CLI `9286e41`, Engine `c0609a7`, followed by CLI fixture correction `d507fec`. Implementation completion and hosted qualification remain separate gates.

### Runtime rules and source fidelity

All **39** factories in `errors/runtime` now implement `IRuntimeErrorRule::interpret`, returning the existing `Diagnostic`. Their matching predicates, explanations and suggestions remain specialized. `RawLogDetectors` owns the compatibility presentation call and still requires corroborated runtime evidence before invoking these interpreters. Ordinary sanitizer-shaped output is not sufficient. No additional catalog, representation or renderer was introduced.

The runtime test exercises every factory's positive predicate, negative ordinary-output predicate, nonempty data result, rule identity and absence of stderr writes. Existing compiler/template coverage remains. `DiagnosticPresentationBoundary.cmake` covers all runtime rules and `RuntimeRuleUtils`, rejecting terminal output and presentation calls inside interpreters. Quoted source-search strings are excluded from the code-token scan (e.g. searching for `sprintf(` is not a call). The check also rejects production callers of the retired `printCodeFrame` entry point, whose historical isolated test remains.

The migration exposed another source-fidelity defect: `find_best_runtime_location` previously accepted stack-frame lines but skipped source-style UBSan prefixes. It now accepts reported `: runtime error:` locations, preserves a known column, and leaves unknown columns absent. Reported absolute source paths no longer have to exist to remain valid evidence. Source-pattern searches are explicitly inferred and cannot produce a claimed line, column or caret. Their file scan is bounded to 1 MiB and 16,384 lines. `RawLogDetectors` caps compatibility interpretation input at 1 MiB before matching, retains only a bounded debug excerpt, and marks incompleteness.

### Presentation migration inventory

| Source / route | Current responsibility and status |
|---|---|
| `errors/runtime/*Rule.cpp` (39), `RuntimeRuleUtils.cpp` | Semantic construction only; local header, code-frame, hint and raw-log rendering bodies retired. |
| `RawLogDetectors.cpp` | Provenance gate plus existing specialized selection; linker/runtime compatibility presentation delegates to `present_diagnostic`. Heuristic symbol searches cannot manufacture precise source positions. |
| `ErrorHandler.cpp` | Bounded compiler/linker interpretation remains; redundant unbounded parse and legacy fallback formatter removed. Unknown backend excerpt is bounded and presented once; successful handling returns true to prevent fallback duplication. |
| `Style.hpp::error`, `Ui.hpp::err_line` | String-only compatibility calls delegate to the common presenter; no independent error styling. Generic fallback does not invent a precise identity. |
| `BuildStyle.cpp` | Build errors, warnings, legacy `BuildDiagnostic` and warning history adapt to semantic data. Task timing, success, steps and progress remain ordinary output. |
| `PackageCommandRuntime.cpp` | Argument, mutation and manifest adapters preserve issue codes, subjects and available source metadata. Up to 64 mutation findings are presented, with explicit incompleteness. |
| `PackagePublication.cpp` | Existing publication error paths preserve `PackagePublicationErrorCode`; no publication was executed. Success text remains stdout. |
| `UpgradeCommand.cpp`, `tools/vix-installer/main.cpp` | Distribution errors preserve `DistributionErrorCode`; string-only capability/usage failures use toolchain/argument fallbacks. No installation or release was performed. |
| `main.cpp`, `NewCommand.cpp`, `DevCommand.cpp`, `InitCommand.cpp` | Errors delegate to the presenter (Init through `Ui`); help/progress unchanged. |
| `RunCommand.cpp`, `TestsCommand.cpp`, `BuildCommand.cpp` | Native failure adapter retains orchestration code and optional project identity. Raw build logs are not repeated as a semantic title. Native-run build failure uses the existing compiler interpreter. |
| `RunFlow.cpp` | Existing argument-validation errors receive category A; process status remains distinct. |
| `RunScript.cpp`, `DirectScriptRunner.cpp` | Cache persistence warnings and script build error/tip presentation converge. Performance traces and child evidence remain outside semantic presentation. |
| Watch/history | Build diagnostic and warning summaries converge; task redraw/timing is progress. Legacy standalone `Style::hint` call sites still require association/classification review: some are diagnostic help, others ordinary navigation/help. This is an explicit remaining implementation gate. |
| POSIX pre-exec failure writes in `RunScript.cpp` | Child-side chdir/setenv/exec/gate evidence remains raw. It must be transported to parent-owned semantic presentation rather than invoking allocating iostream/diagnostic logic after fork. This legacy path needs further ownership review. |
| Windows `CMakeBuild.cpp` captured backend replay | Existing merged build-tool evidence is not ordinary runtime stream capture. Its full-file read/replay and memory bound remain an explicit capture gate. |

The raw source-level emission inventory is `.vix/diagnostics-research/phase5c-emission-inventory.json`. Entries include ordinary stdout/help/progress and therefore are **not** a count of migration defects. No active production `printCodeFrame` caller remains. Generic `error` delegation does not by itself prove complete domain metadata propagation or correctly associated help at every call site.

The retained internal warning-history route (the frozen format-1 public grammar rejects `--warnings`) now retains at most 1 MiB before parsing, at most 64 findings, and refuses a warning line above 4 KiB. Incomplete input does not manufacture a partial warning; it reports incomplete inspection and points to the retained backend file. Pagination arithmetic is checked before multiplication/addition. Totals refer only to retained findings when incomplete. The summary no longer suggests the rejected public option. This does not bound backend disk growth. Resource handling changed without adding a public flag or enlarging a budget.

### Hosted failure diagnosis

Run **47690107688**, canonical `39c900e` / CLI `9286e41` / Engine `c0609a7`, reproduced the macOS failure with observable evidence:

```text
scenario=native-ownership line=264 status=1
assertion=run_isolated --cwd "$ROOT/runtime" -- 'argument $HOME ; with spaces'
main.cpp:9:21: error: no member named 'filesystem' in namespace 'std'
```

Both macOS ARM64 (job 146210450488) and x86_64 (146210450544) fail this same fixture. Its native manifest omitted a language standard while its source required `std::filesystem`. The emitted Apple Clang command had no `-std` selection. CLI `d507fec` declares `cxx-standard = "c++20"` using the existing manifest contract, retaining all assertions. It also makes the Windows cwd check explicit with the same language requirement. This is a demonstrated fixture prerequisite defect, not a waived sanitizer failure. Native rerun is required to qualify the correction.

Before that failure, genuine direct-source, CMake-backed and native ASan reports, two recovering UBSan findings and fake-report negatives succeeded. The logs show exactly two native recovering R0002 blocks at lines 5:30 and 6:31. Both macOS jobs passed 9 CLI foundation tests and 2 Engine process/observation tests; 3 of 4 real-command tests passed. Both Linux jobs passed the full focused workflow at that revision. Windows is recorded separately when its final result is available.

The preceding observability attempt at CLI `e226ba4` failed immediately on macOS Bash 3.2 because `BASHPID` is unavailable; `9286e41` uses `BASH_SUBSHELL` for trap ownership. That introduced fixture defect is not the original native-ownership failure. Failed fixture artifacts now retain actual child statuses and stdout/stderr, the scenario and failing assertion. Full files stay local; the failure log prints bounded tails rather than uploading child reports.

Engine `c0609a7` corrects the legacy process fixture's Windows newline assumption: native text expects CRLF on Windows and LF on POSIX; a separate binary child mode expects exact LF bytes everywhere. Neither Engine capture nor assertions normalize output. Failures print actual bytes and status. The earlier Windows run passed CLI foundations and observation but failed the native-text expectation; qualification of the corrected fixture still requires native execution.

### Executed continuation validation

Implementation CLI commit: **`7f8ad13`**, following fixture correction `d507fec`; Engine remains **`c0609a71ac790eee451466f66d9043c3652bc278`**. The canonical report/gitlink commit containing this section identifies the exact full revisions. Only authorized integration qualification branches are pushed.

- Strict GCC Debug builds of the CLI, installer and affected regression executables completed without warnings (`phase5c-final-adapter-build.log`, `phase5c-final-incremental-build.log`, `phase5c-final-validation-build.log`).
- Final focused selection: **13/13, 3.16 seconds**. This includes all 39 runtime data-producer cases, existing compiler/template rules, CMake classifiers, renderer/catalog tests, manifest/package/native issue adapters, argument validation, distribution tests, mutation contracts, run/build/global contracts and architectural boundaries. These are executable counts, not 13 individual diagnostic cases. Argument coverage adds five real-command cases to the existing eight.
- Real-command selection after runtime/operational migration: **4/4, 20.17 seconds**: native CTest nonduplication, genuine/fake/recovering sanitizer reports across direct/native/CMake-backed routes, native/external compiler parity, and execution paths. A subsequent argument-only presentation correction was verified by the final 13-test selection. No unrelated domain campaign was repeated.
- The focused Clang C++20 runtime-location harness passed **ASan, UBSan and LeakSanitizer**, with `detect_leaks=1` and `halt_on_error=1`, outside ptrace. It tests reported column 59 and 10/100/1,000-digit coordinate overflow. This is not whole-CLI sanitizer qualification. The real-command sanitizer fixtures also ran outside ptrace without disabling leak detection.
- A first sandboxed native CTest fixture failed to find its instrumented child marker; the explicitly permitted rerun passed **2/2 in 15.35 seconds**, including the corrected C++20 ownership fixture. The exact sandbox failure cause was not isolated; that failed execution is retained in `phase5c-final-migration-tests.log`, not counted as passing. Development link/build failures (missing presentation objects in the standalone publication test, a temporary malformed namespace during editing) were corrected before final validation.
- Raw captures, logs and the emission inventory remain under `.vix/diagnostics-research/`. `phase5c-final-operational-captures.json` records argv, status and separate streams. All five captured validation commands exit 2 with empty stdout and plain semantic stderr under `NO_COLOR=1`.

Actual final redirected output:

```text
# vix run --unknown-fixture-option; exit 2; stdout empty
error[A0000]: Unknown run option: --unknown-fixture-option
  = help: Use: vix run --help
# vix test --unknown-fixture-option; exit 2; stdout empty
error[A0000]: Unknown test option: --unknown-fixture-option
  = help: Use: vix test --help
# vix new; exit 2; stdout empty
error[A0000]: Usage: vix new <path>
```

Before the correction, unknown `run`/`build` options used generic R0000 headings and emitted ANSI-styled help on stdout even with `NO_COLOR`. The new real-command assertions require A0000, one heading, empty stdout, plain output, preserved exit status and associated semantic help. No color policy for ordinary application output was changed.

### Resource and qualification limits

Sanitizer inspection limits are not disk quotas. Full native backend logs and sanitizer report files can grow beyond retained in-memory evidence; abnormal parent termination can leave invocation artifacts. Synchronous sinks can block. Interactive PTY output has terminal transformations and is not the binary-pipe contract. Windows sanitizer artifact inspection remains unsupported and preserves raw backend evidence without disabling requested instrumentation. Windows real-command console interruption and CLI timeout/cancellation still require explicit native evidence beyond Engine-level tests. These limitations are not presented as Linux/macOS runtime equivalence.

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

The first two lines are ordinary child output. No `R0001`, `R0002` or definitive sanitizer finding is issued. At that historical revision real ASan output remained raw evidence. The owned-child continuation below now classifies correlated reports on the POSIX direct-executable routes. A nonzero application exit is presented neutrally on the corrected direct-source and `RunCommand` paths. This intentionally gives up speculative legacy explanations until corroborated report ownership can be wired into those routes.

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
| R0001–R0003 | Corroborated ASan use-after-free, UBSan signed overflow or TSan race. A report-shaped child stream is insufficient. | Active on owned POSIX direct-executable routes; assignments remain provisional. |
| B0001, T0001 | Verified missing `CMakeLists.txt` or compiler. | Existing interpretation; semantic migration open. |
| M0001–M0002 | TOML syntax or missing manifest, with domain source metadata where available. | Representative install route migrated. |
| P0001–P0002, G0001 | Missing lock, offline content, invalid Registry directory with domain issue identity and subject. | Representative install route migrated. |

These numbers are not published or frozen. The precise rule predicates, descriptions and documentation references remain in the internal catalog and Phase 5B report. Unrecognized backend diagnostics receive a category `0000` fallback; no precise code is fabricated.

## Migration inventory

| Route or owner | Current presentation | Remaining requirement |
| --- | --- | --- |
| Native and external CMake compiler errors and warnings, linker errors | Shared bounded `ErrorHandler` semantic adapter and `present_diagnostic`; native raw logs retained. | All 51 compiler/template suggestions now feed the semantic adapter; compatibility renderers delegate to `present_diagnostic`. Broader dialect qualification, remaining raw detectors and watch/history routes remain. |
| Direct-source compilation | Shared adapter reached; one missing-header case executed. | Qualify all equivalent semantic cases and its capture bounds. |
| Native build graph, warning history, watch | Graph warnings call shared adapter; other history/watch presentation remains local. | Migrate remaining watch/history routes without losing progress. Public `vix build --warnings` is rejected by option normalization and was not added. |
| Native install manifest/package/Registry/argument issues | Representative structured adapters from Phase 5B. | Cover all issue variants and other command handlers; preserve domain codes. |
| CMake configuration and CMake-origin toolchain/package/linker failures | Existing specialized CMake classifiers now construct one semantic finding and call `present_diagnostic` once. | Broader command-local toolchain, installer, SDK, filesystem/process paths remain; see continuation. |
| Installer, SDK, generic operational/CLI validation | Remaining `Style`/`Ui`/command-local paths. | Preserve structured identities while migrating the source census. |
| Direct-source and `RunCommand::run_executable_direct` POSIX runtime | Owned direct `execv`, PID-bound private reports, semantic ASan/UBSan/TSan, negative fake-text coverage. | CMake-backed `RunScript` POSIX fallback now uses the same owned launch (see continuation below); the POSIX native `run_native_project` command also uses it now; Windows, hook-less orchestration and watch variants still need equivalent integration. PTY stdout remains terminal semantics. |
| Native test CTest process failure | One CTest output plus one `R0000` semantic summary. | Migrate structured test issues and verify all native test modes. |
| External CTest (`run_normalized_cmake_tests`, both branches) | Engine `observe`, separate incremental stream forwarding, 64 KiB combined retained prefix; one semantic process summary. | Sink callbacks can block; cancellation plumbing is not added by this adapter. |
| Windows runtime and non-passthrough `RunScript` | Legacy and/or merged/unbounded capture paths. | Separate streams, bound retention, migrate Vix-owned semantic errors. |

`RawLogDetectors` retains interpretation rules but can only make a definitive finding when its caller supplies corroborated report evidence. Those rules can still render through their legacy path; therefore **one presentation boundary is not yet enforced**. `ErrorPipeline` now provides data-only suggestions and semantic compatibility presentation. `CompilerDiagnosticPresentation`, runtime `CodeFrame`, `Style` and `Ui` still have legitimate or legacy callers. They must be retired only after equivalent semantic construction is tested. Normal child output, progress and technical logs remain outside `present_diagnostic()`.

## Resource and sanitizer guarantees

Engine `observe` has separate stream identity, bounded retained evidence, incremental sink forwarding, cancellation and inherited-descriptor grace tests from Phase 5B. Native build sink files are private backend artifacts and are removed with that build tree, but their on-disk growth is not bounded by the 1 MiB retained evidence limit. POSIX passthrough runtime retains at most 16 MiB while forwarding complete output; other runtime paths are not yet bounded. The `SanitizerReportDestination` foundation rejects stale, mismatched, symlinked, malformed, oversized and changed artifacts and cleans its private directory. Its 16 MiB **inspection cap is not a runtime disk quota**. A hard sanitizer report-size guarantee has not been established. Direct child PID correlation is now available only when the caller supplies structured executable arguments to the POSIX runner. Shell-only callers remain ineligible for report attribution. Windows report permissions and sanitizer mechanisms remain unqualified. A report destination provides operational correlation, not authentication against arbitrary same-privilege child code.

## Executed validation and platform evidence

GCC 13.3.0 Debug C++20 CLI build completed with zero compiler warnings. After the final native-stream inspection change, build parity, build execution and aggregate contract cases passed **3/3** in 34.12 seconds. After the Engine cancellation portability correction, the CLI aggregate, build parity and diagnostic-foundation cases passed **3/3** in 40.50 seconds; Engine observation passed **1/1** in ordinary and ASan/UBSan/LeakSanitizer builds. An earlier selected Linux CLI run passed **11/11 CTest executables** in 39.70 seconds outside the managed ptrace sandbox, including aggregate contracts, native development lifecycle, native CTest contract, build parity, runtime diagnostics, sanitized output and run execution paths. The CLI sanitizer-artifact test passed 1/1. A real sanitized use-after-free fixture and the negative fake-output fixture both passed in `RunSanitizedOutputCliTest.sh`. The managed sandbox cannot run LeakSanitizer child processes (`LeakSanitizer does not work under ptrace`); the selected CLI suite ran in the approved unrestricted process environment without suppressing leaks. This is focused Linux evidence, not a complete sanitizer or native-platform matrix.

The private native/external fixture runner produced 16 compiler/linker/warning cases in Phase 5B and two additional duplicate-symbol cases here. Actual redirected and PTY captures are retained locally. `NO_COLOR=1` and redirected semantic diagnostics are plain. The current fake runtime capture confirms stream separation and actual exit 7. The local `gh` credential reports an invalid token, but authorized Git transport worked. CLI commit `aed2cf9` and Engine commit `bf2f87a` are on their dedicated `integration/diagnostics-qualification` branches. Canonical CI push run **47644935332** initially failed checkout because Engine commit `bdc12ba` was not remotely reachable. Run **47645245259** passed checkout, then HTTP/TLS jobs stopped at a stale check hardcoded to the older CLI Phase 6 branch. Run **47645748929** passed that check and exposed the macOS ARM64 `std::stop_token` compile failure. Run **47646689039** passed the corrected macOS CLI build but found the MSVC macro collision and Release-only test defect described above. Run **47667512985** passed the complete pinned-CLI contract job and the Linux x86_64, Linux ARM64 and macOS ARM64 jobs, including the focused diagnostic step on the latter two. Its macOS x86_64 diagnostic step passed CLI tests but failed standalone Engine configuration when a second `nlohmann_json` clone could not resolve GitHub. Its Windows build reached the renderer and failed the MSVC C4996 warning described above. The workflow now reuses the previously fetched CLI source, and the renderer uses the Windows environment API. **Run 47669974053** completed: macOS x86_64 passed the focused CLI and Engine step and its entire job. Windows built the CLI successfully but failed the foundation test compilation: `DiagnosticFoundationsTests.cpp` still used `getenv`, rejected by MSVC C4996 under `/WX`. The test now uses `_dupenv_s` on Windows, with no warning suppression. Its corrected hosted result is recorded below when available.

## Exact blockers before final qualification

### Network timeout investigation (continuation from `3dfcb86`)

Run 47669974053 independently timed out `vix_network_phase2d_test` after 180 seconds in Linux x86_64 ASan/UBSan and macOS ARM64 Foundation jobs. These failures are unresolved, not classified as harmless or environmental. The fixture uses blocking native peer socket calls, coroutine completion waits, provider shutdown, and a spawned contract-violation child. Source inspection covered those paths and Network continuation-pool retirement in `domains/network/src/Engine.cpp`. The hosted output did not identify the active phase, so `set_phase()` now emits and flushes its existing phase label to stderr. Assertions and timeout are unchanged; no production Network correction is claimed.

The current local sanitizer target was rebuilt and executed outside the ptrace sandbox with leak detection enabled: 20/20 repetitions passed in 2.54 seconds, followed by 500/500 in 62.93 seconds, using the unchanged 180-second limit. Raw stress output is retained at `.vix/diagnostics-research/phase5c-network-repeat.log`. This does not reproduce or resolve the two hosted stalls. The next targeted hosted reproduction must retain phase output and, if stalled, capture thread stacks before termination. macOS runtime reproduction remains outstanding.

1. Owned POSIX direct execution is integrated and locally exercised below. Native `run_native_project()` still calls its merged `execute()` helper and returns only `output`/`diagnostic` without observed process identity or termination metadata. `RunScript::run_script_binary_posix()` still constructs a shell command. Neither route is claimed to have report attribution. Windows report-directory ACL qualification remains unsupported in `SanitizerReportDestination`. A report inspection cap does not limit disk growth.
2. Remaining operational, watch, history, test and runtime routes still use legacy rendering or merged/unbounded capture. Completing them requires per-route migration and end-to-end checks; no claim of one authoritative production renderer is warranted.
3. macOS x86_64 diagnostic results passed in run 47669974053. Windows exposed a further test-only C4996 failure; corrected native qualification is pending. Linux ARM64 and macOS ARM64 focused steps passed in run 47667512985. Hosted runs exposed and corrected an inaccessible Engine gitlink, a stale CLI branch check, missing Apple `std::stop_token`, an MSVC macro collision, Release-disabled contract assertions, MSVC C4996 in the renderer and duplicate dependency fetching. No result is inferred from prepared jobs or POSIX behavior.
4. Engine's sink callback can still block observation if it never returns. PTY stdout can transform bytes; arbitrary binary runtime fidelity is not established on that route.

No release, tag, default branch or public Standard contract was changed. The canonical workspace and existing private artifacts were preserved. Phase 6 final diagnostic qualification must not start from a claim that these gates passed.

## Owned-child and external CTest continuation (`55fb567` → `01bdcdf`)

Implementation: CLI **`a3169f25d52a844d0693fcb394105cd87e4efd15`**, followed by path-fidelity correction **`14a57388d39cd99879c43fdb372f3465abe63192`**; Engine unchanged at **`bf2f87ae8039ded72c68495fbb4e5a26a2b73881`**. Canonical **`01bdcdfc44f4d4d325e2404eb1bb6441839d15e9`** pins that CLI; subsequent workflow-only correction `31fd328` fixes macOS Bash's empty-array/nounset behavior. Both repositories were pushed exclusively to `integration/diagnostics-qualification`, CLI first. The existing untracked CLI `.vix/` remains preserved.

### Ownership, attribution and interpretation

`RunDetail.hpp::RuntimeLaunch` borrows a structured argv and cwd for the synchronous runner. `DirectScriptRunner::run_single_cpp_direct` and POSIX `RunCommand::run_executable_direct` provide the actual absolute executable, literal arguments and normalized cwd. `RunProcess.cpp::child_exec_shell` now takes an explicit direct-exec branch: `chdir` then `execv` in the forked child. The parent waits for that same PID. Direct-launch setup failures do **not** fall back to `system()`, and shell-only invocations do not receive a report destination or an attributed PID. Windows continues its existing execution path without claiming this POSIX ownership evidence.

For instrumented direct execution, the parent creates an owner-private per-invocation destination before fork. The child sets `log_path` for ASan/UBSan/TSan to that destination and preserves configured runtime options. The existing `SanitizerReportDestination::inspect` checks the exact owned PID filename, owner, permissions, file kind, timestamp, size and stability. No arbitrary directory report is adopted. This is operational correlation, **not authentication against malicious same-privilege child code**.

`SanitizerDiagnostic.cpp::sanitizer_diagnostics` constructs the existing `DiagnosticBatch`; it never writes output. Only corroborated `ReportInspection` input is accepted. The adapter preserves exact reported coordinates, leaves absent columns absent, and retains the first reported location in each access/allocation/deallocation/conflicting-access/thread-creation section. This prevents deep library stacks from crowding out later semantic sections. It does not reopen source files, infer a symbol position, or draw a caret without a source snapshot. The accepted UAF ownership guidance and signed-overflow bounds guidance are retained; the remaining specialized runtime interpreters are **not claimed migrated**.

`RunProcess` forwards the inspected raw report once and calls `present_diagnostic()` for each bounded finding. Successful recovering processes keep status 0 even when reports contain semantic errors. An owned report containing only runtime initialization failure is forwarded raw and does not become a data-race or memory-access diagnosis. Missing reports do not cause speculative notes. Ownership/read/size failures are explicitly incomplete collection, not a sanitizer finding. Report files are cleaned after inspection; ordinary stdout/stderr keep their existing forwarding paths.

The runtime defaults still use nonrecovering sanitizer compiler flags. The recovering regression uses the supported `CXX` toolchain selection with a private wrapper adding `-fsanitize-recover=undefined`, plus `UBSAN_OPTIONS=halt_on_error=0`; this is an explicit test configuration, not a changed default or new public flag.

### Actual terminal evidence

Captures, fixture sources and the reproduction script are retained under `.vix/diagnostics-research/phase5c-owned-runtime/` and `owned-runtime-capture.sh`. Only the fixture-root prefix is abbreviated below; source coordinates are the actual report coordinates. Raw reports precede the semantic excerpt and are not reproduced in full here.

**uaf**

```text
error[R0001]: ERROR: AddressSanitizer: heap-use-after-free on address 0x748a473e0010 at pc 0x5a79b9dbc33a bp 0x7ffc23c338f0 sp 0x7ffc23c338e0
  --> $FIXTURE/use_after_free.cpp:4
  = related (deallocation): deallocation
  --> ../../../../src/libsanitizer/asan/asan_new_delete.cpp:190
  = related (allocation): allocation
  --> ../../../../src/libsanitizer/asan/asan_new_delete.cpp:109
  = help: check dangling pointers and ownership
  = help: prefer smart pointers and avoid storing raw pointers/views into freed storage
```

**recovering**

```text
error[R0002]: runtime error: signed integer overflow: 2147483647 + 1 cannot be represented in type 'int'
  --> $FIXTURE/recovering.cpp:5:30
  = note: signed overflow is undefined behavior
  = help: use wider integer types or check bounds before arithmetic
error[R0002]: runtime error: signed integer overflow: 2147483647 + 2 cannot be represented in type 'int'
  --> $FIXTURE/recovering.cpp:6:31
  = note: signed overflow is undefined behavior
  = help: use wider integer types or check bounds before arithmetic
```

**tsan**

```text
error[R0003]: WARNING: ThreadSanitizer: data race (pid=43245)
  --> $FIXTURE/race.cpp:4
  = related (conflicting access): conflicting access
  --> $FIXTURE/race.cpp:3
  = related (thread creation): thread creation
  --> ../../../../src/libsanitizer/tsan/tsan_interceptors_posix.cpp:1078
```

The real TSan process exited **66**, emitted `R0003`, and preserved the access at `race.cpp:4` and conflicting access at `race.cpp:3` with unknown columns. The recovering UBSan process exited **0** and emitted two `R0002` findings at `recovering.cpp:5:30` and `:6:31`. The negative fixture still exits **7**, keeps fake sanitizer stdout/stderr on their original streams, and produces no semantic sanitizer code. A foundation regression independently verifies the original UBSan **column 59** and absence of an invented column for line-only evidence.

### External CTest convergence and resource limits

Both normal selected-test and `--ctest` forwarding branches of `TestsCommand::run_normalized_cmake_tests` now use Engine `observe` with separated streams. `execute_ctest_observed` forwards observed bytes once and retains at most **64 KiB combined evidence**. It emits one `runtime.unrecognized` diagnostic through `present_diagnostic`, retaining `ctest.process` as domain code and the actual CTest exit status. Both failing fixture paths returned **8**, printed their failure marker once on stdout, and emitted exactly one `error[R0000]: external tests exited with status 8` on stderr. Successful test listings remain ordinary output.

The callback uses synchronous stdio writes. It reports detected sink failure and continues to rely on Engine pipe draining, but it cannot guarantee progress against an indefinitely blocking output sink. No cancellation system was introduced. The adapter does not inspect or reinterpret failed test program text as sanitizer evidence.

Report inspection remains capped at **16 MiB**, findings at **64**, related locations at **16**, and individual interpreted lines/titles at **4096 bytes**; rejected data marks interpretation incomplete. Raw report storage is **not disk-quota bounded**. Reports rejected for size are not diagnosed; a collection-incomplete diagnostic is emitted before cleanup. Reports exceeding that bound are not fully retained. Parent termination before cleanup can leave a private invocation directory. Native build-log files likewise remain unbounded on disk. These are explicit remaining retention limitations, not claims that inspection limits control child file writes.

PTY stdout retains terminal line-discipline semantics; separate stderr is a pipe. This is not a binary-stream fidelity guarantee for interactive stdout. Engine's binary observation tests are separate evidence.

### Executed local validation

- GCC 13 C++20 strict build: no compiler warnings in the final CLI/adapter build logs.
- Seven affected CTest executables passed in **41.80 seconds**, including the aggregate CLI contracts, runtime diagnostics, artifact ownership, renderer/adapter foundations, native/external build parity and direct execution paths.
- After the external CTest migration, four affected executables passed in **7.03 seconds**, including the strengthened native/external CTest fixture.
- Source-style UBSan paths and absolute symbolized paths containing spaces now retain their complete filenames; both have regression assertions. After that correction, the real runtime and CTest tests passed **2/2 in 6.14 seconds**, and the foundation test passed separately.
- The standalone final foundation/adapter test passed with **ASan + UBSan + LeakSanitizer**, outside the ptrace sandbox, without suppressions.
- Genuine UAF, UBSan overflow, two recovering findings, and TSan race were executed through the actual CLI. Fake stdout/stderr and literal argument/cwd/stdin/stream-preservation checks passed.
- An intermediate test run overlapped a relink and encountered `Permission denied`; its log is retained as invalid orchestration evidence, not a product pass. The completed-binary rerun passed all seven tests. The first recovering test exposed the intentional `-fno-sanitize-recover=all` compiler default; the explicit recovery fixture corrected the experiment without weakening assertions.

These are focused results, not a full-suite or cross-platform qualification claim.

### Hosted Network and native qualification

The instrumented test was pushed in canonical `4a83468`. Run **47673371739** passed ten Linux x86_64 ASan/UBSan repetitions; macOS was cancelled before executing steps. Its retry again passed Linux and again had no macOS execution evidence. The corrected native runner label matches the earlier failing environment (`macos-15`). Run **47674629393** at `01bdcdf` passed ten further Linux repetitions; its macOS Network job failed before CMake due to Bash `flags[@]: unbound variable`. Commit `31fd328` fixes that workflow error without changing Network code, assertions, or the 180-second timeout. No hosted stall has yet been explained. The focused workflow preserves verbose phase output and CTest artifacts. **Run 47674932731**, at `31fd32841f48bb1468824e7969e356961afc4339`, passed ten repetitions on each of Linux x86_64 ASan/UBSan and macOS ARM64 with the unchanged 180-second limit. This is targeted non-reproduction evidence, not a resolution of the original timeout.

Run **47674629393** also executes CLI and Engine diagnostic foundations on Linux x86_64/ARM64, Windows MSVC, and macOS ARM64/x86_64, plus real direct-source runtime cases on POSIX. It excludes unrelated Foundation, SDK and HTTP/TLS campaigns. The Linux x86_64 and ARM64 jobs completed successfully, including their real runtime tests. Both macOS jobs passed four CLI foundation tests and two Engine tests, then failed the real runtime fixtures: Apple ASan rejected the forced `detect_leaks=1` option, and the external CMake fixture omitted its C++20 requirement. These failures are reproduced hosted evidence, not waived tests. Windows compiled the CLI and renderer test successfully, then failed C4996 on four `getenv` calls in `NativePackageCommandRuntimeTests.cpp`. The environment snapshot helper now uses `_dupenv_s` on Windows without suppressing the warning; its Linux test passed **1/1 in 0.03 seconds**. The correction is CLI `88ccb32` and requires hosted confirmation. This run tests CLI `a3169f2`; the later path-fidelity correction `14a5738` has the separately recorded local evidence.

### Remaining source-level migration boundaries

The refreshed emission census is `.vix/diagnostics-research/phase5c-emission-paths.txt`; it intentionally includes legitimate help/progress/program output as well as diagnostics and is not misrepresented as a count of defects. The authoritative route inventory above remains the classification record. Specifically:

- The POSIX native `run_native_project` command now supplies an owned-child launch callback. Hook-less orchestration and the Windows command remain on merged `execute`; they do not receive the direct-child report proof.
- `RunScript.cpp::run_script_binary_posix` now has owned-child report integration, validated below. Windows runtime still lacks it and must not receive wrapper-PID diagnoses.
- Compiler `ErrorPipeline::tryHandle`, `IErrorRule::handle` and `ITemplateErrorRule::handle` now delegate to semantic construction and `present_diagnostic`; all 51 rule-local renderers are retired with compatibility tests. Specialized legacy **runtime** rule `handle` methods still render locally when explicitly invoked with corroboration. Their full interpretation inventory is not yet adapted to semantic data.
- Native package/manifest/Registry adapters remain representative, not exhaustive. Toolchain, installer/SDK, generic operational errors, watch/history and command-validation `Style`/`Ui` callers remain in the migration inventory.

Therefore this continuation closes **real direct-child sanitizer attribution and the external CTest execution branches**, not all Phase 5C production convergence. The remaining paths are concrete implementation gates. No Phase 6 completion or catalog approval is claimed.

### Compiler explanation convergence and hosted Apple corrections

The existing 51 compiler/template rule classes now expose their suggestion text as data through `ErrorPipeline::suggestion`; the bounded semantic compiler adapter selects it using the unchanged rule ordering and predicates. Existing messages and hint expressions were reused, not replaced with a universal interpreter. Compatibility `handle` callers delegate to `CompilerRulePresentation`, which only constructs the existing semantic model and calls `present_diagnostic()`. All 51 rule-local terminal-rendering bodies are removed. The adapter preserves reported coordinates and related notes, bounds retained notes, and emits no source excerpt from a reopened file. The concept rule's heuristic location replacement/column-1 fallback is retired; the original compiler primary location and related notes remain authoritative.

`RuntimeDiagnosticsTests` now exercises each of the 51 compatibility paths, including unknown-column behavior, preserved suggestion text, and absence of legacy `hint:` formatting. Data-only interpretation is separately checked for ownership, substitution, awaiter and unknown findings. The native/external build parity fixture and direct-source fixture check the `unique_ptr` ownership explanation appears exactly once. `DiagnosticPresentationBoundary.cmake` rejects independent terminal writes in migrated compiler rules and the sanitizer adapter. These changes do not claim retirement of runtime-rule renderers, general operational `Style` callers, watch/history, or the unmigrated native execution path.

The Apple failure is a sanitizer initialization failure, not an application memory finding. On Apple the defaults now omit the unsupported `detect_leaks=1` option; **no `detect_leaks=0` override or suppression is installed**. Linux retains its existing leak-detection default. A caller explicitly requesting unsupported runtime options still receives the runtime's original failure. LeakSanitizer support is not claimed for the tested Apple runtimes. The external CMake test fixture now explicitly requests C++20 for its existing `std::filesystem` usage. The extended native qualification includes the compiler-rule regression executable and architectural boundary check. Local validation passed: the 51-rule runtime regression, diagnostic foundations and architectural boundary tests passed **3/3 in 0.06 seconds**; the final four actual-command executables passed **4/4 in 10.63 seconds**. The earlier full aggregate-contract selection passed **5/5 in 52.92 seconds**. The strict final build emitted no warnings, and the updated standalone foundations passed ASan/UBSan/LeakSanitizer without suppression. The Apple option correction still requires the next hosted runtime result; local Linux results do not qualify it.

Compiler convergence is committed in CLI `fac2ff2`; the Apple option and fixture correction follows in CLI `f3c44bc`. The canonical gitlink and focused workflow are updated together in the commit containing this report. Engine remains unchanged. The following hosted run must be evaluated at its exact CLI gitlink; earlier successful jobs do not qualify the later corrections.

Run **47677262942** tests canonical `6a81f74844402c791bcb1f3bee772af726f9633b` / CLI `f3c44bcac249c244726721efc3a9d40220a77026`, including compiler-rule convergence and Apple corrections. It was still running when the subsequent Windows package-test source correction was prepared. That test-only correction does not invalidate the prior production source results, but Windows qualification must use the corrected test revision. No pending job is counted as passing.


### CMake-backed script ownership continuation

CLI `8bdf7523086216291c2d0017ae207ac00c352385` migrates `run_script_binary_posix` to the existing structured direct launch. The executable is absolute; arguments remain separate strings, cwd is applied before exec, and the existing child-only `VIX_STDOUT_MODE=line` setting is preserved with a checked environment update. The same PID-bound private sanitizer collector and semantic renderer now serve the direct-compiler and CMake-backed script paths. An already presented report returns its actual status without legacy replay. This does not migrate native-project execution or Windows runtime.

The extended `RunSanitizedOutputCliTest.sh` uses a local compiled-dependency fixture to select the existing CMake fallback without network access or new CLI flags. It verifies a genuine UAF produces exactly one R0001 with allocation/deallocation roles; fake sanitizer text remains ordinary stdout/stderr with exit 7; and literal arguments, stdin, working directory and stream identity survive. The expanded executable passed **1/1 in 7.41 seconds**, outside the ptrace sandbox with leak detection enabled. Five affected foundation, presentation-boundary, build-parity, test-command and execution-path regressions passed **5/5 in 7.28 seconds**. The strict incremental CLI build emitted no warnings. A separate retained capture under `.vix/diagnostics-research/script-owned-fixture/` records `mode=line`, the literal argument `$HOME ; value`, and genuine ASan exit **134**, raw evidence plus one semantic R0001. Its initial sandbox run hit the documented LeakSanitizer ptrace restriction and is not counted as a pass.

Hosted run **47677262942** at canonical `6a81f74` / CLI `f3c44bc` has now passed Linux x86_64, Linux ARM64 and macOS ARM64, including real runtime tests. The macOS result verifies the Apple initialization correction on that exact revision. macOS x86_64 and Windows were still pending at this observation. Run **47677947380** at canonical `543e7ab` / CLI `88ccb32` includes the Windows environment-helper correction: both targeted Network jobs passed ten repetitions again; its five diagnostic jobs were still running. Neither run contains the subsequent CMake-script correction `8bdf752`; it requires its own hosted revision. The original Network stalls remain unexplained despite these non-reproductions. No timeout, assertion, or leak check was weakened.


### Native-project runtime and concise presentation continuation (after b2d76db)

The POSIX native `run` command now supplies the existing structured owned-child runner to `NativeDevelopmentRuntime::run_native_project` through its orchestration hook. Build selection and artifact ownership remain native-domain responsibilities; terminal and diagnostic policy remain at the command boundary. The production command no longer uses the merged `execute` result or speculative raw-text runtime interpreter. The callback preserves the actual exit code, process ID, terminating signal and evidence-completeness result. Program output is forwarded once; native build output remains separately owned. The legacy hook-less orchestration API and Windows command still need observation migration; this is not a claim that every caller has migrated.

Recognized sanitizer findings now use concise titles (`use of freed heap memory`, `signed integer overflow`, `data race`). Known sanitizer-library or system-header stack frames yield to the first reported non-runtime frame within each semantic role. This is selection from reported positions, not a heuristic source search or a guarantee that every non-runtime path is user-owned. Unknown columns remain absent. Default presentation does not replay a recognized full report; existing `--verbose` exposes the inspected original report. Unknown or incompletely interpreted findings retain raw fallback. Evidence is still cleaned after the invocation; verbose output must be captured during that invocation, and no durable evidence archive or hard report disk quota is claimed.

The previously shown third R0002 block was a **documentation duplication**, not an execution defect: `.vix/diagnostics-research/phase5c-owned-runtime/recovering.stderr` contains two headings, at lines 13 and 17. The historical example above is corrected. The regression continues to require exactly two findings; it does not collapse genuinely distinct overflows.

Actual native-project captures under `.vix/diagnostics-research/phase5c-native-runtime/` produced ASan exit **134**, TSan exit **66**, recovering UBSan exit **0** with two findings, and fake-report exit **7** without sanitizer classification. ASan selected application lines 4 (access), 3 (free), and 2 (allocation); TSan selected application lines 4 and 3 for the conflicting accesses. Native stdin/argument/cwd/stream-preservation fixtures also passed. The first focused selection passed **3/3 in 12.94 seconds**, including the extended direct/CMake/native runtime executable. The final metadata/boundary unit selection passed **3/3 in 0.17 seconds**. The native fast-path regression initially expected old raw sanitizer wording; its assertion now requires one semantic R0001 heading and absence of raw-report replay, consistent with the approved presentation change. Final rerun results are recorded below.

At the latest observation, runs **47677947380** (canonical `543e7ab`) and **47678786667** (canonical `b2d76db`) both passed Linux x86_64, Linux ARM64 and macOS ARM64 diagnostics; Windows and macOS x86_64 were still running. These results do not qualify the changes in this continuation. Network passed on both runs, but its historical stalls remain unexplained. The focused workflow now reruns that investigation only for relevant Network/Standard/build-root changes or explicit workflow dispatch; diagnostic-only pushes no longer repeat it.


### CMake classifier convergence and final focused verification

All existing specialized `CMakeBuildErrors` classifiers retain their match ordering and extraction logic but now populate a caller-owned semantic `Diagnostic`. Their local ANSI/header/field/hint renderers and the separate unresolved-symbol BuildStyle call are retired. One compatibility boundary invokes `present_diagnostic`. The existing catalog supplies category fallbacks and recognized compiler/header, unresolved/duplicate-symbol, missing-CMakeLists and compiler-missing identities; no new numeric assignments were added. Source-like extracted text is retained as notes where the classifier has not established structured coordinates. No column or excerpt is fabricated.

Parsing receives at most **1 MiB** of input before regex/extraction. Truncation is explicit on a recognized finding. The existing semantic text/note budgets reject oversized presentation data, producing an incomplete-interpretation message pointing to the backend log. This caps this classifier's input and retained semantic fields, not all caller capture or raw-log disk growth. Existing backend evidence ownership remains unchanged.

The classifier executable passed **238 checks**, including preserved specialized explanations, ordering and negative classifications, plus semantic headings, absence of legacy hints/ANSI, oversized-input incompleteness and control-character escaping. The expanded architectural check rejects independent terminal writes and BuildStyle/Style dependencies in the classifier and requires exactly one presentation call. Final focused CTest selection passed **9/9 in 27.45 seconds**. The strict GCC 13 Debug CLI rebuild emitted no warnings. A standalone GCC `-O1 -fsanitize=address,undefined -Werror` build failed on libstdc++ `std::regex` `maybe-uninitialized` diagnostics; that result is retained, not waived. The identical focused foundation sources built warning-free with **Clang 17.0.6** and passed ASan, UBSan and LeakSanitizer outside the ptrace sandbox, without suppressions. One intermediate attempted executable run overlapped relinking and returned permission denied; only the completed-binary runs count as verification.

The new native orchestration CI target uses always-on runtime checks in Release, preserving its compile-time `static_assert` contracts. Focused hosted jobs now include native orchestration and CMake classifier tests; actual runtime POSIX tests already include the new native fixtures. Pending hosted jobs do not qualify these new commits.

### Exact remaining Windows and convergence gates

Windows Engine observation already supports independent pipe draining, direct process ID, termination status and a borrowed atomic cancellation request. The CLI Windows `RunProcess` path still uses merged `CreateProcess` capture and discards `cancelForWatch`, timeout and `RuntimeLaunch`; `run_executable_direct` still uses `system`. Bridging command cancellation/console ownership to Engine observation is unfinished. `SanitizerEvidence.cpp` explicitly returns unsupported on Windows, so its POSIX ownership checks cannot be advertised there. No MSVC/Clang/GCC sanitizer equivalence or Windows runtime-attribution qualification is claimed.

Remaining production migration includes those Windows paths, hook-less native orchestration, legacy runtime-rule compatibility renderers, general command validation, installer/SDK/Registry/package routes outside the existing adapters, and watch/warning-history output. Native build disk logs and sanitizer report disk growth remain unbounded, synchronous sinks can block, and interactive stdout retains PTY byte transformations. Phase 5C remains open; successful focused tests do not establish complete convergence or Phase 6 readiness.

### Continuation commits and terminal captures

Native runtime/presentation: CLI `f400e51`. CMake classifier convergence: CLI `0cfdde8`. Engine remains `bf2f87ae8039ded72c68495fbb4e5a26a2b73881`. The canonical revision is the commit containing this report and the pinned CLI gitlink. The final always-on native orchestration test passed **1/1 in 0.14 seconds** after conversion; the preceding nine-test suite is recorded separately.

**Actual native use_after_free stderr** (only the fixture root is abbreviated):

```text
error[R0001]: use of freed heap memory
  --> $FIXTURE/use_after_free/main.cpp:4
  = related (deallocation): deallocation
  --> $FIXTURE/use_after_free/main.cpp:3
  = related (allocation): allocation
  --> $FIXTURE/use_after_free/main.cpp:2
  = help: check dangling pointers and ownership
  = help: prefer smart pointers and avoid storing raw pointers/views into freed storage
```

**Actual native recovering stderr** (only the fixture root is abbreviated):

```text
error[R0002]: signed integer overflow
  --> $FIXTURE/recovering/main.cpp:5:30
  = note: signed overflow is undefined behavior
  = help: use wider integer types or check bounds before arithmetic
error[R0002]: signed integer overflow
  --> $FIXTURE/recovering/main.cpp:6:31
  = note: signed overflow is undefined behavior
  = help: use wider integer types or check bounds before arithmetic
```

**Actual native race stderr** (only the fixture root is abbreviated):

```text
error[R0003]: data race
  --> $FIXTURE/race/main.cpp:4
  = related (conflicting access): conflicting access
  --> $FIXTURE/race/main.cpp:3
  = related (thread creation): thread creation
  --> $FIXTURE/race/main.cpp:4
```

Latest hosted readback: macOS x86_64 also completed successfully in **both 47677947380 and 47678786667**. Their four POSIX diagnostic jobs are therefore successful; Windows remained running. Canonical **ee25280ad7902a7fb70cb650f75733e89068eec7** pins CLI **0cfdde8f8c887b3457cd316647f8f81ff7ab6827** and was pushed only to the authorized qualification branch for the new focused matrix. Those new jobs remain pending evidence. The optional local YAML-parser check was unavailable because PyYAML is not installed; no YAML-validation pass is claimed from that command.

### Windows observation implementation (qualification pending)

CLI `c86cc44` replaces the Windows `RunProcess` pipe/CreateProcessA implementation with Engine `observe`. Native command callbacks, direct executable launches and CMake-backed scripts now pass structured executable/argument/cwd data; runtime `system()` branches were removed. The shared shell-command helper uses Engine observation for command strings whose existing callers intentionally require a shell. It is not used to assign sanitizer ownership to a wrapper. Engine `d3d3dd2` adds a borrowed, nonthrowing cancellation probe to its existing polling loop, allowing the CLI's watch callback, steady-clock timeout and console interruption flag to request interruption without another worker. The existing atomic stop flag remains compatible.

Windows forwarding uses native `WriteFile`, preserving pipe bytes without CRT newline translation. The child inherits stdin and the console; a scoped console handler and serialized handler ownership capture Ctrl-C/Break. Output observers are serialized across Engine's two drain threads. Actual child exit status is retained; timeout/callback/capture failures use the semantic boundary and are not converted into a successful user-interrupt return. Retention is at most 16 MiB combined evidence while forwarding remains incremental. Slow/blocking output sinks remain a limitation: the probe cannot promise bounded completion when arbitrary sink callbacks or terminal writes block indefinitely. Engine retains process/pipe handle retirement and descendant-pipe grace behavior. Windows artifact inspection remains explicitly unsupported; requested compiler instrumentation is not disabled, and raw backend stderr is preserved without a corroborated sanitizer claim.

Local evidence: Engine process/observation **2/2 in 1.04 seconds**, including both cancellation forms; ASan/UBSan/LeakSanitizer observation **1/1 in 1.58 seconds**, outside the ptrace sandbox without suppression; affected CLI regressions **5/5 in 19.68 seconds**; extended architectural boundary **1/1 in 0.04 seconds**. Strict Linux builds emitted no warnings. This does not compile or execute the Windows-specific branch. `WindowsRuntimeObservation.py` is a prepared hosted real-command fixture covering native/script stdin progress before input, literal argv, environment, separate binary streams and exit 7. It explicitly requests instrumentation off to isolate transport semantics, not to conceal sanitizer failures. Console-event behavior, Windows timeout execution and sanitizer-toolchain capability require separate native evidence; they are not asserted by that fixture.

The focused workflow includes the Windows fixture and existing Engine observation tests. No unrelated Network, HTTP/TLS or Standard API campaign was repeated. Earlier Windows blocker descriptions above are historical source findings; the independent capture implementation has now been removed, but Windows qualification is still pending. Runtime-rule renderers and the remaining operational/watch/history inventory remain open implementation gates.

### Hosted failures and continued convergence after `1345691`

Run **47680898922** completed with Linux x86_64 and ARM64 successful. Both macOS jobs failed the always-on native orchestration path assertion; Windows failed that assertion and the runtime diagnostic source-location assertion. These are failures, not qualification passes. Source tracing establishes two different causes:

- `NativeBuildState.cpp` deliberately weakly-canonicalizes the project root before constructing its build path. `NativeDevelopmentRuntimeTests.cpp` compared that result with the original temporary path spelling. The regression now compares with the canonical existing build directory, retaining the exact parent, source/backend names and artifact assertions. This accommodates macOS temporary-directory aliases and Windows alternate path spellings without accepting a different directory.
- `RuntimeRuleUtils.cpp::find_location_from_absolute_source` started candidates only at `/`. It could not discover a Windows drive-letter/backslash source path without a caller-supplied source. Discovery now retains drive prefixes and considers UNC starts, while retaining native absolute-path, source-extension and readable-file validation. Tests require the same file, line 2 and column 59 for native and generic path spellings. Numeric coordinate accumulation now rejects integer overflow; a regression supplies oversized numeric coordinates. This is a product parser correction, not a relaxed Windows expectation.

The hook-less `run_native_project` path now uses existing Engine observation with separate, bounded stream evidence and actual child PID/signal/status. It is a capture-only API: the interactive CLI still supplies the launch callback that owns live forwarding and corroborated report handling. No third process provider or sanitizer attribution path was introduced. A real self-child fixture emits separate stream markers and exits 7; the test requires stream identity, complete capture, nonzero child identity, and no Vix operational failure for that application exit.

Top-level `CLI.cpp` validation now constructs the existing semantic model and calls `present_diagnostic`: conflicting verbosity, implicit source invocation, unknown subcommands (including `--help`), unknown help topics, and invalid `VIX_LOG_LEVEL`. Closest-command suggestions are help data in the same finding. Escaped exception context at the dispatcher boundary uses the runtime fallback rather than an independent error log renderer. Codes remain provisional category fallbacks A0000/R0000; no precise new identities were invented. Invalid environment log-level handling retains its existing nonfatal behavior. Normal help/version output remains ordinary stdout.

`ArgumentDiagnosticsTest.cmake` adds portable real-command checks for exact statuses, stderr ownership, one heading, suggestions, control-character escaping, and NO_COLOR. The presentation-boundary check rejects direct stderr insertion and legacy `err_line`/`tip_line` calls in the top-level CLI file. This does not claim that every individual command implementation has migrated.

The focused location parser built with Clang C++20 `-Wall -Wextra -Werror -O1 -fsanitize=address,undefined` and passed outside the ptrace sandbox with `ASAN_OPTIONS=detect_leaks=1` and `UBSAN_OPTIONS=halt_on_error=1`. The executable checks exact location preservation and oversized numeric coordinates at 10, 100 and 1,000 digits. This is focused parser instrumentation, not an all-CLI sanitizer campaign. Raw build/test evidence is in `.vix/diagnostics-research/phase5c-location-asan-*.log` and the private `runtime-location-sanitized.cpp` harness.

Remaining gates are unchanged in substance: native Windows runtime qualification (including console/cancellation cases beyond the prepared byte-stream fixture), 39 runtime-rule compatibility renderers, operational command routes outside the documented adapters/top-level validation, and watch/history presentation. Native build logs and sanitizer files still lack hard disk quotas; synchronous sinks can block; abnormal termination can leave private evidence artifacts; PTY output is not a binary-stream guarantee. Windows sanitizer artifact inspection remains unsupported. Phase 5C is not complete.

Local runtime correction validation: Debug **2/2 in 0.27 seconds**, Release **2/2 in 0.23 seconds**, no compiler warnings in the captured builds. CLI commit `6ce35f8` contains those source/test corrections. The top-level validation migration is a subsequent change and is reported separately.

Run **47684870853**, at canonical `1345691` / CLI `c86cc44`, reproduced the original path-spelling assertion on macOS ARM64 (job **146194060013**): **7/8** focused tests passed and native orchestration aborted at the unchanged line 879. It does not contain `6ce35f8`, and must not be cited as testing the correction. At this observation, Windows had reached the native CLI build; other jobs remained in progress. These pending results are not qualification evidence.

Top-level validation migration commit: CLI **`a0b5a55`**, following runtime correction **`6ce35f8`**. Engine remains **`d3d3dd2`**. The canonical commit containing this report pins these submodule revisions. The completed Debug rebuild emitted no warnings; focused CLI tests passed **5/5 in 0.44 seconds** (native runtime, runtime diagnostic rules, new argument diagnostics, existing global CLI contracts, architectural presentation boundary). The eight new real-command cases cover statuses 0/1/2, both unknown-command paths, the suggestion, stream ownership, and escaping. No dispatcher-exception injection or native Windows execution is claimed from these local tests.

Actual redirected stderr (`NO_COLOR=1`, stdout empty):

```text
# vix --verbose --quiet; exit 2
error[A0000]: --verbose and --quiet cannot be used together
# vix buid; exit 1
error[A0000]: unrecognized subcommand "buid"
  = help: A similar command exists: "build"
# vix help unknown-topic; exit 1
error[A0000]: unknown help topic "unknown-topic"
```

An argument containing an ESC byte renders its literal escaped spelling `\x1b`, with no raw ANSI escape in output. Exact argv/status/stdout/stderr captures and the reproducible runner are retained at `.vix/diagnostics-research/phase5c-cli-validation-captures.json` and `capture_cli_validation.py`. Build and CTest logs use the `phase5c-cli-validation-*` prefix.

Latest readback of **47684870853**: both Linux x86_64 and ARM64 completed successfully. macOS ARM64 failed the pre-correction assertion described above; Windows and macOS x86_64 were still running. The workflow now includes the portable argument diagnostic test in the focused native selection. New commits require a new revision-specific hosted result; these earlier results do not qualify them.
