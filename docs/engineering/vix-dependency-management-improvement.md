# Dependency management — internal implementation record

Internal engineering record, not a public command reference. Baselines: canonical `e28c1dec1bc23d0f54aeae234c827230d571c749`, CLI `a99811a2d32210d3f3d0c0ad94a604ecef6cc90b`, branch `next`. Existing diagnostics, Engine, Standard, previous command improvements and private artifacts remain in place. No Publish/Upgrade production changes, new grammar, hosted jobs or pushes.

## Architecture and scope

The command wrappers delegate to `PackageCommandRuntime`, `NativeDependencyMutationService` and `NativePackageInstall`. Pure models/validation, metadata acquisition/catalog, backtracking resolver, signed Registry observations, canonical P10O content, verified content store, materialization and native build graph already provide distinct responsibilities. They remain authoritative. Registry identity includes configured logical Registry ID; Git identity includes repository and immutable selected commit. Update deliberately reacquires metadata and resolves; Install derives the exact content plan from a current lock and never invokes the resolver.

The Registry implementation inspected is inside the canonical CLI: `RegistryAuthority`, `RegistryMetadataSource`, `RegistrySnapshotState`, `RegistryContentTransport`, and the protocol-v1 reference authority/signing fixture. `docs/registry/VIX_REGISTRY_PROTOCOL_V1.md` documents that implementation. No historical sibling Registry repository or production endpoint was used. The reference authority is a local conformance fixture, not a deployable service. Its test-only canonical dependency encoding now supports Registry transitive requirements so actual consumers can be exercised without changing Publish.

## Confirmed defects and corrections

1. Production dependency publication used a separate temporary/backup rename mechanism, with process-local temporary names and no shared project lock or interruption journal. The existing `ProjectMutation` recovery abstraction was not connected to these commands. Add, Remove, Update and Install now coordinate through its project lock. Commands recover before preflight parsing, and mutation services reacquire/reparse under the operation lock. Install holds the lock while validating and materializing.
2. Hardened that existing transaction implementation: exclusive staged files, process-qualified names, complete writes and file flushes, checked relative recovery paths, rejection of linked ancestors/hard-linked state, bounded journal parsing, original/candidate recovery records, complete-record validation, and validation of all recovery targets before applying rollback. A conflicting external edit is retained and recovery fails explicitly. Original permission bits survive replacement and delete recovery. Staged files move into the journal before publication. POSIX flock and Windows exclusive handle ownership provide operation locking; the previous Windows unsupported lock path is removed.
3. Metadata acquisition can outlive an editor's changes. The service snapshots manifest and lock before acquisition and compares them before publication, refusing to overwrite a changed state. The transaction also compares its staged originals before publishing. This is conflict detection, not a filesystem-wide compare-and-swap guarantee.
4. Repository validation differed across command arguments, project/lock validation and resolution catalogs. A shared internal predicate now rejects credential-bearing URL identities, query/fragment identities and whitespace/control-delimited identities before acquisition. Invalid catalog identities use a neutral diagnostic subject rather than echoing a credential-bearing URL. Authentication stays outside manifest/lock identities; existing trust verification is unchanged.
5. Partial Git pipe creation and failed fork could leak previously opened descriptors/handles. The existing runner now closes them on those failure paths and constructs argv before fork. A Linux descriptor-exhaustion regression demonstrates retirement after the first pipe succeeds and the next fails. This does not replace the Git execution architecture.
6. Package success output now respects existing quiet progress policy. Install reports actual acquired-and-verified content, verified content reuse and materialization reuse from its result data; it does not label file-mirror reads as downloads or invent cache counts.

## Verification coverage

`DependencyWorkflowTest.py` executes actual commands against an isolated signed file authority and local Git fixture. It covers bare stable selection, explicit compatible requirements, a shared transitive graph, installation and repeated reuse, consumer compilation/execution, compatible update with higher incompatible and prerelease alternatives, changed selected library output, root removal with transitive retention, rejection of dangling target uses, final removal/build, empty installation, stale/corrupt lock, missing/corrupt offline content, quiet behavior, competing project lock, interrupted-publication replay before manifest parsing, credential rejection without secret echo, and Git branch/tag/full-commit selection and offline installation. Expected rejection cases assert nonzero status and preservation of state. Fixture stdout/stderr, selected graphs and timings are retained privately.

Existing resolver tests retain exact/compatible version semantics, stable/prerelease policy, shared requirements, conflicts, backtracking, missing metadata, cycles, Git revision identity and deterministic lock serialization. Existing Registry tests retain authority/signature/digest/rollback/mirror isolation. Content-store, acquisition, Git-object and materialization tests retain malformed canonical framing, unsafe tree/symlink rejection, corruption, interrupted publication and restart reuse. No trust check was replaced with a fixture shortcut.

