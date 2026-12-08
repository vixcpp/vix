# Git acquisition performance and resources — internal record

Internal record, not official documentation. Canonical baseline `6c31ef9590e4bfbbce649609b5557159617ceff7`, CLI `f8fcc7a950ae49321584b58f97153d9153489184`, branch `next`. Preserve Git-first resolution, package target scoping, Registry independence, exact locked installation, transactions and diagnostics. No new public options, aliases, plugins, CMake adapters, Registry deployment, pushes or hosted jobs.

## Findings and implementation

The prior 8 MiB numbers were Debug measurements. Equivalent Release execution is materially faster; they were not evidence that optimized installation necessarily takes six seconds. This investigation rebuilt the existing Release directory against the accepted baseline, retained both baseline executables under ignored `.vix/git-acquisition/`, and compared identical local fixtures before and after. Preliminary samples overlapping compilation are retained under `baseline-debug/` but excluded from the comparison. Final `before-*` and `validated-*` samples run serially without concurrent Vix builds or test campaigns. Machine load/frequency and warm OS caches remain measurement limitations.

A confirmed redundancy was found in `FilesystemPackageContentStore::read_object`: it hashed the input, called the strict canonical parser (which reconstructs exact encoding and hashes it), and then canonicalized/hashed the same tree again. A warm Install inspected the store, read it again for materialization, and parsed/hashed again in materialization: seven full content digests in those paths, before accounting for ordinary filesystem comparisons. These are not seven independent integrity authorities.

The correction preserves the early raw checksum guard, then reuses the strict parser's content ID and exact-encoding validation rather than encoding and hashing a third time. `PersistentPackageContentReadResult` carries its owned verified tree alongside the canonical bytes. Materialization consumes that snapshot, releases the encoded copy and still compares every existing file, path, symlink and executable mode against the expected tree. There are now four full digest computations in warm Install: the early raw checksum and strict parser checksum in each of preflight and materialization's read. This preserves the opportunity to catch intervening store corruption. No timestamp trust, persistent verified-bit cache, skipped hashes, cryptographic algorithm changes or new content identities were introduced.

Stage measurements also identified byte-at-a-time vector/string payload copying in `PackageContentDigest.cpp`. Checked-length payload parsing now uses a bulk byte copy and encoding appends the contiguous byte representation. Canonical framing, digest algorithm and validation are unchanged. A 4,096-byte all-values regression compares an independently generated Python SHA-256 reference and decoded payload. Intermediate `after-*` measurements cover snapshot reuse alone and `final-*` adds bulk copies; both evaluated removing the early raw checksum. The final `validated-*` retains that early guard to reject corrupt storage before allocating a parsed tree. Only `validated-*` is the resulting implementation evidence.

The concrete store, not an arbitrary transport, creates the snapshot. The parser still rejects malformed lengths, invalid paths, duplicates, noncanonical ordering, unsafe links and trailing bytes, and compares the computed content ID with the requested ID. New regression coverage corrupts the backing file after a successful snapshot, verifies the next read fails and verifies the earlier owned snapshot still represents the original bytes. Existing corruption and materialization-conflict tests remain active. Admission's independent verification/publication checks remain unchanged.

## Acquisition reuse assessment

- `MetadataAcquisition.cpp` already deduplicates identical repository/revision requirements within catalog acquisition. Shared transitive requirements are not blindly fetched once per parent. Different reference intents still need resolution even when they ultimately reach the same commit.
- `read_git_object_tree` already enumerates with `ls-tree` and reads all blobs through one `cat-file --batch`; replacing this with one process per file would regress it.
- Required content is deduplicated by content ID. Warm/offline installation already launches no Git process. The optimization targets verification cost, not nonexistent repeated warm fetches.
- Add/Update metadata acquisition and Install are separate invocations and trust/publication phases. Automatically persisting metadata's entire acquired tree in the content store would change side effects and retention. No unaudited global repository cache was added. An invocation-local immutable tree handoff is useful only where acquisition and installation genuinely share that invocation; current commands do not universally do so.
- Complete ref-history fallback for reachable pinned commits remains intact. Fetching only a tip is not a valid replacement for unavailable historical object acquisition.
- A streaming canonical encoder/parser could reduce peak buffers further, but requires preserving exact canonical ordering, path conflict validation and verification-before-publication. This change does not pretend the present whole-tree model is streaming. Eliminating demonstrably duplicate verification is the smaller validated correction.

