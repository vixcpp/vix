# Executable plugins — private architecture experiment

Internal engineering record for design review, not an approved command reference. Canonical baseline `34ca8e84e9e4a5bce18fe5ab6d78b740c7510c07`, CLI `3b4a46d106aba08665a36a063e0ed8db065daa8c`, branch `next`. Production source, public grammar, diagnostics, Engine and domain contracts remain unchanged. All prototype code, source fixtures, receipts, captures and measurements are under ignored `.vix/plugin-research/`. No hosted CI, Registry deployment, publication or push occurred.

## Recommended minimal direction

Use a small CLI-owned managed executable catalog. Resolve built-ins first; only an explicitly installed, validated catalog entry can select an absolute executable. Forward the remaining arguments without a shell. Keep plugin installation state separate from the calling project's manifest/lock and from the official Vix installation receipt. A separate process eliminates a required Vix C++ ABI; it does not sandbox the program or remove OS/architecture/runtime compatibility requirements.

Do not use ambient PATH or project-directory discovery by default. PATH discovery is convenient for development but makes behavior depend on directory order and shadowing, and can execute an unintended `vix-name` from an untrusted working directory. A future explicit import/developer mechanism would need its own approved policy; no such option is proposed for the initial four management commands.

## Reusable implementation inventory

| Responsibility | Existing implementation | Appropriate reuse / boundary |
|---|---|---|
| Built-in precedence and help | `modules/cli/src/commands/Dispatch.cpp`, `include/vix/cli/commands/Dispatch.hpp`, `src/CLI.cpp` | One extension point after the existing command lookup, not a second built-in dispatcher. Current commands remain authoritative. |
| Structured execution | `modules/engine/include/vix/engine/Process.hpp`, `src/ProcessPosix.cpp`, `src/ProcessWindows.cpp` | argv, environment, cwd, status and observation. Avoid legacy command-string construction and Run's policy that can turn user interruption into success. |
| Current CLI interactive execution | `modules/cli/src/commands/RunCommand.cpp`, `modules/cli/src/project/native/NativeDevelopmentRuntime.cpp` | Reuse verified structured-launch knowledge; do not blindly reuse command-specific diagnostic or interruption policies for arbitrary plugins. |
| Public Process domain | `domains/process/include/vix/process/{Process,ProcessSpec,Environment,ExitStatus}.hpp` | Already models inherited streams, owned child handles, explicit waits and cancellation. Cancelling a wait is not equivalent to terminating the child. Do not introduce a CLI dependency on another domain merely to bypass an Engine gap. |
| Source identity/resolution | `Validation.cpp`, `GitPackageMetadataSource.cpp`, `MetadataAcquisition.cpp`, `Resolver.cpp` under CLI `project/native` | Existing credential-safe identities, branch/tag/commit intent, immutable graph and shared dependencies. No new resolver or Git implementation. |
| Content | `GitPackageContentSource.cpp`, `PackageContentDigest.cpp`, `FilesystemPackageContentStore.cpp`, `PackageMaterialization.cpp` | Existing exact-tree acquisition, canonical verification and materialization; retain the accepted acquisition limitations. |
| Executable selection | `NativeDevelopmentRuntime::build_native_project`, `NativeDevelopmentResult::artifactPath`, project snapshot/CMake File API | Explicit target, executable kind, unique verified artifact under the build context. No guessing the first executable. |
| Publication/recovery | `util/ProjectMutation.hpp/.cpp` | Existing lock, expected-state checking, journal, staged writes/deletes and recovery. The experiment links this code unchanged. |
| Managed Vix installation | `distribution/Runtime.hpp/.cpp`, `Distribution.hpp/.cpp`, `tools/vix-installer/main.cpp` | Useful generation/receipt/activation principles. Its official release trust, channels and Vix-specific receipts must not become a prerequisite for Git tools. POSIX activation uses a current-version symlink; Windows activation is explicitly unimplemented there. Do not reuse it wholesale as plugin installation. |

