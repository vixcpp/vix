# Git-first dependencies — internal implementation record

This is an internal engineering record, not a public command reference. Canonical baseline: `230d6333a898db640a82e2d776bd3bda71f62215`; CLI baseline: `c5506a3d0d13e43cd225cbdd9f3cd1debda7233c`; branch `next`. Engine remains `f3c43d8cfcafaac4fcbc7e5f1f676ec8a1c32a98`. No public grammar, Publish implementation, diagnostic catalog, Registry protocol or Standard contract changes. No pushes or hosted qualification.

## Architecture and corrected defects

The existing resolver, `GitPackageMetadataSource`, `GitPackageContentSource`, canonical P10O representation, verified content store, materializer, mutation journal and package build graph remain authoritative. There is no second package manager.

- Production Add/Remove/Update eagerly loaded Registry configuration even for exclusively Git graphs. `PackageCommandRuntime.cpp` now defers Registry initialization until an actual Registry metadata query. This also handles Registry requirements encountered transitively. Git-only Install does not load Registry configuration; mixed graphs retain existing Registry requirements. Existing Registry regression coverage remains active.
- Native package targets previously shared one global backend namespace. `PackageBuildGraph.cpp` now maps each package-local target to `vix_pkg_` plus the full SHA-256 of a versioned node-identity/local-name tuple. Export mappings and internal public/private links use that mapping. Root project names and manifest references remain unchanged. Separate packages can both declare `core` and `helper`; shared nodes are emitted once. Static/shared artifact names follow these generated identifiers. This does not isolate conflicting C++ symbols, CMake-config imported target names or configuration names.
- CMake-config integration previously searched ambient package locations. Generated `find_package` now searches the verified materialization using `NO_DEFAULT_PATH`. A controlled probe showed that this alone still reuses a cached `<Config>_DIR`: the observed value stayed `old` after selecting `new`. Generated configuration now clears both the cached and normal directory variable before lookup. An actual consumer updates a Git config package from value 11 to 13, installs, rebuilds in the existing context and executes successfully. Explicit package configuration scripts execute during Build, never Add/Update metadata inspection or Install.
- Shared Git identity validation incorrectly rejected legitimate SSH usernames. `ssh://user@host/path` is accepted; embedded password userinfo, HTTP userinfo, query/fragment/control characters and leading option-like repository names remain rejected. Default-branch discovery passes an explicit Git option terminator. Diagnostics reject credential-bearing identity without echoing it.
- Exact-commit fallback used a shallow fetch of all refs, which could omit a reachable historical commit when direct SHA fetch was refused. The fallback now fetches complete reachable ref history. It cannot recover an object absent from every accessible ref when the server refuses direct object access.
- Content workspace allocation could exhaust its candidate names and continue with a directory it had not created. Acquisition now proceeds and cleans up only a successfully created private candidate.
- Canonical Git trees could represent an LFS pointer as if it were the actual asset. The reader rejects the canonical LFS version-line prefix explicitly. This is a conservative unsupported-content check, not an LFS implementation; even intentionally tracked sample pointer text can be rejected. Existing gitlink rejection remains in force.

## Resolution, identity and reference guarantees

Repository identities are kept distinct by their declared bytes. There is no speculative equivalence between HTTPS, SSH, SCP, file URLs, hostname variants or repository spellings. Distinct repositories with the same basename remain distinct nodes. The current CLI-generated root alias is basename-derived: two such roots can collide at the alias layer. Existing explicit manifest aliases support the distinction (demonstrated transitively); automatic alias disambiguation or new CLI syntax remains an owner decision.

Bare Add discovers the remote symbolic HEAD and records its branch intent. Explicit branches follow that branch on Update, including backward/force movement. Tags, including lightweight and annotated non-semver names, follow their named reference on Update; moved tags can select a new immutable commit and deleted tags fail resolution. No tag is interpreted as a semantic version. Full commit requirements remain pinned. Install uses the lock's immutable commit and verified digest, never follows current refs and never resolves a replacement. Missing remote objects fail without changing the lock; valid cached content remains usable.

The resolver retains its existing conflict/cycle policy and deterministic lock serialization. Different refs selecting the same immutable node share it; incompatible selected revisions fail rather than silently satisfying the wrong requirement. Transaction publication, pre-publication conflict checks, recovery and operation locking remain those verified in the preceding dependency record. No universal multi-file atomicity is claimed.

## Executed workflow and security evidence

`modules/cli/tests/GitFirstWorkflowTest.py` is a registered actual-command regression using local Git repositories, an intentionally invalid Registry configuration, isolated home/cache/state and no production service. It covers:

