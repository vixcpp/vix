# Test command improvement — internal engineering record

This is an implementation record, not an official command reference. No public options or diagnostic identities are added. Native platform qualification beyond local Linux is deferred; no hosted CI was requested.

## Starting revisions

Canonical `dec4ecc8b68abf12e41313f1426f4a6c226ffcd4`, CLI `4fc37d411ecc97cf29812d06ef5846d03a8daeff`, Engine `1d2844f14f7fe1b97e5a823c2b60bb731d4381b5`, Error `ad3714089abf08912df1fcf55c31bd293ee431ac`. The complete submodule inventory was captured before modification in `.vix/test-improvement/baseline.txt`. Existing CLI private artifacts remain untouched.

## Decisions and corrections

- Keep CTest as the execution backend. Its test names, result classifications, durations and summaries remain authoritative. Do not synthesize assertion counts or label unexecuted tests as successful. Raw failure output is forwarded once; Vix-owned failures retain the semantic presentation boundary.
- Keep literal case-sensitive substring filtering. Native preparation now filters registered targets before building: an unrelated broken target no longer blocks a selected test. Empty filtered selections return without compiling unrelated targets and explicitly report no match.
- List filtered and unfiltered selections from the existing target snapshot, with consistent plain names and no test execution. Listing may still configure a cold project; it does not compile test targets. This removes the additional CTest listing subprocess.
- Fail-fast uses serial CTest execution together with `--stop-on-failure`. Previously the external parallel default could start later tests before the first failure was observed. Explicit raw `--ctest` forwarding remains under caller control and keeps its existing incompatibility rules.
- Native test build failures now use the existing bounded compiler/linker diagnostic path. A real watch fixture reproduced raw compiler output on stdout plus a generic diagnostic on stderr; the corrected path presents compiler diagnostics once on stderr.
- Native execution uses the existing Engine observer, separately forwarding CTest stdout/stderr while retaining at most 64 KiB combined. Forwarding is not truncated at this limit. CTest may itself combine test-process output; Vix cannot restore stream identity that its backend has already merged. No new claim of sanitizer provenance for CTest-owned children is made.
- Preserve actual one-shot backend exit status, including 130, rather than mapping interruption to success. Restore the previous SIGINT handler when the command returns.
- Replace the test-specific timestamp polling implementation with Engine FileWatcher. Start observation before the first build so changes during a build remain queued. Execute batches sequentially; reuse the existing bounded queue/debounce behavior. Watch sources, headers, CMake configuration, `vix.toml` and `vix.lock`; exclude `.vix`, version-control metadata, build output and dist trees. Relevant dependency files outside the project observation root remain outside this guarantee.
- Native and external test cancellation opt into a POSIX-owned process group in the existing observer. The real cancellation fixture demonstrated that terminating only CTest left its test child alive. Descendants that deliberately leave the group are not owned. Windows keeps existing direct-child observation; descendant retirement requires separate native implementation/qualification, and the Engine rejects an unsupported explicit group request rather than silently degrading it.

## Guarantees and limitations

Public grammar, diagnostic controls, external-only terminal `--ctest`, diagnostic catalog and interpreter knowledge are unchanged. No framework, independent watcher, process-capture system, progress renderer or global stream configuration is introduced.

The selected lifecycle is stop/retire, rebuild, execute. Watch remains active after compilation failure. There are no concurrent rebuilds. It does not keep a previous test process alive while building. External CMake builds continue using their existing build command; native test compilation now receives the same cancellation flag and POSIX group ownership. Windows descendant ownership remains distinct from the verified POSIX behavior.

Retained execution evidence is bounded; forwarding sinks can still block. Backend logs and sanitizer files have no new disk quota. Abnormal process termination can leave artifacts. Sanitizer support remains backend/toolchain-specific, with Windows attribution unsupported. Linux execution evidence does not qualify Windows or macOS behavior.

## Verification and measurements

Raw commands, outputs, timings and fixtures are retained under `.vix/test-improvement/`. Final results are recorded below after settled-source execution. A premature suite was invalidated by relinking the tested executable while real-command fixtures were running; those permission-denied outcomes are not counted as product passes or as final qualification.

### Local workload measurements

Linux x86_64, GCC 13.3.0, CMake/CTest 3.28.3; existing Debug CLI, default native backend settings, a fresh small project with one trivial C++ executable and one registered test. Each warm row is the median of five executions; cold rows have one sample. These include subprocess/backend costs and are not isolated Vix startup costs or before/after speedup claims. First execution follows cold listing/configuration, so it is a first compilation, not an entirely unconfigured command.

| Operation | Native | External CMake |
|---|---:|---:|
| Fresh-context listing/configuration | 288.12 ms | 378.57 ms |
| Warm listing | 5.19 ms | 66.16 ms |
| First compilation and execution | 83.18 ms | 92.53 ms |
| Repeated execution | 30.76 ms | 132.99 ms |
| Literal filtered execution | 38.31 ms | 137.13 ms |
| Empty selection | 5.74 ms | 81.44 ms |

