# Formatting capability — internal implementation record

The approved command is now implemented in C++20. The production update below is authoritative; the original private experiment is retained as historical evidence. This is an internal engineering record, not website documentation.

## Production implementation update

Starting revisions: canonical `d8b3d64093fea1ab0a24510df1878707af369d92`, CLI `a9ebe5122726ae047c100046f49899e89dbda054`, Engine `f3c43d8cfcafaac4fcbc7e5f1f676ec8a1c32a98`. Engine and the existing Build/Run/Dev/Test and diagnostic implementations remain unchanged. Production changes are in CLI; the canonical internal CLI contract is updated.

### Architecture and behavior

- `FmtCommand.cpp`: approved registration/grammar, one version probe per nonempty invocation, bounded Engine observation, read-only batches and per-file attribution, existing semantic category fallbacks and plain progress. Exit 0/1/2 and partial-failure precedence match approval. Help works with project-selection options. Empty selections succeed without requiring a backend.
- `FormatFiles.cpp`: canonical project discovery, native model ownership, existing CMake File API metadata, deterministic traversal, input snapshots and Linux descriptor-relative replacement. No project configure/build or tool installation is performed.
- `FormatReplacements.cpp`: small clang-format XML-subset decoder with strict root/completeness, offset/extent/order, entity, character and output-budget validation. No LLVM, XML framework or Python runtime is linked into the command. Python is used only by the real CLI regression fixture.
- Existing CMake File API records now retain optional source directory and non-generated source paths. The reader bounds JSON input and rejects escaped JSON references. Its existing target/artifact behavior remains covered by the complete CLI regression suite.

Native implicit selection includes only declared local sources and headers under declared local include directories. It does not scan arbitrary root files. Root-wide/external include ownership is refused. CMake implicit selection reads existing Vix replies in `build` or `.vix/build/<context>[/backend]`; it checks root identity and root CMakeLists freshness, excludes generated/imported files and known dependency/build boundaries, and refuses missing source metadata or ambiguous project-owned nested target authority. Other custom build locations require explicit selection. It does not claim transitive configuration freshness for arbitrary external CMake scripts; ownership is based on the available configured snapshot. Symbolic links, symlinked ancestors, nested repositories and hard-linked selected files are refused/excluded conservatively. Explicit directory scope is the caller's selection, with known cache/generated/vendor exclusions; filenames alone cannot identify all custom generated files.

The accepted conservative transformation overlay and default two-space Allman/100-column layout are implemented. Project layout/inheritance remains active; malformed/unknown configuration fails. `clang-format 18.x` is accepted; **Ubuntu 18.1.3 (1ubuntu1)** is the exact executed backend. Other 18.x builds are accepted, not automatically qualified. Include-order sample execution, CRLF, Unicode and C++20 compilation are covered; universal semantic equivalence and full syntax validation are not promised.

### File integrity and platform scope

Linux replacement opens ancestors with `openat`/`O_NOFOLLOW`, reads regular single-link files through descriptors, compares content and device/inode/ctime metadata before commit, stages into an exclusively-created sibling, preserves uid/gid/mode and bounded xattrs, fsyncs the temporary file, and uses `renameat` only after destination identity checks. Normal exceptions unlink the temporary file. Read-only/differently-owned changed files fail. Unchanged files retain inode/mtime; check does not create replacement files. Reading can update atime; changed files acquire new inode/ctime and mtime. There is no directory-fsync durability claim and no promise of cleanup after abrupt process death. Concurrent-edit detection is demonstrated, but the final check-to-replace interval and arbitrary concurrent directory moves are not claimed race-proof.

**Changed-file writes are implemented/locally qualified on Linux only.** macOS and Windows currently fail explicitly if bytes require replacement; check-mode code remains available but awaits native qualification. Windows reparse points are rejected. Existing CLI platform restrictions remain. No unsupported platform is described as tested.

### Resource decisions

Production input/config limit is **1 MiB**, reduced from the experimental 8 MiB because even the measured 678 KB synthetic source used about 245 MiB backend RSS. XML capture: **16 MiB**; stderr: **64 KiB**; output: **2 MiB**; replacement count: **131,072**; execution: **15 seconds per backend invocation**. Retained capture is not a child-memory quota. There is no invocation-wide runtime or backend RSS bound.

