# Vix diagnostics: Phase 4 experimental architecture validation

Date: 2026-12-06. Canonical repository `/home/softadastra/vixcpp/vix`, branch `next`; CLI submodule at `6295e51b782f8de7275af4c4b2b1f4e3fd42dd5f`. This phase uses the accepted [Phase 3 design](vix-diagnostics-semantic-contract.md), the [Phase 1 audit](vix-diagnostics-architecture-audit.md), and the [Phase 2 convergence research](vix-diagnostics-convergence-research.md). It does **not** activate a new CLI path or change production code, contracts, or existing tests. All executable prototypes and exact captures are private under ignored `.vix/diagnostics-research/phase4/`.

## Evidence inventory and reproducibility

The experiments ran on Linux x86_64 with GCC 13.3.0, Clang 17.0.6, C++20, Python 3.9.9, and GNU `/usr/bin/time`. The C++ probes built with `-O2 -Wall -Wextra -Wpedantic -Werror` (the isolated TOML bridge used `-O0 -ffunction-sections -fdata-sections -Wl,--gc-sections` and the existing bundled toml++ header). No production source or test target was rebuilt for this phase; the Phase 2 CLI diagnostic component tests remain **6/6 passed**, and all Phase 1/2 captures remain available. Do not interpret the private probe results as a production CLI test pass.

Reproduce from the canonical root:

```sh
g++ -std=c++20 -O2 -Wall -Wextra -Wpedantic -Werror .vix/diagnostics-research/phase4/capture_probe.cpp -o .vix/diagnostics-research/phase4/capture_probe
g++ -std=c++20 -O2 -Wall -Wextra -Wpedantic -Werror -I modules/cli/include .vix/diagnostics-research/phase4/parser_bridge.cpp modules/cli/src/errors/ClangGccParser.cpp -o .vix/diagnostics-research/phase4/parser_bridge
g++ -std=c++20 -O0 -ffunction-sections -fdata-sections -Wall -Wextra -Wpedantic -Werror -I modules/cli/include -isystem modules/cli/third_party/tomlplusplus .vix/diagnostics-research/phase4/manifest_bridge.cpp modules/cli/src/project/native/TomlParser.cpp -Wl,--gc-sections -o .vix/diagnostics-research/phase4/manifest_bridge
g++ -std=c++20 -O2 -Wall -Wextra -Wpedantic -Werror .vix/diagnostics-research/phase4/native_writer.cpp -o .vix/diagnostics-research/phase4/native_writer
python3 .vix/diagnostics-research/phase4/run_capture.py
python3 .vix/diagnostics-research/phase4/sanitizer_probe.py
python3 .vix/diagnostics-research/phase4/provenance_probe.py
python3 .vix/diagnostics-research/phase4/semantic_probe.py
python3 .vix/diagnostics-research/phase4/measure_capture.py
```

The scripts regenerate ignored private evidence, including `capture-results.json`, `sanitizer-results.json`, `provenance-results.json`, `semantic-results.json`, `rendered-examples.json`, `parser-bench-results.json`, `native-capture-measurements.json`, and `source-digest-cost.json`. The commands above do not reproduce the already captured Phase 1/2 CLI processes; their raw `.stdout`, `.stderr` and `.backend.log` files are inputs to the replay slices. The sanitizer script intentionally runs programs with real undefined behavior and races inside private fixtures.

## Process capture: real child-process experiment

`capture_probe.cpp` has two child pipes and a nonblocking `poll` drain. It forwards bytes to the corresponding parent stream as they arrive, retains optional raw evidence in private `0600` files with a per-invocation total cap, and records exit status, terminating signal, spawn failure, byte counts, evidence truncation and capture/forwarding failures in `meta.json`. The evidence directory must be owned by the current user and mode `0700`; raw files are opened with exclusive creation and `O_NOFOLLOW`. A fixed 64 KiB read buffer is shared between the two streams. This is a private POSIX prototype, not an Engine replacement.

| Child case | Observed result | Check |
| --- | --- | --- |
| Binary/partial writes | stdout `41 00 42 5a`; stderr `45 ff 52`; exit 0 | Exact bytes and stream identity retained, including NUL and non-UTF-8. |
| Large two-stream output | 20,971,520 bytes forwarded from **each** stream; 8,388,608 bytes retained from each; exit 0 | No deadlock or forwarded-output truncation; 16 MiB evidence cap marked incomplete. |
| Interactive open producer | `READY\n` forwarded before child exit, then input `Q` led to `GOT:Q\n` on stderr | Incremental progress while child awaited input; no timing-window-only assertion. |
| Child exit 7 | ordinary stderr preserved, exit 7 | Nonzero program exit is not itself a diagnostic. |
| SIGTERM | signal 15, shell-style exit 143 | Signal retained separately from diagnostic severity. |
| Failed exec | `spawn_errno=2`, exit 127 | Vix-owned spawn failure can produce an operational diagnostic. |
| Preexisting raw evidence file | child stdout forwarded; `evidence_error=true`; old file not overwritten | Capture failure surfaced without suppressing program output. |