External CMake continues performing its normal dependency-validating build before executing; arbitrary CTest commands cannot safely be mapped to executable targets to skip that work. No speculative cache shortcut was introduced.

After watch compilation failure/recovery, a one-second idle sample recorded zero process CPU ticks for both workloads, native RSS 11,772 KiB and external RSS 10,648 KiB, with zero RSS change during that interval. These short observations are not proof of indefinite-session memory stability. Existing Engine watcher coverage supplies queue bounds/overflow behavior; no new claim about external dependency roots or adversarial event rates is made.

The real cancellation experiment initially reproduced a live test descendant after Vix terminated CTest. With owned groups, it returned 143 in 7.70 ms and the child was no longer running. Canonical regression independently checks a child's SIGTERM acknowledgement rather than relying on sleeps to infer retirement.

Reproduction: build `.vix/diagnostics-research/cli-tests`, then run `python3 .vix/test-improvement/experiment.py`, `python3 .vix/test-improvement/external.py`, and `python3 .vix/test-improvement/cancel.py`. Raw JSON retains every timing sample. Initial invalid runs and trace evidence are retained; after the observation-options layout changed during a build, inconsistent objects were rebuilt through the header dependency before executing settled-source evidence.

### Regression coverage

- `TestsCommandContractCliTest.sh`: existing grammar, incompatible combinations, external-only raw forwarding, literal metacharacter/case filtering, separate failure evidence and CTest status 8; added canonical filtered listing, selected target isolation from broken targets, no-match behavior, native semantic compilation errors, serial fail-fast, and backend-reported skipped classification.
- `TestsWatchLifecycleCliTest.py`: actual native command, manifest change, compilation failure and recovery, generated-file exclusion, watch interruption, and interruption of an executing test child.
- `NativeDevelopmentRuntimeTests.cpp`: existing hook-based native orchestration remains exercised without replacing its backend adapters.
- `ProcessObservationTests.cpp`: opt-in owned descendant receives termination, pipes retire, actual interruption status persists; existing binary streams, bounded retention, sink closure/backpressure and direct-child behavior remain covered.
- Private external CMake watch fixture: configuration rename, compilation failure/recovery, ignored generated files and interruption, plus equivalent timing samples.
- Real native `--ubsan` overflow fixture: CTest status 8; original signed-overflow evidence appears once on backend stdout, one R0000 test-process failure on stderr, no speculative new sanitizer diagnosis. Stored under `.vix/test-improvement/sanitized/`.

### Final settled-source results

- Complete registered Debug CLI suite: **99/99 passed**, 114.75 seconds (`final-tests.log`). This includes existing Build/Run/Dev, diagnostics, grammar, package and installation regressions, not only the newly selected cases. The count increased from 98 by the real watch/lifecycle executable.
- Complete Engine suite built with `-fsanitize=address,undefined`: **20/20 passed**, 1.91 seconds (`engine-final-tests.log`), with `ASAN_OPTIONS=detect_leaks=1`. No sanitizer findings. The CLI itself was tested in Debug, not claimed as a newly completed full CLI sanitizer campaign.
- Changed C++ ranges checked with clang-format 18.1.3 using the established two-space Allman style; Python fixture checked with Black; shell fixture syntax checked with Bash; Git whitespace checks passed. Final CLI and Engine build logs contain no compiler warnings.
- Ten additional native watch generations, ten rapid header writes per generation: all final expected values observed; median edit-to-observed-result 622.44 ms including compilation/CTest. RSS ranged 10,944–10,948 KiB. This is a bounded stress sample, not an indefinite-session guarantee (`stress.py`, `stress-results.json`).
- Native/external private watch experiments both passed configuration-change, compilation-failure/recovery, generated-file exclusion and orderly interruption checks. Existing Engine watcher queue/debounce implementation is reused rather than retested by a second polling implementation.

### Pending qualification and deliberate boundaries

Windows and macOS execution of these changes is pending the owner's final cross-platform campaign. POSIX-owned groups are explicitly unavailable on the Windows provider; ordinary direct-child observation remains. Windows full descendant retirement is not claimed. Test execution remains CTest's responsibility: process status 8 describes failed CTest execution, while individual application statuses remain in backend evidence. No claim of per-test structured sanitizer attribution was added.

No external CMake target-pruning heuristic was added: CTest can register arbitrary commands. No unbounded diagnostic replay, artificial summary counters, new command options, publication or hosted CI was introduced. Successful default CTest runs can suppress individual test stdout according to CTest policy; verbose/raw forwarding retains existing controls. No assertion was weakened and no timeout was increased.

## Resulting local commits

- cli: `a9ebe5122726ae047c100046f49899e89dbda054`.
- engine: `f3c43d8cfcafaac4fcbc7e5f1f676ec8a1c32a98`.

The canonical commit containing this record pins both revisions. All work remains local; no qualification branches or hosted jobs were used.