The smallest production addition is a metadata/receipt adapter, managed lookup and activation orchestration over these facilities. No embedded interpreter, dynamic-library ABI, universal build framework or new content store is justified by this experiment.

## Private executable implementation

`prototype.py` orchestrates the existing Release Vix CLI for acquisition and build. `state.cpp` links the existing `ProjectMutation.cpp`; every catalog read/list/publication acquires the production lock and performs its existing recovery. `dispatch.py` checks reserved names, loads one managed record, validates the path and artifact digest, and uses `os.execv` on the absolute executable. `observe.cpp` links the existing Engine process implementation unchanged to evaluate supervised output and cancellation separately. Python is a private experiment driver, not a proposed production runtime dependency.

Artifacts reside in unique generation directories. Activation publishes a small record only after a successful build, exact artifact selection, complete copy, executable permission setup and digest calculation. A record includes name, repository, immutable commit, canonical source digest, selected reference intent, target, dependency lock and executable digest/path. A second receipt item deliberately exercises multi-item journal interruption. The production design should prefer one authoritative activation record and avoid redundant state unless needed.

The prototype records an expected prior activation before building and compares it under the publication lock. Two concurrent publications based on the same old state yield one winner; the other reports a conflict. A failed build never publishes. Journal recovery is run before discovery as well as management, so interrupted publication cannot silently become a committed generation through an unlocked lookup. The experiment uses the existing abandon-publication seam, not a claim of testing every power-loss point.

Removal drops the activation record; existing running processes retain their generation. Old and losing generations are deliberately retained in this private experiment. Normal journal temporaries are cleaned; automatic generation pruning is **not implemented**. This avoids unsafe deletion or Windows image-lock assumptions while making the remaining disk lifecycle work explicit.

## Explicit source metadata and installation scope

The experimental `plugin.toml` contains exactly `format=1`, `name` and `target`. A production filename such as `vix.plugin.toml`, schema spelling and name-length policy require owner approval. Metadata must select a declared executable target in `vix.toml`; malformed metadata, reserved names and missing targets fail before building. A different repository claiming an already installed name fails without replacement. Installed source identity is never inferred from a basename or merged across URL spellings.

A current architectural constraint was demonstrated: `Validation.cpp` permits only library/interface package exports. The experiment supplies an explicit auxiliary interface export in `vix.package.toml` to acquire the root through today's package path; the executable remains a separate named native target. This is **not** a recommended requirement that users create fake library exports for plugins. Production should separate existing immutable source acquisition from package-export validation so an approved executable-root contract can use the same underlying source/content machinery. Library dependencies retain the existing package contract and resolver.

The adapter materializes the verified root, copies it to a disposable build directory, invokes existing Update/Install for its dependency graph, and builds the explicit target. It reads the exact named `EXECUTABLE` entry and unique artifact in CMake File API data. Production should call `build_native_project` and consume `artifactPath` directly, eliminating private path/layout adapters. The experiment resolves dependency metadata again after copying the native root; fixtures pin transitive commits so the two observations cannot drift. Production must hand off the resolved graph or explicitly pin the second phase, not claim an atomic snapshot across repeated moving-branch resolution.

Building source is an explicit trust decision: compilers, configured CMake integrations and build tooling can execute code as the user. Metadata acquisition itself did not build or execute repository scripts. Installation does not install into the caller's project or require a Registry. Prebuilt distribution, arbitrary third-party CMake adapters, unannotated repositories and general language-specific build hooks remain separate future contracts.

The first production installer can be limited to native Vix executable targets with supported dependency closure. Runtime dispatch is language/SDK independent. The separately compiled C example proves that distinction; its explicit local registration does **not** qualify a public prebuilt-install command. Shared-library/DLL/resource deployment is not solved by copying one executable. Initial fixtures use header-only dependencies and host system runtimes. A production artifact contract must either describe its runtime closure or explicitly restrict supported installations; do not advertise all shared-library plugins as working.