Check batches contain at most **16 files**, with 8 KiB aggregate path arguments. Each snapshot is bounded, so up to 16 MiB original source may be retained for a batch, plus bounded XML/output and normal runtime overhead. All batch outcomes are staged before publication; an ambiguous/incomplete/error batch falls back to independent classification without double-counting. Actual writes are always individually validated. Selection is capped at 10,000 files; each traversal at 100,000 entries/depth 64. Formatter CMake discovery checks at most 128 contexts and 2,048 reply files/16 MiB per reply directory. The shared reader bounds each JSON read to 16 MiB, including growth during reading. These bounds do not describe all backend allocations or unlimited total repeated metadata work.

### Corrections and verification scope

The first complete suite also identified the exact command gate, top-level help and shell completions still treating `fmt` as retired. These were updated to the approved command set with the gate and all other command assertions retained. Development tests caught and corrected help handling with `--dir`, a trailing-slash mismatch between a CMake `.` source directory and the canonical root, and potential duplicate batch counts if later validation failed. A native include fixture initially used invalid public visibility for an executable; it was corrected to the existing private-include contract, preserving the assertion that owned headers are formatted and unowned files remain untouched.

The production real-command fixture contains 12 cases: file/check/idempotence metadata; arguments/missing backend/empty selection/help; symlinks/hardlinks/exclusions; native declared-source/header ownership; configured CMake ownership/generated exclusions without implicit configure; partial malformed batches; inherited configuration/CRLF; read-only/replacement failure; include-order compilation; concurrent change/unsupported backend; batch counts/single version probe; oversized input/Unicode/C++20 compile equivalence. XML unit tests additionally exercise overflow, overlapping/out-of-range replacements, incomplete documents, bad entities/control characters, batch documents and capture budgets. Existing private experiments are retained under `.vix/format-research/`; production captures and timings are under `.vix/format-implementation/`.

### Final local results and measurements

The complete registered CLI suite passed **101/101**, no skips or timeouts, in **110.22 seconds** (`final-tests.log`). After wiring the parser target into the existing optional sanitizer helper, the two formatter tests passed again in **3.24 seconds** (`verify-tests.log`). Final builds reported no compiler warnings. The isolated C++ XML parser regression passed GCC ASan/UBSan with `ASAN_OPTIONS=detect_leaks=1` (`parser-sanitizers.log`); this is parser sanitizer evidence, not a claim that the entire CLI was sanitizer-qualified. Changed-source formatting, Python formatting, shell syntax and Git whitespace checks passed.

Production timing: Linux x86_64, GCC 13.3.0, existing CLI test build, clang-format 18.1.3, warm filesystem caches, 1,170-byte input files with 31 declarations. Medians of three repetitions, **36 raw samples**, including command startup and one backend version probe. Fresh unformatted bytes precede each repetition; format includes validated replacement/fsync. No competing build ran during measurement.

| Files | Dirty check | Format | Unchanged repeat | Clean check |
|---:|---:|---:|---:|---:|
| 1 | 47.16 ms | 52.72 ms | 48.88 ms | 48.62 ms |
| 20 | 160.40 ms | 644.57 ms | 567.85 ms | 114.19 ms |
| 250 | 1,077.68 ms | 8,043.86 ms | 6,213.65 ms | 752.37 ms |

Check uses bounded batches; mutation and unchanged detection in write mode use individual backend invocations. These numbers do not establish universal performance superiority. Backend RSS measurements from the accepted experiment informed the lower input cap; they are not a production memory quota or a fresh full-CLI peak measurement.

Reproduce using `python3 .vix/format-implementation/measure.py`; samples are in `measurements.json`. Run the registered suite with `ctest --test-dir .vix/diagnostics-research/cli-tests --output-on-failure`. Private fixture and raw evidence directories remain local and preserved.

Remaining production work is native metadata-preserving replacement on macOS/Windows and deferred native qualification, not another public syntax or architecture. No hosted qualification or push was requested. Local CLI implementation commit: `fb6d7a21886ee6fe8a3a423a4ba5051a8ca069d1`. Engine remains `f3c43d8cfcafaac4fcbc7e5f1f676ec8a1c32a98`. The canonical commit containing this record pins the implementation through the CLI gitlink.

## Accepted private experiment (historical)

## Scope and baseline

Canonical `d8b3d64093fea1ab0a24510df1878707af369d92` on `next`; CLI `a9ebe5122726ae047c100046f49899e89dbda054`; Engine `f3c43d8cfcafaac4fcbc7e5f1f676ec8a1c32a98`. Existing CLI `.vix/` artifacts were present before this work and preserved. No production sources, registration tables, public contract, diagnostic codes, dependencies or build configurations were changed. Everything executable is under ignored `.vix/format-research/`.