New focused regressions exercise editor changes during resolution, cooperative lock conflicts, normal rollback, recovery after interrupted replacement/deletion, permission preservation, refusal of external edits after interruption, unsafe recovery paths, and no credential echo. The historical injected `ProjectStateFileOperations` failure matrix remains covered; production uses the shared journal path, independently covered by `ProjectMutationTests` and the actual CLI recovery fixture.

### Execution evidence

Final test results and revisions are recorded in the final-results section below. Evidence root: `.vix/dependency-management/`. Sandbox-only failures are not passes: Python's default PATH selected an older interpreter without `tomllib` (the configured CTest interpreter is `/usr/bin/python3` 3.12); ptrace and LeakSanitizer required permitted execution outside the sandbox. Earlier fixture development failures (invalid TOML placement, duplicate target names, PTY CRLF and cache restoration) are retained; they are not counted as product passes.

The first full-suite run exposed the local-file identity inconsistency described below. A corrective relink overlapped the remainder of that run and invalidated later command fixtures with executable `Permission denied`; those results are retained in `full-tests-final.log` and are not accepted as final evidence. Final qualification must run after the build has stopped.

The permitted offline syscall trace (`workflow-final/offline.strace`) observed exactly one exec (Vix itself), no `connect`, no AF_INET activity, no registry-config open and no source endpoint open. The authority was unavailable, its config invalid and a Git sentinel would have recorded any invocation. Offline missing/corrupt content failed rather than invoking sources. This evidence covers the exercised paths, not arbitrary future implementations.

## Guarantees and limitations

- Grammar and version semantics remain frozen. `remove` deletes the named root requirement and resolves the remaining graph; it does not remove shared cached objects. A still-referenced target use must be removed explicitly rather than silently editing project targets.
- Filesystem recovery is not universal multi-file atomicity. Cooperative Vix writers serialize, but unrelated readers can observe the brief publication interval. Individual files are flushed; directory durability and sudden power-loss recovery are not claimed. External filesystem replacement races are not universally prevented. Vix dependency commands recover journals; builds are not newly turned into transaction readers in this work.
- State files are limited to 16 MiB each and journals to 1,024 records. A dependency transaction normally contains two files. Retained originals/candidates are proportional to those limits; this is not a bound on the TOML parser, Git subprocess output or total backend memory. Incomplete/corrupt journals fail closed and remain for manual inspection. Termination before a complete journal may leave an exclusive staging file; this work does not delete unknown historical temporary data. Ownership, ACLs, xattrs and timestamps are not universally preserved; existing permission bits are.
- Git/network subprocess cancellation and remote progress have no new public controls or universal deadlines. Git process capture and disposable object-database disk growth are not claimed bounded by the transaction limit. Abnormal process termination can leave disposable acquisition directories. The global verified content store has no new quota or garbage collector. These are retained resource/lifecycle limitations, not claims of transactional installation across all packages.
- Validated content is acquired before materialization begins; interruption can leave some correctly materialized packages. Reinstall revalidates/reuses them. It does not rewrite manifest/lock, resolve, or silently repair a corrupted cached object by accessing the network in offline mode.
- Current native build integration rejects colliding project-target names across packages. The fixture uses distinct `leaf_core` and `wrapper_core` while preserving package-local exported name `core`. Whether to namespace backend target names is an owner design decision, not an implicit redesign in this task.
- The full suite exposed an existing identity contradiction: Install supported local `file:///...` Git locks, while catalog validation rejected the empty authority. The shared predicate preserves local absolute file URLs for both resolution and install, backed by the unchanged offline lock regressions and actual Git command workflow. `ssh://user@host/...` remains rejected under the existing catalog credential policy, while SCP-style `git@host:path` remains supported. Public `<git-url>` wording does not enumerate these restrictions; broader URL acceptance requires explicit policy review rather than silently changing identity/trust semantics.
- Linux x86_64 is the local execution platform. The Windows project-lock/replacement source cross-compiles with the existing Zig Windows GNU toolchain; this is not MSVC or native runtime qualification. Native Windows/macOS and other architecture execution remains deferred as instructed.

## Final local results and measurements

Final CLI implementation: **`c5506a3d0d13e43cd225cbdd9f3cd1debda7233c`**, pinned by the canonical commit containing this record. Engine remains `f3c43d8cfcafaac4fcbc7e5f1f676ec8a1c32a98`. The final source was built with GCC **13.3.0**, C++20, Debug, using the existing CLI build and installed SDK; Python fixtures use **3.12.3**. Build logs contain no compiler warnings. Modified C++ ranges passed clang-format checks, the new Python fixture passed Black, and both repositories passed Git whitespace checks.