## Candidate public contract for approval

- `vix plugin install <git-url>` with the existing mutually exclusive branch/tag/full-commit selectors. Without a selector, discover the symbolic default branch and record its intent. Installation means explicit permission to acquire and build that source.
- `vix plugin update <name>` uses the stored source and reference intent. Branch/tag updates follow their named ref; full commits stay pinned. A failed update preserves the prior active generation. Never silently replace an installed name with another repository.
- `vix plugin remove <name>` disables future dispatch and removes managed activation state, not shared content still referenced elsewhere or files belonging to an active process.
- `vix plugin list` reads local records without executing plugin code or consulting remote metadata.
- `vix <installed-name> <arguments...>` forwards all arguments after the name literally, including options and a `--` token. `vix atlas --help` belongs to Atlas. Global Vix options before the name retain the existing global grammar. The precise `vix help atlas` behavior needs approval; prefer static installed metadata or an explicitly requested delegation, never help-time execution during ordinary enumeration.

Proposed names: lowercase portable ASCII identifier beginning with a letter, then letters/digits/hyphens; the private bound is 48 characters, not an approved public limit. Reserve built-ins, `help`, `version`, candidate `plugin`, and Windows device names (`con`, `nul`, `aux`, `prn`, `com1`–`com9`, `lpt1`–`lpt9`). Built-ins win even if a forged catalog record exists. If a future Vix release introduces a conflicting built-in, the plugin should remain manageable but not override it; compatibility messaging is a remaining design decision.

Operational Vix failures should use the existing semantic presentation boundary and category fallbacks. Do not allocate a new diagnostic numbering scheme or interpret ordinary plugin stderr/nonzero status as a Vix-owned failure. No public syntax, flags, catalog assignments or help behavior were activated by this work; the real CLI still rejects `vix atlas`.

## Executed evidence

Linux x86_64 only. `experiment.py`, `extra.py`, `transitive.py`, `finish.py`, `identity.py`, `measure.py` and `install-cost.py` retain source fixtures and captures. Initial private adapter failures (materialization layout, an unsupported Build option and fixture assertions) remain in `attempt-*`; they are not counted as successful tests. Final experiments passed:

| Case | Observed result |
|---|---|
| Git-only C++ installation | Atlas resolved/materialized through existing commands with deliberately invalid Registry configuration, built the named target and ran `v1:42`. |
| Exact receipt | Initial commit `d40ce443bd52c413a5bf05c7892bf1632eaabb72`; failed source `4d4b0d4da79a45350d19d32a732fd14867dfdaa3`; successful update `d7dafe81b26e50593abb1a893828cdf0fc69f177` ran `v2:42`. Receipts preserve source digest and dependency lock. |
| Transitive build | Tern → Middle → Base, pinned independent Git repositories; two dependency nodes in the built root lock, output `73`. |
| Reference modes | Explicit branch, annotated non-semver tag, full commit and default symbolic branch installation all succeeded. Default intent recorded `main`. Existing reference semantics were reused, not reimplemented. |
| Independent executable | Orbit compiled with `cc`, without Vix SDK; same dispatcher preserved spaced/empty arguments and status 41. |
| Arguments / environment / cwd | Literal space, empty argument, `$(touch SHOULD_NOT_EXIST)` and option text preserved; no sentinel file created. `PLUGIN_VALUE` and calling cwd preserved. |
| Binary pipes / status | Atlas preserved NUL-containing stdin/stdout and `err\0x` stderr separately; statuses 23 and 37 remained actual application results. |
| Terminal / interruption | PTY reported `isatty(stdin)==isatty(stdout)==1`; newline input returned. Typed Ctrl+C and explicit process-group SIGINT both terminated with signal 2 (Python status -2, conventionally shell 130). |
| Engine observation | Inherited piped stdin worked; a one-second cancellation request retired the owned POSIX process with SIGTERM/status 143. Capture completeness was false on that interrupted observation and was not described as complete. |
| Large forwarded output | Engine forwarded exactly 1 MiB on stdout and 1 MiB stderr while the 1 KiB retention budget marked evidence incomplete. Ordinary output was not truncated by that budget. |
| Failed update | Invalid C++ failed compilation; receipt bytes and prior executable output stayed unchanged. Subsequent valid update succeeded. |
| Publication concurrency / recovery | Two same-snapshot publishers produced one success; the existing interruption seam's partial publication was rolled back by the next managed read. Journals were clean afterward. |
| Removal during execution | Existing waiting Atlas process remained alive; new dispatch failed after removal; SIGINT retired the old process. Restoring a valid activation worked. |
| Discovery trust | PATH/project-local `vix-absent` was never selected. Missing, corrupt and symlinked artifacts failed explicitly. A forged `build` record did not override `vix build --help`. |
| Nonexecuting list | Listing still returned Atlas metadata while its executable was temporarily absent. No plugin was run to list it. |
| Credentials / ownership | Synthetic credential-bearing URL rejected without the secret in captured diagnostics. A second repository claiming `atlas` was rejected with the original activation unchanged. |
| Offline invocation | `invoke.strace`: zero socket/connect calls and no Git process. Only Python, the local state helper, and the installed executable were executed. This demonstrates no network required for this fixture's dispatch, not a sandbox preventing plugins from networking. |