## Existing mechanisms and backend decision

- Current CLI has no contracted formatter. Historical CLI commit `b1e84a2` contains `src/commands/FmtCommand.cpp`: extension-based selection, shell quoting/system execution, and an older `--ignore`/multiple-path surface. Its contract and execution machinery should not be restored wholesale.
- Reused `project::discover_project()` from `ProjectDiscovery.cpp`, including native/CMake authority ambiguity rejection. The normalized `Target.hpp` does not carry source ownership or generated-file metadata; native `Models.hpp::NativeTarget` does carry sources and include requirements. CMake File API integration and native models are the production integration points, not a second project parser.
- Engine `process::observe()` supplies structured arguments, separate streams, status, bounded retention and cancellation. The private C++ bridge links the existing Engine library. It forwards at most 16 MiB formatter stdout and 64 KiB stderr, then cancels; it also has a 15-second experimental deadline. It does not invoke a shell.
- Operational errors go through existing `present_diagnostic()` and category fallbacks T0000/A0000. Existing `style::info()` supplies plain progress/summary text. No formatter-specific code is assigned and no independent semantic renderer is introduced.
- Engine Watch exclusions provide useful precedent, but observing changing files and selecting files for mutation have different safety requirements. The prototype does not misuse a watcher as a formatter traversal API.

Use an external clang-format executable. Do not embed LLVM, download tools, or change global configuration. The installed backend is Ubuntu clang-format **18.1.3 (1ubuntu1)**. The experiment accepts major 18 and explicitly rejects other majors; only this exact binary was executed. An initial production support envelope of 18.x needs patch/toolchain qualification. Reproducible teams should pin the exact version and configuration: neither different majors nor arbitrary patch releases are promised byte-identical.