## Measurement methodology and raw evidence

All experiments use controlled local repositories and ordinary Git file transport on Linux x86_64. No production credentials or Registry were contacted. Debug: GCC 13.3, C++20, existing Debug configuration. Release: the same source/toolchain with `-O3 -DNDEBUG`, LTO off. Existing dependency build trees were reused. These results are not Internet transfer measurements or cross-platform qualification.

`.vix/git-acquisition/bench.py` creates an isolated consumer/cache for each case, uses invalid Registry configuration, runs Add, cold Install, three warm Installs and three offline Installs, verifies command success and records stdout/stderr. Workloads: the unchanged prior 8 MiB incompressible `data.bin` package; 1,000 small synthetic headers (roughly 256 KiB payload); and a 2,000-file nested synthetic source tree (roughly 8 MiB). The source fixtures are deliberately compressible layout workloads, not a claim to represent every real repository. The existing eight-node shared/transitive graph is measured separately.

Each command records wall time, user/system CPU, peak RSS and filesystem input/output block counters through GNU time. This includes child resource accounting; reported maximum RSS is not the sum of simultaneous parent/child resident sets. Logical file sizes and allocated disk blocks are separate measurements. Fixture aggregate disk totals include the consumer's cache/materialization plus small state/log files, not the remote repository or a peak acquisition quota. Syscall traces count subprocess activity and network calls; exec PATH failures must not be mistaken for successful process launches. No byte counts inferred from read/write traces are advertised as network payload.

The private C++ `stages.cpp` harness calls the existing production interfaces and decorates `GitCommandRunner` to time init, fetch, type check, enumeration and batch blob reads. It times encoding+digest, digest alone, parsing+roundtrip+digest, candidate verification, admission/write, store inspection/read and materialization/write/reuse separately. These inclusive stages overlap logically and must not be summed into a fabricated end-to-end total. It keeps intermediate results alive for inspection, so its peak RSS is not an estimate of CLI working memory. Preserved baseline and rebuilt final harnesses use the corresponding implementation. Digests and validity are checked. Disk sampling uses a private TMPDIR and a 10 ms observer; reported maxima are sampled lower bounds, not exact peaks or enforced limits.

## Resource policy: guarantees, proposals and blockers

Implemented improvement: fewer redundant hashes/encodings, an owned verified snapshot and release of unnecessary encoded materialization bytes. Existing strict parsing detects incomplete protocols and malformed lengths; failed acquisition cannot become successfully installed incomplete content. Existing normal workspace cleanup and transaction recovery are retained. LFS pointers and tracked submodules remain explicitly unsupported.

The following remain proposals rather than silently activated repository-size or Internet-timeout policy. Local fixtures cannot establish a universally correct maximum package size or remote authentication latency. `.vix/git-acquisition/proposals.json` preserves initial engineering candidates for owner review:

| Resource | Candidate policy | Current guarantee / limitation |
|---|---|---|
| Git stderr evidence | Retain at most 1 MiB, mark incomplete, fail explicitly if complete evidence is required; drain/retire safely | Current runner retains all stderr; measured stress evidence below. Retention alone does not stop a child. |
| Git protocol stdout | 256 MiB invocation/protocol budget; reject overflow without presenting a truncated package as valid | Current runner captures complete output in memory. This proposed ceiling is headroom over measured workloads, not qualified support for 256 MiB objects. |
| Individual blob | Proposed 64 MiB ceiling with checked cumulative accounting before reading payload | No such product ceiling activated. Requires `cat-file --batch-check` or incremental header processing before whole output capture, otherwise it is only post-allocation rejection. |
| Canonical bytes / entries | Proposed 256 MiB and 100,000 entries, shared checked accounting through acquisition, parse and store | Existing whole-tree model and multiple buffers can still use multiples of payload. Proposed values need workload/compatibility review; entry count alone is not a memory bound. |
| Deadline / cancellation | A caller-owned finite deadline and cancellation source; terminate owned processes, drain for a bounded grace, return failure | No new universal timeout inferred from localhost timings. Terminal process-group interruption is tested; arbitrary parent-only termination is different. |
| Temporary Git disk | Private per-acquisition budget with explicit failure and normal cleanup | Monitoring is not a hard quota: Git can grow between samples. Hard enforcement needs filesystem/job/container isolation appropriate to each native platform; no application-wide file-size restriction is acceptable. |
| Cleanup | Remove only owned private workspaces; retain transaction journal semantics | Normal cleanup observed. Abrupt termination may leave temporary directories. Age-only deletion cannot establish that another live invocation no longer owns a directory. |