`readelf -d` found no Vix shared-library dependency. Atlas (22,856 bytes) depends on host `libstdc++`, `libgcc_s`, libc; Orbit (16,096 bytes) depends on libc. Independent evolution therefore still needs explicit host/runtime compatibility, but no shared Vix C++ ABI.

## Performance and resources

Release Vix build reused, local Git file transport, warm compiler/system caches; no Internet performance claim. Dispatch/list/read medians use **40 invocations** each; raw samples are in `measurements.json`. Resource rows are separate GNU-time samples, not allocation counts.

| Operation | Median | Reported maximum RSS |
|---|---:|---:|
| Direct Atlas execution | 1.216 ms | 3,540 KiB |
| Python managed dispatch + lock helper + digest + exec | 47.563 ms | 17,860 KiB |
| Native helper list | 1.527 ms | 3,836 KiB |
| Native helper record lookup | 1.536 ms | 3,832 KiB |

The roughly 46 ms difference is private Python startup/import, source-derived built-in lookup and helper-process overhead as well as validation. Helper lookup timings do not include the artifact hash. These are not predicted production C++ costs. A production adapter should use the existing dispatcher and lock directly, without a helper subprocess or runtime parsing of CLI source. No claim of optimized plugin dispatch is made.

A fresh-cache Nova installation measured **1.439 s total**: source resolution 80.08 ms, materialization 92.98 ms, build dependency resolution 69.76 ms, dependency installation 7.92 ms, native build 1.158 s and activation 22.89 ms. A successful update measured **1.306 s total**, including 1.083 s build; a failed compilation update took **0.778 s** and preserved the prior executable. These are one observed operation each, not statistical latency guarantees. The three-operation harness took 3.75 s wall, 2.36 s user and 1.31 s system CPU; GNU-time maximum RSS was 97,420 KiB including compiler/child accounting, not aggregate live memory.

At that observation, managed generations/receipts occupied **287,612 logical bytes / 380,928 allocated bytes**. Retained losing/old generations are included; source caches, build trials and later experiments are excluded. Raw data: `installation-costs.json`, `install-cost.time`, stage captures. The extra resolution in the private adapter is visible rather than hidden as dispatch cost. Listing/discovery do not build. Invoking an installed tool performs no acquisition.

## Process and trust boundaries / production prerequisites