- New consumer; independent static/shared native libraries with identical local target names and internal private dependencies; a shared leaf diamond; build/run; reproduction from manifest and lock in a second isolated project directory.
- Default branch, explicit branch, lightweight and annotated tags; same-commit refs; deterministic repeated Update; branch advancement/force movement; moved/deleted tags; exact installation despite remote movement.
- Six-link dependency chain, conflicting revisions, cyclic graph, unavailable transitive/content sources, distinct repositories named `shared`, and removal retaining the remaining consumer.
- Remote replacement making a locked commit unavailable: fresh-cache installation fails, lock remains unchanged, previously verified content still installs.
- Offline installation after remote directories become unavailable, a blocking Git sentinel, and missing offline content rejection. The traced offline invocation has one successful executable launch (Vix), no connects or AF_INET activity, and no Registry-configuration access. This is observation of the fixture, not a universal audit of every external Git configuration.
- Deterministic SIGINT while a controlled Git-fetch shim is active: the process group retires, manifest/lock remain unchanged, and the next Update succeeds. This establishes terminal-group interruption behavior, not guaranteed cleanup after parent-only SIGKILL.
- Explicit header-only CMake-config metadata, no metadata-time script execution, build-time execution, locked-content update and runtime value verification.
- LFS pointers, gitlinks, absent package metadata and credential-bearing URLs rejected explicitly.

Raw captures and measurements are retained in `.vix/git-first/workflow-closure/`, earlier `workflow-final/`, and logs. The final workflow contains 58 CLI invocations plus the separately controlled interrupted process. Earlier fixture-development failures are retained, not counted as passing evidence.

The separate `.vix/git-first/ssh_probe.py` used an ephemeral loopback OpenSSH daemon, generated fixture host/client keys, strict known-host verification and a restricted forced `git-upload-pack` command for one local repository. SSH-URL key authentication and SCP-style access both added/installed successfully; the wrong generated key failed. Evidence: `ssh-probe-2.log`, `ssh-evidence-2/`. No production credentials or global host SSH settings were used. HTTPS Git authentication was not separately qualified; Git delegates authentication to its transport/helper configuration. Usernames are identities, not proof of authorization. Manifest/lock secrets remain forbidden; arbitrary Git hooks/helpers or malicious backend stderr are not a credential-scrubbing security boundary.

## Existing repositories and special content

Native integration requires an explicit `vix.package.toml` plus the native `vix.toml` model. Interface/header-only, static, shared and multiple native targets use existing models; static/shared and internal/public/private target linkage are exercised by the ecosystem. Existing `cmake-config` integration supports a deliberately supplied package config and imported targets. It is not an adapter that automatically configures arbitrary third-party CMake source trees. Repositories lacking explicit package metadata fail. The minimum future mechanism is maintainer-supplied metadata or an explicitly approved adapter contract identifying exports/build requirements; no inferred manifests or arbitrary resolution-time build scripts were added.

Git trees include tracked blobs, executable modes and symlinks under the existing canonical validation/materialization rules; existing content-source tests cover those rules. Untracked nested working repositories are not part of a commit. Tracked submodules (gitlinks) and canonical LFS pointers fail explicitly rather than yielding successful incomplete packages. Recursive acquisition/LFS downloads require a future explicit policy. No independent C++ ABI or symbol isolation is promised.

## Performance and resources

Linux x86_64, GCC 13.3 Debug CLI, existing build/dependencies, controlled local file transport, warm OS caches except where described. These are local fixture timings, not Internet throughput or Release benchmarks. Raw data/scripts: `.vix/git-first/profile.py`, `profile.json`, `*-eight-node.strace`, `*.time`, `large_probe.py`, `large/`, workflow measurements. Timings cover complete CLI operations; builds include compiler/backend time. Detailed reference/object/canonicalization CPU stages are not separately instrumented.

| Operation | Samples | Median / observed elapsed |
|---|---:|---:|
| Eight-node Update | 3 | 264.351 ms |
| Eight-node warm Install | 3 | 20.118 ms |
| Eight-node offline Install | 3 | 17.326 ms |
| Default Add (small transitive fixture) | 1 | 106.018 ms |
| Cold small content installation | 1 | 111.772 ms |
| Diamond consumer build | 1 | 787.554 ms |
| Changed-dependency rebuild | 1 | 454.395 ms |
| 8 MiB random-object metadata | 1 | 1.578 s |
| 8 MiB cold installation | 1 | 8.710 s |
| 8 MiB warm / offline installation | 1 each | 6.457 / 6.458 s |

The eight-node Update trace records 97 successful execs including Vix, shells and Git workers (1,153 exec attempts include failed PATH probes). Eight repositories each perform check-ref-format, init, fetch, rev-parse, ls-tree and cat-file operations. Warm/offline Install records one exec, no Git launch, zero connects and zero filesystem-output blocks. Update peak RSS is 11,152 KiB; warm/offline 10,816/10,916 KiB. Update's filesystem-output counter is 2,256 GNU-time block units, not transferred payload bytes. Local transport produced no socket connects; exact Git pipe payload bytes were not isolated from loader/control/file I/O and are not claimed.

