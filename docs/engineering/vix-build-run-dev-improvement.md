# Build, Run and Dev implementation record

Status: completed local improvement and private-experiment scope; final decisions and results below supersede historical checkpoint task lists. Public watching expansion and optional overlapping execution are not enabled. Baseline b3f420d, CLI cfb7132. Diagnostics architecture and code assignments remain unchanged. No hosted execution or pushes are authorized for this work.

## Implemented

Dev's source-mode rejection examined every token before `--`, including option payloads. A valid cwd `runtime.cpp`, project directory `project.cpp`, or environment assignment `FILE=main.cpp` was incorrectly rejected. The guard now excludes recognized value-taking option payloads and option tokens, leaving shared Run parsing responsible for validation. Literal program tails remain untouched. Regression checks preserve argument vectors exactly and retain rejection of positional .cpp/.cc/.cxx inputs.

The external Ninja incrementality fixture now verifies a clean rebuild actually retires selected backend state and compiles again, then executes the artifact. Existing source/header/configuration/glob-change assertions remain. The first added fixture selected an older configuration context; the final fixture marks all prior contexts and requires exactly one to retire, with fresh Ninja compilation-edge records and a working executable. Successful backend output is captured, so terminal text is not a reliable compilation oracle. Compiler-launcher caching is not disabled. Those fixture failures are not evidence of a product clean defect.

## Inspection findings

- BuildCommand::resolve build planning resets the selected external context on clean; native clean already has an executed compilation regression. The historical BUILD-I1 note alone is insufficient evidence of a current defect.
- Dev delegates execution and parsing to RunCommand::run_watched. Keep this shared route rather than introducing another parser/process owner.
- RunCommand's native watch loop uses Engine FileWatcher, ignores internal/VCS roots, and coalesces events. It interrupts the running child before invoking the next build. Preserving a working process through compilation is not implemented.
- Native watching is explicitly unsupported on Windows. External CMake Dev runs once. Single-source Dev remains outside the frozen contract. No availability claims or contract expansion were made.

## Historical remaining work at the first checkpoint

Private external/single-source Dev experiments; process-preserving rebuild ownership (including Windows executable locking); complete relevant-input observation audit; rapid/change-during-build and long-session measurements; cold/warm/cache/startup and idle CPU/RSS/latency measurements; option/help/progress consistency across all three commands; final implementation-wide validation. These are open tasks, not qualified behavior. Cross-platform execution remains pending under the owner's deferred CI policy.

## Local evidence

Private logs: `.vix/diagnostics-research/build-run-dev-*`. Focused Dev forwarding and native clean tests passed. Complete-suite execution result is recorded below after readback. Existing private CLI artifacts are preserved.

Full local Debug suite: 96/98 passed initially (104.92 s); both failures came from the newly added fixture assumptions. After correcting the oracle, the aggregate contract and standalone incrementality tests passed 2/2 (48.79 s). Unchanged passing tests were not repeated. No hosted jobs or pushes occurred. This is an incremental checkpoint, not completion of the requested scope.

## Follow-up local execution

Dev help now displays its existing help option and project/argument-tail examples. No public grammar was expanded. The option matrix records the already-executed help path. The edited Dev source was formatted and checked using clang-format 18.1.3, LLVM base with Allman braces, two-space namespace indentation and 100-column limit; no tracked formatting configuration was found. Unrelated files were not reformatted.

Private `.vix/cli-improvement/lifecycle.py` executed initial compilation failure/recovery, ten successive generations (including a process returning 5), normal process exit without an idle restart loop, and Ctrl+C termination. All passed. Change-to-output latency was 0.301–0.352 seconds in this tiny fixture. This short session is not long-duration qualification and does not establish changes-during-compilation or process-preserving rebuild behavior.

Private timings (seconds, median of five except first new-context build): new-context build 0.333994; repeated build 0.104801; repeated run with diagnostics off 0.082511; direct executable 0.001106. Compiler-launcher caches were not purged. These are end-to-end observations, not isolated Vix CPU overhead or verified cache-hit counters. Raw samples and commands are retained in `.vix/cli-improvement/`.

The native Dev loop synchronously observes a child until it terminates or a watch event cancels it, then synchronously rebuilds. Keeping the previous program alive would require overlapping build/runtime ownership and explicit signal/cancellation coordination; moving existing wrappers to an arbitrary thread is not a safe demonstrated solution. Windows executable replacement additionally remains unqualified. No such guarantee was introduced.

Full local Debug run: 96/98 passed, 104.82 seconds. Two failures were the same missing help-matrix registration; corrected affected tests passed 2/2, 47.40 seconds. No assertions or timeouts were weakened. Existing source changes compile; no hosted execution occurred. External/single-source watching experiments, lifecycle implementation improvements, resource measurements and comprehensive shared progress work remain unfinished, as listed above.