The upstream [18.1 command documentation](https://releases.llvm.org/18.1.8/tools/clang/docs/ClangFormat.html) describes XML replacements, check mode and file-based style discovery. [Style documentation](https://releases.llvm.org/18.1.8/tools/clang/docs/ClangFormatStyleOptions.html) documents nearest-parent configuration, inherited styles and transformation controls. Actual installed `--help`, version and default configuration are retained locally; conclusions below also use executable experiments.

## Proposed minimal semantics

Keep the requested single optional file/directory operand, `-d/--dir`, `--check`, `--verbose`, `-q/--quiet`, and help. No new ignore, install, backend-version or formatting-policy flags. Quiet and verbose conflict. Relative operands resolve against `--dir`; an explicitly selected absolute file is not silently widened to a project. No operand uses canonical project discovery; unknown or ambiguous authority is an operational error rather than an implicit whole-working-directory mutation.

Proposed outcomes: 0 means all selected files processed successfully (including an empty selection); 1 means check found formatting differences; 2 means argument/tool/configuration/read/write/partial-processing failure. A project is **not** one atomic transaction: previously formatted files remain formatted if another file fails, and the summary exposes both counts. Check never commits replacements. Quiet hides progress, not operational failures. These exit assignments and selection policy remain proposals.

The prototype recognizes `.cpp`, `.cc`, `.cxx`, `.hpp`, `.hh`, `.hxx`, `.h`, `.ipp`, `.inl`, `.ixx`, `.cppm`; it does not infer that every `.h` is valid C++ or claim modules compilation coverage. Recursive enumeration is deterministic. It skips known VCS/cache/build/generated/vendor/dependency directories, `cmake-build-*`, CMakeCache-bearing build roots, nested repositories/submodules and symlinks. Explicit files can intentionally select a file in an otherwise excluded directory. Directory selection still applies exclusions.

**Source ownership is not universally discoverable from names.** The experiment does not identify custom-named generated headers or vendored directories without metadata. Its recursive no-operand implementation is a selection experiment, not sufficient evidence for a safe universal production default. Before activation, connect native sources/includes and available CMake generated/source ownership, define the fallback for an unconfigured external project, and review the final implicit scope. Explicit files/directories remain independently useful. Do not claim that a conventional exclusion list recognizes every dependency or generated file.

All selected symbolic links (including ancestor links) are rejected; traversal does not follow links. Hard-linked files are refused to avoid silently severing shared identity. There is no intended traversal outside an explicit directory. The implementation is not resistant to a hostile concurrent ancestor-directory swap; that limitation is distinct from ordinary symlink rejection.

## Configuration and transformation policy

Nearest `.clang-format`/`_clang-format`, parent inheritance and local indentation/layout settings are respected. Configuration is never created or overwritten. Unknown options fail rather than being silently ignored. Without configuration, propose LLVM-based two-space Allman, namespace indentation and 100 columns, matching the recent Vix source conventions. There is no claimed universal style preference.

The experiment explicitly overlays a conservative no-token-rewrite policy: no include/using sorting, qualifier movement, brace insertion/removal, redundant-parenthesis/semicolon removal, numeric separator rewriting, string splitting, namespace-comment insertion or comment reflow. This exception to project policy must be approved; it is not hidden. The project can still choose normal layout, indentation and line endings. An alternative requiring approval is rejecting conflicting configurations instead of overriding these controls.

A **real compiled include-order fixture** returned `1` before formatting, `0` after bare LLVM-style clang-format reordered includes, and `1` after the conservative candidate. Raw source variants and executables are in `include-order/`; `risk-results.json` records the result. This demonstrates a concrete reason not to use backend defaults indiscriminately.

C++20 templates, concepts, a coroutine, macros, Unicode string bytes and both LF/CRLF were exercised. Representative before/after programs compiled with GCC 13.3.0, C++20 and warnings-as-errors and returned identical output `41`. This is sample evidence, not universal semantic equivalence. Mixed line endings can be normalized according to style; exact LF and CRLF cases retained their convention. Malformed `void f( {` was rejected by incomplete-format evidence. Conversely `int x=;` returned successful XML with `incomplete_format=false`: **clang-format is not a compiler or complete syntax validator**.

## File safety and resource contract investigated

`prototype.py` requests XML replacements rather than letting `clang-format -i` mutate files. It validates offsets/order/extents and complete-format status, applies replacements in memory, and compares bytes. Unchanged files retain their inode and mtime. Check preserves content/inode/mtime; reading can update atime under filesystem policy.

Changed files use a sibling temporary file, copied uid/gid/mode and available xattrs, flush/fsync, then replace. Read-only files and files owned by another uid are refused. Tests preserve mode 0640 and `user.vix-test`. Relevant observed metadata is preserved, but replacement necessarily changes inode/ctime/birth-time semantics; no claim covers every platform-specific ACL/flag. Modified-file mtime advances intentionally. The directory itself is not fsynced: this is not a power-loss durability guarantee.

Before committing, identity/size/mtime/ctime and content are checked for concurrent edits. Injected changes and replacement failure leave the current source intact and remove the temporary file. There is still a check-to-replace race; descriptor-relative traversal/commit policy and platform-native replacement semantics need hardening before a production guarantee against concurrent writers. No project rollback or automatic backup repository is introduced.

Experimental bounds: 8 MiB input per file; 16 MiB XML capture; 64 KiB error capture; 15-second backend deadline. Oversized/incomplete results fail explicitly, never silently truncate source. These are experimental bounds requiring production policy review, not new public configuration. They do not bound clang-format's own peak RSS. Normal cleanup is verified; forced process termination can leave a sibling temporary file. No blanket claim of abnormal-termination cleanup is made.

## Actual verification

`tests-final.log`: **12/12 tests passed**, 2.213 seconds. Cases cover idempotence, check immutability, unchanged inode/mtime, permissions/xattrs, whitespace paths, explicit scope, readonly refusal, LF/CRLF/Unicode/macros, inherited style with guarded transforms, malformed source/configuration, exclusions, symlink/hardlink refusal, concurrent edits, injected replacement failure, missing backend (also a real invocation with an isolated PATH, status 2 and T0000), input/output limits, native/CMake discovery, empty selection, argument conflicts, partial project failure, NO_COLOR and C++20 compile/run equivalence.

The C++ bridge built with `-std=c++20 -O2 -Wall -Wextra -Werror`; no compiler warnings. Backend and mutation tests ran locally on Linux x86_64. Windows, macOS, Android and WASI behavior is **unqualified**. Python is experiment orchestration, not a proposed production CLI dependency. No full unrelated CLI suite or hosted campaign was run because production code was unchanged.

Actual plain summary/diagnostic shape (temporary fixture paths abbreviated here; exact bytes retained in `partial.stdout`/`partial.stderr`):

```text
  1 formatted, 0 unchanged, 0 required, 1 failed
error[T0000]: Unable to format .../bad/bad.cpp
  = note: .../.clang-format:1:1: error: unknown key 'UnknownVixOption'
```

A single backend failure does not cause good files to be reported as failed or skipped files to be reported as formatted. Technical backend text is retained as evidence, not interpreted into invented fixes or coordinates.

## Performance evidence

Linux x86_64; GCC 13.3.0; clang-format 18.1.3; existing Debug Engine library linked into an optimized bridge. `benchmark.py` retains **85 raw timing samples** in `measurements.json`. File-operation rows below are medians of three repetitions; startup rows use ten. Warm filesystem caches, sequential execution, fresh unformatted bytes before each trial. Each normal benchmark file is 1,170 bytes / 31 short declarations. Formatting includes temp-file fsync; read-only check does not. These are experiments, not production performance promises.

| Files | Dirty check | Format | Unchanged repeat | Clean check | Direct backend batch clean check |
|---:|---:|---:|---:|---:|---:|
| 1 | 28.03 ms | 30.90 ms | 27.43 ms | 27.95 ms | 23.41 ms |
| 20 | 681.65 ms | 718.33 ms | 640.29 ms | 685.23 ms | 50.15 ms |
| 250 | 7,311.19 ms | 9,206.27 ms | 8,029.66 ms | 6,783.95 ms | 227.65 ms |

A separate high-file-count workload used 1,000 tiny headers (42,000 total bytes), one sample per mode: dirty check **27.52 s**, formatting **30.76 s**, unchanged repeat **26.61 s**. It isolates launch-dominated scaling, not a thousand large translation units; raw values are in `large-results.json`. The generated large-source memory case below measures a different dimension.

Direct `/bin/true`: 1.17 ms; Engine bridge launching `/bin/true`: 2.81 ms; backend version invocation: 21.25 ms; full private Python CLI single-file clean check: 102.20 ms. The latter includes Python, bridge, backend version probe, discovery/selection and formatter startup. Do not call that pure Vix overhead or compare it as an optimized native command.

A separate safe **read-only** XML batching experiment groups 16 files, verifies individual replacement data and input stability, and falls back to individual classification on malformed/mixed-policy batches. Its final median for 250 clean files was **891.76 ms** (three repetitions), versus 6,783.95 ms per-file checks. A mixed unchanged/dirty/malformed batch produced all three correct outcomes without writes. The 227.65 ms direct dry-run is a lower-cost reference, not equivalent per-file failure attribution. Batching is justified for check/discovery; do not adopt uncontrolled batch `-i` writes.

Normal benchmark parent high-water RSS was 13,512 KiB; maximum observed child high-water RSS 60,024 KiB (not simultaneous sums). A separate 20,000-function file, **677,780 bytes**, produced 5,582,774 bytes of XML. GNU time measured bare backend 1.93 s / 251,096 KiB maximum RSS; prototype check 2.04 s / 265,108 KiB maximum RSS, expected check status 1. These process-tree high-water observations are not live allocation accounting or a hard memory bound. XML parse/capture expansion and backend memory require attention before selecting production limits.

## Minimum remaining production work and review decisions

1. Approve syntax, exit meanings, implicit source ownership scope, no-token-rewrite overlay and default style. Resolve custom generated/vendor boundaries before enabling no-operand formatting.
2. Move only the approved orchestration into CLI C++, reusing discovery, native/CMake metadata, Engine and the existing renderer. Preserve the private tests; do not resurrect the historical shell implementation or introduce Python/LLVM runtime dependencies.
3. Implement and test platform-native safe replacement/metadata handling and the concurrent-edit policy. Decide acceptable limits using the measured XML/backend memory behavior. Preserve explicit failure and partial-project reporting.
4. Adopt bounded, per-file-attributed read-only batching after equivalent tests. Applying changes remains separately validated and committed per file. Cache a backend version probe within one invocation, not indefinitely across executable changes.
5. Qualify exact backend/platform combinations, config inheritance and representative C++ syntax before advertising support. Keep malformed-source limitations and potential semantic sensitivity explicit.

Reproduce from the canonical root: `bash .vix/format-research/build.sh`; `python3 .vix/format-research/tests.py`; `python3 .vix/format-research/risks.py`; `python3 .vix/format-research/benchmark.py`; `python3 .vix/format-research/batch.py`; `python3 .vix/format-research/large.py`. No production source should be selected for these experiments. The public `vix fmt` command remains inactive pending review.