The exact process-integration blocker is Engine `Process::observe`: it supports output bounds, cancellation and process ownership, but its `Command` has no stdin payload channel. Git `cat-file --batch` needs concurrent bounded stdin writing as well as output draining. The current Git runner owns writer/readers separately and waits/joins indefinitely; killing just the direct child does not necessarily retire descriptors inherited by helpers. A correct deadline implementation needs that input channel and group/job retirement on supported providers, not merely a timeout around `waitpid` or a detached timer. This record does not claim that the resource investigation produced hard acquisition memory, time or disk bounds.

The proposed numerical budgets are intentionally **not accepted release guarantees**. They are a review starting point based on the measured sizes and stderr stress; larger workloads and native process ownership must be qualified before activating them. They add no public flags. No data is silently truncated to improve performance.

## Aliases and reference policy

The basename-derived root alias remains unchanged. A controlled two-root experiment verifies the second same-basename Add fails without modifying manifest/lock; an explicit distinct alias using the existing manifest model resolves and installs both repositories. Their identity strings remain distinct.

Recommended contract for approval: preserve every existing alias; only when a new automatically derived alias collides, propose a suffix derived from the exact validated repository identity (for example 12 hex SHA-256 digits, extending on collision). Detect collisions against all existing aliases. Never rename established dependency uses silently. Do not merge URL spellings or add a new command option as part of this task. Since this affects persisted user-facing aliases, it is not activated here.

Branch Update follows its named branch, tag Update follows its named tag, commit requirements remain pinned, Install follows only the valid lock, unavailable content does not trigger resolution, and offline installation has no remote acquisition. Tags are not semantic versions. Existing Git-first regression tests exercise these policies after the correction.

## Future executable acquisition

Reusable existing foundations: exact source/commit identity, source validation, canonical content IDs, verified store, materialization, owned temporary work and project mutation/recovery. The verified snapshot is reusable internally without a plugin abstraction. Executable selection, trust decisions, tool activation, global install locations and PATH behavior remain separate from dependency graph resolution. No plugin discovery, executable installation or new public API was implemented.

## Qualification status

Native Windows/macOS qualification remains deferred; no hosted jobs were launched. Resource policies above must not be described as implemented limits. Cross-platform process cancellation, job ownership, pipe retirement and hard storage quotas remain explicit further implementation/qualification decisions. Existing formatter, diagnostics, creation and transaction behavior are protected by the complete local CLI suite. Final observed results, tables and commits follow below.

## Final comparative measurements

Warm/offline rows use medians of three invocations; metadata/cold rows are single observations. Times are milliseconds.

| Build | Workload | Metadata before → final | Cold before → final | Warm before → final | Offline before → final |
|---|---|---:|---:|---:|---:|
| debug | large | 1559.17 → 1174.69 | 10173.87 → 4119.25 | 7875.48 → 3384.22 | 7779.00 → 3403.61 |
| debug | small | 227.57 → 256.00 | 642.36 → 453.99 | 358.25 → 175.61 | 360.52 → 182.16 |
| debug | tree | 1647.30 → 1131.95 | 10188.47 → 4552.57 | 7915.78 → 3521.08 | 7909.96 → 3447.34 |
| release | large | 622.05 → 622.28 | 1271.69 → 924.64 | 525.84 → 270.32 | 511.87 → 262.73 |
| release | small | 156.72 → 156.68 | 250.90 → 206.17 | 40.34 → 35.19 | 41.87 → 36.73 |
| release | tree | 376.63 → 396.51 | 1075.64 → 850.49 | 537.48 → 290.83 | 530.27 → 292.73 |

Warm-install CPU medians and maximum observed process RSS across its three samples (not allocator live bytes):