The runner asserted these outcomes and completed with no timeout. Independent pipes preserve stream identity but do not establish a reliable total order across stdout and stderr. The prototype's forwarding write can block behind a non-draining parent sink; output-sink failure and a child that keeps descriptors open after exit need further policy and tests before migration. It also retains files until the caller removes them; production would need invocation-scoped cleanup and pruning. The 64 KiB buffer is a **shared** user-space drain buffer, not proof that all OS pipe buffers, metadata, or a future per-stream retention policy fit 64 KiB.

POSIX Engine already creates two pipes when `mergeStdErr=false`, but `ProcessPosix.cpp:371-375` appends both reads into one `Result.output` string. Its default merges stderr. Windows Engine `ProcessWindows.cpp:239-289` creates one pipe and assigns it to both standard handles regardless of `mergeStdErr`; no Windows process was run here. A Windows version requires two inheritable child write handles, non-inheritable parent read handles, concurrent drains, explicit `CreateProcessW`/`GetExitCodeProcess` evidence, bounded retention and cancellation/handle cleanup. Compilation or POSIX results cannot qualify that provider.

## Sanitizer provenance: actual GCC/Clang runtimes

`sanitizer_probe.py` compiled seven fixtures under **each** compiler, configured per-invocation `ASAN_OPTIONS`, `UBSAN_OPTIONS` or `TSAN_OPTIONS` with a private `log_path`, and ran each through the separate-stream capture probe. All 14 fixture compilations succeeded. Report-file names were matched to the captured child PID; original child streams and exit statuses were preserved. Leak detection remained enabled for ASan (`detect_leaks=1`).

| Runtime / fixture | GCC 13.3.0 | Clang 17.0.6 | Interpretation |
| --- | --- | --- | --- |
| Genuine UBSan overflow | exit 1, 660-byte `report.<pid>` | exit 1, 845-byte report | Dedicated report corroborates backend text. |
| Recovering UBSan, two issues | exit 0, 1,346-byte report | exit 0, 1,734-byte report | **Exit 0 does not rule out a real report.** Both issues appeared in one artifact. |
| Genuine ASan use-after-free | exit 134, 3,587-byte report | exit 134, 3,835-byte report | Fault and allocation/deallocation frames remain distinguishable. |
| TSan race | exit 66, 2,164-byte report | exit 66, no report; stderr `FATAL: ThreadSanitizer: unexpected memory mapping ...` | GCC yielded report evidence. Clang runtime did not initialize successfully here; no definitive race diagnosis is inferred from that run. |
| Fake sanitizer-shaped stdout/stderr | exit 7 or 0, no report under either compiler | same | Preserve both ordinary streams and status; produce **zero** sanitizer diagnoses. |
| SIGTERM without report | exit 143, signal 15, no report | same | Preserve signal outcome; no speculative sanitizer note by default. |

