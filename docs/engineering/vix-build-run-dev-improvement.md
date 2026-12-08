# Build, Run and Dev implementation record

Status: initial correction and regression expansion; the requested improvement scope is not complete. Baseline b3f420d, CLI cfb7132. Diagnostics architecture and code assignments remain unchanged. No hosted execution or pushes are authorized for this work.

## Implemented

Dev's source-mode rejection examined every token before `--`, including option payloads. A valid cwd `runtime.cpp`, project directory `project.cpp`, or environment assignment `FILE=main.cpp` was incorrectly rejected. The guard now excludes recognized value-taking option payloads and option tokens, leaving shared Run parsing responsible for validation. Literal program tails remain untouched. Regression checks preserve argument vectors exactly and retain rejection of positional .cpp/.cc/.cxx inputs.

The external Ninja incrementality fixture now verifies a clean rebuild actually retires selected backend state and compiles again, then executes the artifact. Existing source/header/configuration/glob-change assertions remain. The first added fixture selected an older configuration context; the final fixture marks all prior contexts and requires exactly one to retire, with fresh Ninja compilation-edge records and a working executable. Successful backend output is captured, so terminal text is not a reliable compilation oracle. Compiler-launcher caching is not disabled. Those fixture failures are not evidence of a product clean defect.

## Inspection findings

- BuildCommand::resolve build planning resets the selected external context on clean; native clean already has an executed compilation regression. The historical BUILD-I1 note alone is insufficient evidence of a current defect.
- Dev delegates execution and parsing to RunCommand::run_watched. Keep this shared route rather than introducing another parser/process owner.
- RunCommand's native watch loop uses Engine FileWatcher, ignores internal/VCS roots, and coalesces events. It interrupts the running child before invoking the next build. Preserving a working process through compilation is not implemented.
- Native watching is explicitly unsupported on Windows. External CMake Dev runs once. Single-source Dev remains outside the frozen contract. No availability claims or contract expansion were made.

## Remaining work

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