1. **Interactive launch:** POSIX exec replacement preserves inherited descriptors and true terminal behavior, but cannot perform post-exit management. Supervision must preserve raw child status and ordinary streams. Engine observation uses output pipes; it is not binary/TTY-equivalent to inherited terminal handles. Do not add a PTY for every invocation or pretend independent stdout/stderr remain distinct after terminal merging.
2. **Shared Engine changes proposed separately:** an explicit inherited-stdio launch mode; a bounded stdin payload/writer channel for acquisition; cancellation/deadline integration with complete pipe retirement; native owned process groups/jobs. The public Process domain already has relevant lifecycle concepts, but changing wait cancellation into termination or making Engine depend on it is not authorized here.
3. **Windows:** Engine currently rejects `ownProcessGroup`; managed Vix activation also has a Windows unsupported path. Native job/console handling, Unicode argv, reparse-point/ACL checks, rename semantics and executable/DLL locking require implementation and execution evidence. No Windows/macOS/Android/WASI runtime qualification is inferred from Linux. WASI host executable spawning cannot be assumed available.
4. **Acquisition limits:** Git's missing stdin-capable observation integration, unbounded captured output/whole-tree buffers, indefinite waits, temporary repository growth and abrupt-cleanup limitations remain as recorded in `vix-git-acquisition-resources.md`. Plugin wrapping does not fix them. Reliable cancellable installation needs those shared process guarantees; hard disk quotas need actual native isolation rather than inspection caps.
5. **Installation integrity:** unique complete generations plus an expected-state journaled record are promising. The prototype is not a production adversarial filesystem transaction: same-user mutation between verification and exec remains possible, native durability/ACLs are not fully qualified, and the 16 MiB existing mutation journal is appropriate for small receipts rather than streaming arbitrarily large binaries. Do not stage executables as giant journal strings.
6. **Cleanup:** define generation leases/retirement and safe orphan pruning before release. Do not delete old images immediately on Windows, use age alone to decide a directory is dead, or equate journal recovery with removal of all abandoned builds. The prototype retains evidence/generations deliberately and has no hard disk quota.
7. **Trust:** explicit source installation is permission to execute a build, not proof the source is safe. The resulting tool can access user files/network/environment. Receipt/artifact hashes detect mismatches; they do not authenticate arbitrary same-privilege modifications. PATH-free lookup does not solve arbitrary runtime DLL/resource loading by the plugin itself.
8. **Reproducibility and compatibility:** receipts should additionally record the actual host triple, toolchain, build profile and runtime closure. An immutable source commit is not proof of bit-reproducible output. Prebuilt executables need an independent host/integrity/trust contract and are not enabled by this experiment.

## Remaining owner decisions and minimum production work

Approve the four management forms and invocation boundary; metadata filename/schema; portable name/reservation policy; ownership on same-name source conflicts; stored ref-intent behavior; help delegation; initial build/runtime-closure scope; and generation retention policy. Keep project dependencies unable to activate tools implicitly.

Then implement one small C++ CLI adapter using the existing dispatch, semantic diagnostics, resolver/content APIs, native artifact result and mutation primitives. Separate immutable source acquisition from library-export requirements, hand off the exact resolved graph, complete the shared Engine process prerequisites, and qualify lifecycle/platform integrity. Do not introduce a second resolver/store, a dynamic ABI or a generic language build framework. Production source remains untouched pending that review.

Private experiments were compiled with C++20 / `-O2 -Wall -Wextra -Werror`; C fixtures use `cc -O2 -Wall -Wextra -Werror`. Python uses the system 3.12 interpreter. The C/C++ prototype sources were formatted with clang-format. Black invocations did not complete and were interrupted; Python formatting is not claimed verified. All nine Python files passed syntax compilation and the final dispatch smoke passed. Generated fixture repositories and raw earlier failures remain preserved. Existing product regression suites were not rerun because no production implementation or test changed.