| Build | Workload | CPU user+system before → final (s) | RSS before → final (KiB) | Final fixture logical / allocated bytes |
|---|---|---:|---:|---:|
| debug | large | 7.85 → 3.37 | 56684 → 58728 | 16,780,092 / 16,875,520 |
| debug | small | 0.35 → 0.16 | 12772 → 12828 | 562,323 / 4,501,504 |
| debug | tree | 7.89 → 3.50 | 59524 → 55516 | 16,488,321 / 16,596,992 |
| release | large | 0.52 → 0.26 | 55124 → 57004 | 16,780,092 / 16,871,424 |
| release | small | 0.03 → 0.02 | 10956 → 10384 | 562,323 / 4,501,504 |
| release | tree | 0.52 → 0.28 | 58024 → 53508 | 16,488,319 / 16,596,992 |

Private stage timings on the same 8 MiB source, one sample per stage, seconds (inclusive stages; no summation):

| Stage | Debug before → final | Release before → final |
|---|---:|---:|
| acquire | 0.9573 → 0.9660 | 0.6244 → 0.6468 |
| encode_and_digest | 0.8125 → 0.3865 | 0.0757 → 0.0586 |
| digest_only | 0.3599 → 0.3718 | 0.0451 → 0.0471 |
| parse_roundtrip_and_digest | 1.2100 → 0.3804 | 0.0845 → 0.0609 |
| verify_candidate | 0.8101 → 0.3782 | 0.0683 → 0.0569 |
| admit_write | 3.6462 → 1.5970 | 0.3104 → 0.2557 |
| inspect_store | 2.9737 → 1.3274 | 0.2300 → 0.1303 |
| read_store | 2.8999 → 1.3268 | 0.2250 → 0.1263 |
| materialize_write | 4.2346 → 1.3800 | 0.3099 → 0.1384 |
| materialize_verify | 4.7797 → 2.0705 | 0.3372 → 0.1479 |

The 8 MiB warm improvement is about 57% in Debug and 49% in Release on these samples. There is no universal memory or speed superiority claim: large-file RSS was slightly higher in the final warm samples, while nested-tree RSS fell; small/shared workloads are dominated by startup and filesystem overhead. Cold/update rows are single samples and include Git work. Digest-only cost is essentially unchanged, consistent with retaining the same algorithm. Disk content is the same canonical format; no compression or omitted content explains the speedup.

Default-reference discovery on the local 8 MiB repository returned the expected symbolic `main` branch and 72 output bytes in five trials, median **4.841 ms** (`references.json`). Reference discovery does not transfer the repository payload. The stage CSVs retain exact Git command durations and output byte counts; init/type/enumeration are millisecond-scale, local fetch dominates acquisition, and batched blob reading transfers 8,389,107 stdout protocol bytes in one `cat-file --batch` invocation. Those are protocol bytes, not Internet bytes.

The eight-node shared/transitive graph uses three samples per operation (`shared-results.json`). Debug medians: Update 447.427 → 281.374 ms, warm Install 22.004 → 25.295 ms, offline 17.599 → 21.240 ms. Release medians: Update 373.605 → 353.478 ms, warm 5.128 → 6.394 ms, offline 5.070 → 6.079 ms. This tiny graph does not demonstrate a warm-install improvement; these small differences are reported rather than hidden. Both before and final Update have **97 successful execs in 97 traced process IDs** (including Vix/Git workers), while warm and offline each have **one**, Vix itself. All these controlled file-transport traces have **zero connects**. Fetch/process counts did not fall; this correction improves canonical processing rather than advertising acquisition reuse it does not implement.

Disk observation (`disk-probe/results.json`, 10 ms samples) saw metadata temporary peaks of **8,418,231 logical / 8,511,488 allocated bytes**, and cold-install peaks of **8,418,219 / 8,507,392 bytes**. Both left zero temporary files on normal completion. Sampling ran on the intermediate verification optimization; the final correction retains the identical Git runner/workspace implementation. The separate final CLI interrupted-fetch probe left **18 files, 26,223 logical bytes / 81,920 allocated bytes** after SIGINT status -2, preserved the original manifest and absent lock, and then successfully added the dependency on retry. Transaction recovery is not synonymous with removal of abandoned acquisition workspaces.