The 8 MiB fixture retains 8,389,207 logical cache bytes and 8,388,900 materialized bytes. Peak RSS: metadata 38,716 KiB, cold install 64,344 KiB, warm/offline 56,052/56,168 KiB. GNU-time output block counts: 16,712 metadata, 49,432 cold, zero warm/offline. Integrity rereading/canonical verification still costs time; no checks were bypassed. Metadata and content acquisition currently fetch separately. No speculative global repository cache or shallow-fetch shortcut was introduced.

These measurements are not hard resource guarantees. Git raw subprocess capture, object database acquisition, whole-tree/canonical buffers and arbitrary remote latency remain without a complete acquisition-size/deadline policy. Large repositories can consume substantially more memory/disk than this fixture. Normal workspace cleanup is RAII-based; abnormal termination may leave private temporary state. No bounded disk growth, cancellation API for every acquisition or universal orphan cleanup is claimed. Terminal-group interruption is tested. Resource caps and retained repository reuse need a deliberate policy rather than silently rejecting otherwise valid content or hiding missing history.

## Validation and remaining qualification

The first complete 105-test run found one stale runtime test assertion expecting global `lib_core`; it was corrected to require the exact digest-scoped identifier. Assertions were not removed. The final focused build-graph/runtime/workflow run passed 3/3 in 12.32 s, including the CMake cache correction. Modified C++ ranges pass the established clang-format check; the Python fixture passes Black; Git whitespace checks pass. Final complete suite results and commits are recorded below after execution.

All existing Registry, recovery, parser, diagnostic, Build/Run/Dev/Test/Format/New/Init tests stay registered. The new Linux workflow increases the registered count from 104 to 105. This is local Linux evidence; Windows/macOS execution and transport-specific native behavior remain deferred to the general pre-release qualification. No hosted results are inferred. Existing symlink/executable tests are reused rather than claiming new platform coverage.

Future Git executable distribution can reuse exact repository/commit identity, verified content storage, materialization, integrity and transaction recovery. Tool activation, executable selection, permission/trust policy, installation lifetime and PATH management are distinct from project dependency graphs and remain unimplemented. No plugin command was added.

Owner decisions: alias disambiguation for duplicate root basenames; future source-only CMake adapters; submodule/LFS policy; acquisition limits/cancellation/reuse; whether moved named refs should ever require an additional approval policy. Current Update follows the existing named-ref contract. CMake-config packages still must avoid global imported/config name conflicts. None of these limitations requires an official Registry deployment for the demonstrated Git-only native workflows.

## Local reproduction commands

Run from the canonical root with the existing toolchain and build configuration:

```sh
cmake --build .vix/diagnostics-research/cli-tests -j 2
ctest --test-dir .vix/diagnostics-research/cli-tests --output-on-failure
/usr/bin/python3 modules/cli/tests/GitFirstWorkflowTest.py \
  --cli .vix/diagnostics-research/cli-tests/vix \
  --artifacts .vix/git-first/new-evidence-directory
python3 .vix/git-first/format.py --check
python3 -m black --check modules/cli/tests/GitFirstWorkflowTest.py
```

The artifacts destination must not already exist. `--trace` is a private regression-runner option requiring an environment permitting ptrace; it is not a Vix option. Local SSH testing requires an explicitly permitted loopback server environment. The complete suite includes existing local endpoints and sanitizer subprocess fixtures; sandbox-blocked executions must not be counted as passes. Private performance scripts preserve their fixture paths and are evidence recipes, not installed tooling.

## Final execution result

Final incremental build completed without compiler warnings (`build-closure.log`). The complete registered CLI suite passed **105/105**, zero failures, **131.14 s**, in permitted host execution (`full-tests-closure.log`). Final persistent workflow passed **58 actual CLI invocations** plus the interrupted process (`workflow-closure.log` and captures). The final targeted run passed 3/3. These results include the stale CMake-config-path correction and exact package-scoped target assertion. Earlier performance and SSH results remain applicable: the final correction changes generated CMake lookup, not Git acquisition, authentication or installation. No additional standalone ASan/UBSan build was claimed; existing real sanitizer-command regressions passed in the complete Debug suite, and preceding dependency transaction sanitizer evidence remains applicable to unchanged transaction code.

Validated CLI implementation commit: `f8fcc7a950ae49321584b58f97153d9153489184`. The containing canonical commit records this gitlink and this report. Existing untracked CLI `.vix/` artifacts remain untouched; generated fixtures, credentials and binaries are not committed.