## Final scope decisions and evidence

Retain stop-build-restart. Keeping the old executable alive is deliberately deferred: it would require overlapping process/signal ownership and platform-specific replacement policy. No unsafe worker-thread wrapper or artifact copying was introduced.

Confirmed unnecessary overhead: POSIX Engine observation could reap the child after the loop condition was evaluated, then call poll with all three descriptors closed for 50 ms. The new terminal-state check exits only when the child is reaped and every capture descriptor is closed. Live-child cancellation polling and descendant-pipe grace remain unchanged. `run-trace.log` shows the old 50.181 ms empty poll; `run-trace-after.log` contains no such terminal poll. This fixes retirement latency, not cache validation.

Before/after medians (five samples, seconds): warm build 0.104801 -> 0.020818; warm run 0.082511 -> 0.021869; direct executable 0.001106 -> 0.001672. Do not subtract these into a precise Vix-only CPU cost: scheduling, executable launch and backend work vary. The before trace groups discovery/manifest/context work before CMake invocation; it does not separately instrument those three components. CMake and Ninja are still invoked for dependency correctness. No compiler-cache hit rate or pure startup cost is inferred. The after experiment's first build used an existing context and is NOT a new cold-build measurement; the earlier 0.333994 s new-context result remains the only initial-context sample.

Private `during-build.py` pauses the actual compiler wrapper, applies 20 header revisions while compilation is pending, then releases it. Final value 20 was executed, with two bounded final-generation launches; the queued event causes a conservative follow-up build. Writes to `.vix/ignored.cpp` and an irrelevant log caused no restart. Initial/subsequent failures, process retirement, manifest edits and sanitizer runtime failures retain the existing NativeDevLifecycle regression. No additional concurrent build machinery was needed.

Private external-mode prototype: `watch-probe.cpp` uses Engine FileWatcher directly; `modes.py` composes it with existing Vix Run discovery/build/process routes. External CMake and single-source modes each rebuilt two edited generations and preserved exits 0 and 1. Separate input probes observed headers and CMakeLists.txt. This is private orchestration evidence, not production automatic watching. Minimum production work: share the existing stop/build/run loop with backend-specific input selection; include CMakeLists/.cmake files for external projects, source/depfile-derived headers for single-source, and route cancellation through the existing observed process. Public grammar approval and native lifecycle qualification remain prerequisites. No new public flags or modes were exposed.

Help now consistently groups verbosity, quiet and help under general options rather than Diagnostics; Dev includes practical project/argument-tail examples. Existing concise Run/Dev successful-build silence is preserved so application output remains identifiable. Existing Build up-to-date decisions and measured backend progress are retained; no speculative cache-hit, restart count or progress percentage was added. Errors remain at the existing semantic boundary.

Observation limits: native watching covers its project root with existing internal/VCS exclusions. Headers outside that root are not newly qualified for automatic observation. Windows native watching remains unsupported; external CMake Dev remains one-shot and single-source Dev remains unapproved. These are explicit capability boundaries, not inferred cross-platform passes. No multi-hour soak or universal memory bound is claimed from finite measurements.

All edited C++ hunks were checked with clang-format 18.1.3 using the previously recorded local style. Only changed ranges were formatted; no repository-wide formatting was performed. Raw experiments, scripts, logs and JSON samples remain under `.vix/cli-improvement/`.


## Final validation and disposition

- Complete CLI Debug suite: **98/98 passed**, 99.50 s.
- Complete relevant Engine suite: **20/20 passed**, 0.97 s.
- Complete Engine ASan/UBSan suite with `ASAN_OPTIONS=detect_leaks=1`: **20/20 passed**, 1.92 s; no sanitizer findings.
- Final build logs contain no compiler-warning lines. Raw final logs: `completed-build.log`, `completed-tests.log`, `engine-build.log`, `engine-tests.log`, `engine-asan-build.log`, `engine-asan-tests.log` in the private experiment directory.
- Extended Dev experiment: **200 generations**, median change-to-output 0.251487 s, maximum 0.353908 s. All sampled RSS values were 11,104,256 bytes. Ten-second idle CPU ticks remained 69 -> 69; process interrupted with status 0 and no idle restart loop. Samples are process RSS, not live allocation counts, and the finite workload is not a multi-hour qualification.

Scope disposition: existing native lifecycle verified without introducing concurrency; terminal process-retirement delay corrected and measured; relevant in-root source/header/manifest observation and exclusions verified using existing regressions plus gated experiments; private additional-mode feasibility established without changing grammar; help grouping corrected; ordinary output and semantic diagnostics preserved. Optional keep-running compilation is deferred by decision. New public watching capabilities require owner approval and platform qualification. Windows/macOS execution of the POSIX correction and extended scenarios remains pending the deferred release campaign. No hosted CI, push, official documentation, new flag or unrelated feature was introduced.