`provenance_probe.py` additionally exercised report discovery: missing, malformed, oversized (>16 MiB), stale and symlinked files are rejected; two report-shaped entries in one PID-correlated recovering file are accepted as evidence of multiple findings. An unrelated `report.999` is ignored when the child PID is 777. The probe also accepted all **seven actual report files** from the GCC/Clang experiments. The sanitizer runtimes created mode `0660` report files on this host; the containing directories were owner-only mode `0700`, so the discovery test relies on directory isolation and rejects files with other-access bits rather than requiring the runtime's file mode to be `0600`. For `log_path=/dev/null/report`, GCC UBSan exited 1 with 41 stderr bytes, `ERROR: Can't create directory: /dev/null`, and no report; this is a destination/operational failure, not a corroborated UBSan issue. A preliminary invalid path under the private research tree caused GCC's runtime to **create a parent directory with mode 0755**; the experiment restored it to `0700`. A proposed production implementation must create and verify its own private destination rather than rely on runtime directory creation. Report files and their directory require owner/mode/freshness checks, no symlinks, a size cap and invocation cleanup. This is operational correlation, **not authentication against arbitrary same-privilege code running in the child**.

## One semantic model and one presentation boundary: replay and actual slices

`semantic_probe.py` defines a private `Diagnostic` with identity, optional original domain code, severity, origin, message, optional primary and related locations, notes, suggestions, evidence references and claim basis. Process status stays in capture metadata. `present(diagnostic, sink, ...)` is the single experimental presentation entry; it does not parse a backend log. The model stores evidence **paths**, not copies of complete logs. Its Python implementation is an experimental shape, not a proposed production API or frozen identity namespace. `renderer()` is an internal formatter called only through that boundary in the vertical slices.

| Slice | Evidence route | Result |
| --- | --- | --- |
| Native and external syntax error | Phase 1/2 captured logs → actual `ClangGccParser::parse` through `parser_bridge` → model → renderer | One error each; identical message and reported line 4, column 3, with distinct source paths. **Replay**, not a newly run CLI process. |
| Missing header | External backend log → existing parser → model | One error, line 1, column 10. Replay. |
| Template overload | Backend log → existing parser, with narrow extraction of backend-reported `candidate:` notes | Three parser errors; the overload primary has **two** related candidate locations (`stl_vector.h:1281:7` and `:1298:7`) without duplicating them on later conversion errors. Replay. |
| Linker unresolved symbol | External backend log → narrow linker adapter → model | One locationless error. No guessed source/caret. Replay. |
| UBSan column regression | Phase 2 debug capture's original runtime-log prefix → model | Exact `main.cpp:2:59` retained; current production path had shown column 1. Replay; the old capture alone does not establish dedicated-report provenance. |
| UBSan/ASan/TSan | Actual GCC dedicated reports from this phase → narrow adapters → renderer | UBSan `:2:45`; ASan fault plus deallocation and allocation roles; TSan first and conflicting access roles. **Actual process-level report capture**, experimental interpretation. |
| Fake UBSan | Prior fake capture and actual Phase 4 fake process → provenance gate | No semantic sanitizer finding, despite report-shaped stdout/stderr and either exit 7 or 0. |
| Manifest | Actual `parse_native_manifest_text` in `manifest_bridge`, bundled TOML parser, private fixture → `ParseIssue` data → model | `toml_syntax_error`, source fixture, line 1, column 9 preserved. This proves the issue type carries the metadata that `NativeDevelopmentRuntime.cpp:523-529` currently flattens. Private parser execution, not CLI end-to-end. |
| Native test failure | Phase 2 capture → one result summary and evidence reference | One summary, no second full-log copy in the rendered diagnostic. Replay adapter, not full CTest output migration. |

The renderer writes semantic warnings/errors to a caller-supplied diagnostic sink (stderr in the proposed CLI wiring); child output is forwarded by the capture layer to its original streams. It supports concise/verbose views, related notes, locationless errors, evidence references and `NO_COLOR`. A forced color check emitted ANSI; `NO_COLOR=1` suppressed it. Real terminal-capability behavior and Windows console policy are not qualified by this string-sink test. One sample of the proposed plain verbose output is:

```text
error: no matching function for call to ‘push_back(const char [6])’
  --> .../main.cpp:2:45
  note (candidate) /usr/include/c++/13/bits/stl_vector.h:1281:7: candidate: ...
  note (candidate) /usr/include/c++/13/bits/stl_vector.h:1298:7: candidate: ...
  evidence: .../external_template_verbose.backend.log
  basis: reported