- Complete registered local CLI suite: **104/104 passed**, **123.55 s**, no skips, unexpected failures or timeouts (`full-tests-qualified.log`). The added CTest executable is `vix_cli_dependency_workflow`; the previous inventory was 103. Existing diagnostic boundary, Build/Run/Dev/Test/Format/New/Init regressions remain passing.
- The final actual-command workflow performed **41 invocations**, including asserted rejection cases, and passed (`workflow-final/measurements.json`, per-command stdout/stderr, `workflow-final.log`). It seeds an authority directly; it does not publish through a real Registry. Existing signed local HTTPS Registry tests also passed as part of the complete suite.
- Focused mutation/catalog/metadata/command/Git runner tests passed. After resolving the local-file identity mismatch, the unchanged acquisition and metadata tests passed (`file-identity-regression.log`) and then the complete suite passed.
- Standalone final `ProjectMutationTests` passed **ASan + UBSan + LeakSanitizer**, with leak detection enabled and no findings (`mutation-asan-final.log`, empty on success). This is focused coverage, not a new whole-CLI sanitizer qualification. The sandbox's unsupported LeakSanitizer run was superseded by permitted execution, not counted as a pass.
- Windows GNU cross-compilation of final `ProjectMutation.cpp` and changed `GitPackageContentSource.cpp` passed with Zig **0.11.0**, C++20, `-Wall -Wextra -Werror`. No Windows or macOS native execution is claimed.
- Final offline syscall observation: **1 execve, 0 connects, 90 openat calls**, no AF_INET activity, no registry-configuration/source-path open. The lock and cached content were revalidated, and no Git sentinel was invoked (`workflow-final/offline.strace`). Open counts include loader and local verification reads, not 90 remote requests.

Representative final workflow timings, measured around complete CLI subprocess execution with output captured, local signed file mirror, initially absent project store for the cold case, warm OS caches thereafter. Three samples for warm/offline medians; other rows are single observed workflow operations, not statistical performance claims. Seed preparation and fixture setup are excluded. The build rows include compiler/backend work.

| Operation | Samples | Observed time / median |
|---|---:|---:|
| Add wrapper with transitive dependency | 1 | 93.120 ms |
| Add shared root | 1 | 67.151 ms |
| Cold two-object installation | 1 | 23.506 ms |
| Warm online installation | 3 | 7.066 ms |
| Offline installation | 3 | 16.372 ms |
| Compatible update | 1 | 81.439 ms |
| Install changed selection | 1 | 40.368 ms |
| Git branch resolution | 1 | 69.678 ms |
| First Git installation | 1 | 90.944 ms |
| Same-content Git tag installation | 1 | 21.376 ms |
| Initial consumer build | 1 | 609.299 ms |
| Build after selected library update | 1 | 381.177 ms |

Separate idle-host warm measurements (`measure.py`, `measurements-final.json`) ran ten repetitions each with no concurrent build/test campaign: two-node offline install median **7.668 ms**, range **7.389–8.259 ms**; complete resolver regression workload median **8.705 ms**, range **7.903–9.362 ms**. The latter includes test-process startup and six resolver scenario groups; it is not an isolated per-resolution benchmark. GNU time reported peak RSS **10,904 KiB** for offline install and **4,796 KiB** for the resolver workload, with zero block I/O inputs/outputs in that warm sample. Those counters do not mean no logical filesystem reads. The reusable fixture's three canonical content objects occupy **2,537 logical bytes**; filesystem allocation/metadata overhead is additional. The isolated measurements ran in the local sandbox, while the traced end-to-end run used permitted host execution; do not treat their differences as an optimization result.

Actual summaries:

```text
Installed 2 locked package(s): 2 content acquired and verified, 0 verified content reused; 0 materializations reused.
Installed 2 locked package(s): 0 content acquired and verified, 2 verified content reused; 2 materializations reused.
```

Reproduction from the canonical root:

```sh
cmake --build .vix/diagnostics-research/cli-tests -j4
VIX_TEST_SDK_PREFIX="$PWD/.vix/args-qualification/sdk/sdk-package-relocated-prefix" \
  ctest --test-dir .vix/diagnostics-research/cli-tests --output-on-failure
# Use a fresh artifacts path; the fixture refuses to overwrite existing evidence.
VIX_TEST_SDK_PREFIX="$PWD/.vix/args-qualification/sdk/sdk-package-relocated-prefix" \
  /usr/bin/python3 modules/cli/tests/DependencyWorkflowTest.py \
  --cli .vix/diagnostics-research/cli-tests/vix \
  --signer .vix/diagnostics-research/cli-tests/tests/vix_cli_registry_reference_signer \
  --artifacts .vix/dependency-management/reproduction --trace
```

The trace and existing full-suite sanitizer/local-endpoint tests require a permitted environment. Do not run a relink concurrently with the command suite. Existing `modules/cli/.vix/` private work remains untracked and untouched. All task evidence is under the canonical ignored `.vix/dependency-management/`; no generated binaries, signing keys, fixtures or logs are committed. No public documentation, production registry access, publication, hosted CI or pushes occurred.