The native runner stress probe retained exactly 1 MiB and 16 MiB stderr from a controlled failing child (status 7 in both cases). GNU-time maximum RSS was **10,304 and 20,184 KiB** respectively, including fixture-child accounting. A child deliberately held open remained blocked until explicit process-group SIGINT and then exited -2. This short observation window is not evidence of every possible timeout behavior; source inspection establishes the runner's indefinite wait/join policy. No limit was bypassed, no truncated payload was accepted, and no product-wide resource guarantee is inferred.

## Final regression evidence and reproduction

- Complete registered Debug CLI suite: **105/105 passed**, zero failures, **145.49 s** (`full-tests.log`), on the final production implementation. Includes the existing Registry, transaction/recovery, diagnostics and Git-first tests. Two test-helper conversions were subsequently rebuilt explicitly for signed-byte warning portability; the affected four-test group passed **4/4**, **0.20 s** (`focused-validated.log`). No assertion or coverage was removed.
- Existing Clang ASan/UBSan build, focused canonical digest, filesystem store and materialization tests: **3/3 passed**, **0.15 s**, with `ASAN_OPTIONS=detect_leaks=1` and `UBSAN_OPTIONS=halt_on_error=1` in permitted execution (`sanitizer-tests.log`). No sanitizer findings. An initial strict Clang compilation exposed implicit signedness conversions in two existing test helpers; explicit conversion fixed them. Early private manual build attempts omitted test dependencies and are not counted as passes; final sanitizer evidence uses the existing CMake targets and complete dependency list.
- Debug and Release actual-command Git-first workflow: **58 invocations each**, plus the controlled interrupted child, all expected outcomes verified (`workflow-debug.log`, `workflow-release.log`, per-command captures). Each offline syscall observation reports **1 execve, 0 connects, 0 AF_INET occurrences**; the existing workflow also blocks Git invocation and makes remote source directories unavailable.
- Root alias collision fails without publication; existing explicit manifest aliases then resolve/install successfully (`aliases.log`). No auto-renaming or new syntax activated.
- Final Debug/Release incremental builds and final strict Clang sanitizer builds have no compiler warnings. Modified tracked source ranges pass the established formatter and Git whitespace checks. Private C++ measurement sources are formatted too. Raw artifacts and baseline binaries stay Git-ignored; existing unrelated CLI `.vix/` artifacts remain untouched.

Representative reproduction commands from the canonical root:

```sh
cmake --build .vix/diagnostics-research/cli-tests -j 2
cmake --build .vix/diagnostics-research/cli-release --target vix_cli -j 2
ctest --test-dir .vix/diagnostics-research/cli-tests --output-on-failure
ASAN_OPTIONS=detect_leaks=1 UBSAN_OPTIONS=halt_on_error=1 \
  ctest --test-dir .vix/diagnostics-research/phase6-1-cli-asan \
  -R 'vix_cli_native_(package_content_digest|filesystem_package_content_store|package_materialization)_tests$' \
  --output-on-failure
/usr/bin/python3 modules/cli/tests/GitFirstWorkflowTest.py \
  --cli .vix/diagnostics-research/cli-release/vix \
  --artifacts .vix/git-acquisition/new-workflow-evidence --trace
/usr/bin/python3 .vix/git-acquisition/bench.py review release
/usr/bin/python3 .vix/git-acquisition/bench.py review debug
```

Benchmark/artifact phase names must be new; scripts refuse to overwrite existing evidence directories. `--trace` belongs to the private test runner, not Vix. Syscall observation and sanitizer execution require an environment permitting those tools. Keep compilation, test campaigns and measured samples separate. The baseline executables and `before-*` samples avoid rebuilding or remeasuring unrelated prior implementations.

### Completion boundary

The measured redundant-work corrections and local verification are complete. This is **not** a claim of hard-bounded Git acquisition: stdout/stderr capture, whole-object memory, native deadlines, helper retirement, temporary disk quotas and abnormal-termination pruning still require the explicit policies/integration described above. Numeric caps and deterministic alias disambiguation remain owner decisions; no hidden limit or alias change was imposed. LFS, tracked submodules, unannotated third-party adapters and executable plugin activation remain unsupported/unimplemented in this scope. Native non-Linux execution remains deferred to the general qualification campaign.

Validated CLI commit: `3b4a46d106aba08665a36a063e0ed8db065daa8c`. The containing canonical commit records this gitlink and this internal report. Engine and other submodules are unchanged.