```

`rendered-examples.json` contains exact generated examples for all slices. The native test summary does not print the raw log twice, but production output ownership remains unmodified and unverified.

## Source fidelity and uncertainty

Locations represent file, optional line, optional column and optional end column, plus reported/inferred basis and a related-location role. The experiment asserts that an unknown column renders `generated.cpp:5` rather than `:5:1`; a heuristic position does not get a precise caret. It displays an excerpt only when a supplied digest matches the current file. Changed and missing source files produced no excerpt; generated files without source produced location text only. A tab and Unicode source line displayed without a caret because the compiler's column coordinate convention and display width were not established. An unreadable-source branch was not independently verified on this host; chmod is unreliable when tests may run with elevated privileges. The original compiler-provided excerpt/range and source-content digest or snapshot would need command-scoped ownership. A digest computed **after** compilation cannot prove the source was unchanged; a build-time digest or snapshot would be needed for that guarantee.

Five in-memory SHA-256 samples cost **2.52–2.73 ms** for 1 MiB and **20.93–25.34 ms** for 10 MiB on this host (`source-digest-cost.json`). This excludes reading files from storage and any snapshot retention. Universal snapshots or digests are therefore not justified by this phase; use them selectively where source fidelity matters and the cost is accepted.

## Resource and performance measurements

The process probe was timed with a native C++ writer, default output redirected to `/dev/null`, three repetitions per size/retention combination (`native-capture-measurements.json`). GNU time's `maxrss` is the maximum within the measured process tree, not a separately isolated parent allocation figure; wall time is rounded to 0.01 s. These are short, low-resolution runs, not a throughput claim.

| Bytes per stream | Route | Wall seconds (3) | Max RSS KiB (3) | Retained evidence |
| ---: | --- | --- | --- | ---: |
| 65,536 | direct | 0.00, 0.00, 0.00 | 1512, 1448, 1448 | 0 |
| 65,536 | capture, 64 KiB cap | 0.00, 0.00, 0.00 | 4180, 4188, 4212 | 65,536 total |
| 65,536 | capture, 16 MiB cap | 0.00, 0.00, 0.00 | 4120, 4184, 4188 | 131,072 total |
| 20,971,520 | direct | 0.00, 0.00, 0.00 | 1448, 1448, 1448 | 0 |
| 20,971,520 | capture, 64 KiB cap | 0.02, 0.01, 0.02 | 4184, 4120, 4104 | 65,536 total |
| 20,971,520 | capture, 16 MiB cap | 0.02, 0.02, 0.02 | 4112, 4172, 4132 | 16,777,216 total |

The 20 MiB streams always forwarded completely. A second Python-child timing series is retained in `capture-measurements.json`; its roughly 9.6 MiB RSS is dominated by the Python child and is unsuitable as capture-probe footprint evidence. `strace -f -c` was attempted for syscall counts but failed with `PTRACE_TRACEME: Operation not permitted`; no ptrace restriction was bypassed. Read/write syscall counts remain unmeasured.

The existing CLI parser was also measured separately with a private global `operator new` counter in `parser_bridge` (`parser-bench-results.json`):

| Input | Iterations / findings | Parser time | Allocation calls | Cumulative allocated bytes |
| --- | ---: | ---: | ---: | ---: |
| Actual external syntax log | 1,000 / 1,000 | 0.09096 s | 145,265 | 31,934,171 |
| Synthetic 510,000-byte log with 10,000 error lines | 3 / 30,000 | 0.30371 s | 994,400 | 445,428,207 |

Counts include C++ global `new`/`new[]` from the parser run, exclude `malloc` internal to libraries and aligned allocations, and are **cumulative**, not live bytes or peak RSS. The semantic adapter caps output at 64 findings and 16 notes per finding, but the current batch parser still constructs **all** 10,000 errors first. Therefore the prototype has bounded presentation and retained evidence, **not bounded parser memory or CPU** on adversarial logs. A production migration must impose a parse/input budget or support bounded incremental interpretation before claiming bounded end-to-end resources. The experiment does not rewrite the mature parser.

The Python replay adapter took 0.498 s for 100 parser subprocess invocations on the template log, including process startup; `tracemalloc` recorded about 65 KiB Python peak, excluding parser-child C++ memory. The private Python renderer formatted 10,000 verbose diagnostics in 0.188 s with about 9 KiB measured Python peak. These figures demonstrate basic feasibility only; they are not representative production C++ migration costs. Evidence files hold original logs once, but command-scoped retention and pruning are still design work. Logs may contain secrets, so private permissions and explicit cleanup are required before deployment.

## Execution gaps and migration recommendation

Direct-source CLI compilation remains unexecuted under the managed workspace policy. `modules/cli/src/commands/run/detail/DirectScriptRunner.cpp:1225-1242` uses `HOME/.vix/cache/scripts` outside the allowed project root. The public contract does not expose `--local-cache`; Phase 1 recorded that normal command parsing rejects it. No undocumented option or external cache write was used. A separately authorized environment or approved cache-root policy is needed for that end-to-end route.

No native Windows or macOS process, console, sanitizer runtime or compiler interpretation was executed. The POSIX capture and GCC/Clang sanitizer evidence cannot establish those behaviors. GCC TSan worked; this host's Clang TSan runtime failed with an unexpected memory mapping. Sanitizer report-file creation, naming, content and exit behavior require native toolchain probes. The private model does not yet adapt package/Registry identities end-to-end, all CMake issue variants, warnings, multiple compiler ranges, interactive terminal styling, output-sink closure, or every capture failure. Although recovering UBSan produced two real findings in one file, the narrow UBSan semantic adapter emitted only the first; production must account for all bounded findings and explicitly report omitted ones. An optional range field exists, but range presentation was not validated. No new CLI commands or flags are proposed here.

The experiment supports the Phase 3 direction: preserve specialized parsers and issue types, adapt their facts into one internal semantic representation, route semantic diagnostics through one presentation boundary, and leave Engine responsible only for process facts. It also identifies two prerequisites before production migration: (1) bounded parser/retention behavior, with explicit incompleteness on overflow, and (2) safe, invocation-owned sanitizer destination setup and platform-specific validation. Migrate one command route at a time with a single rendering owner; keep ordinary child output and actual process status independent. This is an experimental recommendation for human review, not approval or activation of a production pipeline.
