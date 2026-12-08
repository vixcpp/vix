# Managed executable plugins — internal implementation record

Status: approved-scope implementation and local verification complete; native qualification is deferred.
Baseline: canonical `34ca8e8`, CLI `3b4a46d`, branch `next`. This record supplements the accepted private executable-plugin experiment; it is not a public command reference or release-readiness claim.

## Implementation decisions

`plugins/Managed.cpp` owns managed records and generations, not a second package manager. Command registration, unknown-command dispatch, static help, completion inventories and the internal CLI contract now include `plugin install/update/remove/list`. Arguments after an installed plugin name are opaque, including `--help`, `--` and options resembling Vix globals. Built-ins take precedence. There is no ambient PATH or project-local executable discovery. Management remains available for removal of a future built-in name conflict.

Metadata is exactly `vix.plugin.toml` format 1, name, target. Names are lowercase ASCII, start with a letter, contain letters/digits/hyphens and have at most 48 bytes. Built-ins, infrastructure names and Windows device names are reserved. The selected native target must be executable. Repository identity cannot change underneath an installed name. Credential-containing sources use existing rejection rules, without printing the rejected URL.

`GitPackageMetadataSource::acquire_source_tree` separates immutable Git acquisition from library-export contract validation. Existing package resolution still requires its package metadata. Executable roots do not need fictitious library exports. The root tree goes through canonical content verification and the shared content store. Update resolves dependencies once in the private source tree; Install and the offline native build consume that same lock. The exact lock is checked after building and recorded. Default installation records the discovered branch; branches and tags follow reference intent on update, full commits remain pinned.

The selected release-profile artifact comes directly from `build_native_runnable_project`; its build-context metadata records compiler and configuration evidence. Native static/interface package dependencies are supported. Declared shared targets and CMake package integrations are rejected. Before activation, CMake's binary dependency inspection checks the resulting executable without executing it; unresolved, conflicting and non-system shared libraries are rejected. Only the executable is deployed. System runtime paths are recorded; Vix does not vendor or pin the operating system runtime. Arbitrary resources, runtime-loaded modules and third-party build-system adapters are not deployed or inferred. A source author must supply a self-contained executable within this contract.

## Ownership, publication and retirement

The user data directory contains `records/<name>.toml` and unique immutable `generations/<id>/executable` (Windows: `executable.exe`). Paths must be absolute and safe; symlink/reparse ancestors, hard-linked managed files, malformed records, missing artifacts and digest mismatches fail explicitly. Discovery never runs plugin code. Listing/help read local metadata only; invocation verifies the local artifact and performs no acquisition or version checking.

Each record includes repository, immutable commit, reference intent, canonical source digest, exact dependency lock, target, executable digest, host, release profile, authoritative native build configuration and generation identity. The executable is synchronized before publishing the small record through the existing ProjectMutation transaction. Expected-state publication rejects a conflicting update. Recovery runs before discovery. No binary is stored as a journal string. Failed builds/updates preserve the old activation.

A generation lease is held through build/dispatch and inherited by the launched process. Collection requires the catalog lock, absence from all active records and an exclusive generation lease; it never uses age as proof of abandonment. Removal only disables future dispatch. Existing processes retain their generation. Later management/discovery cleanup can retire unlocked generations. Normal failure handling cleans temporary builds. SIGKILL/power loss may leave an orphan until the next operation; no guaranteed immediate abnormal-termination cleanup is claimed. A program deliberately closing inherited descriptors and detaching is outside descendant-lease ownership guarantees. No same-user adversarial filesystem-race resistance or sandbox is claimed.

Cleanup failure after successful application execution cannot replace its exit status. Failed-install cleanup cannot conceal the original installation error. Activation-success cleanup failures use the semantic warning boundary and defer retirement.

## Shared Engine changes

Process observation now optionally inherits stdout/stderr, accepts a borrowed stdin payload and supervises interruption. POSIX pumps nonblocking stdin concurrently with output draining without changing global SIGPIPE policy. Windows uses the existing native observation architecture with a concurrent writer, cancellation of pending I/O, inherited console handles and optional kill-on-close job ownership. UTF-8 arguments reach CreateProcessW; the MSVC CLI entry point converts Unicode argv. No shell constructs executable commands.

Interactive plugin dispatch retains the caller's terminal process group and stdin, cwd and environment. It does not detach the process into a background group. Explicit signal supervision preserves actual child status. Managed builds and acquisition opt into owned-process cleanup. Existing callers retain defaults; Standard and public Process-domain contracts are unchanged. Concurrent signal-owning observations are rejected rather than competing for process-wide handlers. Blocking user output sinks remain a documented Engine limitation.

Git acquisition now uses Engine observation instead of separate platform pipe implementations. Per subprocess: five-minute deadline, 256 MiB stdout protocol cap, 1 MiB stderr cap and 256 MiB stdin payload cap. Incomplete input, capture failure, deadline or protocol overflow fails acquisition; truncated data is never admitted as complete content. These limits are not a child heap limit, repository disk quota, whole-install deadline or bound on all canonical-content copies. Native compilation has interruption supervision but no new total compilation deadline. Existing Git LFS/submodule restrictions remain.

## Verification and evidence

Raw captures, fixtures and measurements remain under `.vix/plugin-research/`. The production test is `modules/cli/tests/ManagedPluginsTest.py`; `PluginActivationFixture.cpp` exercises the real transaction's interruption seam. Existing Engine and package tests remain registered.

The actual-command fixture covers Registry-unavailable Git installation, branch/tag/full commit selection, native C++ root without library exports, transitive static/interface dependencies, moving-dependency exact-lock handoff, nonactivation of dependency plugin metadata, literal/binary arguments and streams, cwd/environment/stdin, application exit statuses, static list/help, direct plugin help, corruption and unsafe links, successful and failed updates, deterministic concurrent publication, interrupted activation recovery, removal during execution, lease-based retirement, PTY input, Ctrl+C, an independent executable at the same internal dispatch boundary, credential rejection and incompatible selectors. New closure-negative fixtures and interrupted-build ownership checks are included.

Engine observation tests exercise a child writing 256 KiB to each output before consuming 1 MiB binary stdin, empty input EOF, closed input and existing cancellation/retention cases. The sandbox rejected socket payload delivery; those tests are executed in an explicitly permitted host environment, not counted as sandbox passes.

Final executed test results and numerical measurements follow below.

## Platform status and limits

Linux x86_64 GNU is the locally executed platform. Linux ARM64, macOS ARM64/x86_64 and Windows MSVC paths are implemented but require the deferred native campaign. No local Windows or Apple toolchain was available; Linux execution does not establish their qualification. In particular, Windows console events, jobs, inherited generation handles, Unicode paths, runtime-library inspection and macOS shared-cache dependency inspection need native evidence. Host detection rejects unsupported host/ABI combinations, including currently unrecognized musl/Android/WASI installation hosts, instead of silently claiming compatibility.

Independent executable processes do not imply security sandboxing. Explicit installation authorizes acquiring and building source as the user. No production Registry, publication, hosted CI or remote push is used. Project dependency state is separate from user plugin activation. Shared cached content is not deleted by plugin removal. Source build scripts are not run merely to inspect Git metadata; actual compilation is an explicit trust decision.

## Final local results (2026-12-08)

Toolchain: Ubuntu GCC 13.3.0, CMake 3.28.3, Linux x86_64; production CLI built in Release. Existing build directories and dependencies were reused.

| Check | Actual result | Raw evidence |
|---|---|---|
| Complete registered CLI suite | 106/106 passed, 94.68 s | `final-ctest.log` |
| Production managed-plugin command fixture | Passed, 23.66 s, including runtime-closure rejection and interrupted compiler retirement | CTest LastTest.log; `.vix/diagnostics-research/cli-release/tests/managed-plugins-arp_oznr/commands.log` |
| Complete registered Engine suite | 20/20 passed, 0.51 s | `engine-final-ctest.log` |
| Final process observation, ASan + UBSan + LeakSanitizer | Exit 0, no findings; `detect_leaks=1:halt_on_error=1`, UBSan `halt_on_error=1` | `engine-final-asan-build.log`, `engine-final-asan-run.log` |
| Final CLI/Engine builds | Passed; no compiler warning/error lines | `final-build-incremental.log`, `engine-final-suite-build.log` |
| Modified-range formatting and whitespace validation | clang-format on modified C++ ranges/new files; all three repositories pass `git diff --check` | local source state |

The sanitizer result is the focused Engine process executable, not a claim that the entire CLI ran under sanitizers. The complete CLI suite includes the existing Git-first, dependency, mutation, diagnostics, Build/Run/Dev/Test/Format/New/Init contracts. No skipped/blocked run is included as a pass. Intermediate failed fixture setup and sandbox runs remain in private evidence.

Reproduction:

```sh
cmake --build .vix/diagnostics-research/cli-release -j 6
ctest --test-dir .vix/diagnostics-research/cli-release --output-on-failure -j 2
cmake --build .vix/diagnostics-research/phase6-1-engine-release -j 4
ctest --test-dir .vix/diagnostics-research/phase6-1-engine-release --output-on-failure -j 2
c++ -std=c++20 -O1 -g1 -Wall -Wextra -Werror -pthread \
  -fsanitize=address,undefined -fno-omit-frame-pointer \
  -I modules/engine/include modules/engine/tests/ProcessObservationTests.cpp \
  modules/engine/src/Process.cpp modules/engine/src/ProcessPosix.cpp \
  -o .vix/plugin-research/engine-observation-final-asan
ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 UBSAN_OPTIONS=halt_on_error=1 \
  .vix/plugin-research/engine-observation-final-asan
```

## Production measurements

Private reproducible scripts: `production-measure.py`, `production-trace.py`. Raw samples are in `.vix/plugin-research/production-measure-8v2k5ezi/`; failed sandbox measurements are separately retained. The measured workload is the actual native Atlas executable with two transitive package nodes, built from local Git fixtures, with deliberately invalid Registry configuration. No Internet transfer performance is implied. Samples ran after compilation/tests, without custom runtime instrumentation in Vix.

| Operation | Samples | Median | Range |
|---|---:|---:|---:|
| Direct executable, `status 0` | 40 | 1.551 ms | 1.341–1.995 ms |
| Production `vix atlas status 0` | 40 | 5.353 ms | 4.676–7.154 ms |
| Local `plugin list` | 40 | 3.361 ms | 2.914–4.065 ms |
| Static `help atlas` | 40 | 3.109 ms | 2.658–4.007 ms |
| Cold local Git install, initially empty content cache | 1 | 1.843 s | single sample |
| Warm update, pinned root + exact dependency resolution/build | 3 | 1.674 s | 1.553–1.719 s |

Median observed dispatch increment is approximately 3.80 ms over direct invocation for this small executable; this includes CLI startup, record recovery/validation, artifact hashing, child supervision and retirement inspection. No universal overhead bound is claimed, especially for large executable hashing. Update deliberately creates a fresh verified build generation; it is not an incremental executable rebuild or a claimed cache hit.

Separate GNU time samples: direct peak RSS 3,532 KiB, dispatch 8,528 KiB, list 7,788 KiB; warm update 138,120 KiB, 1.06 s user CPU, 0.68 s system CPU, 1.71 s elapsed. Very short-operation CPU readings round to 0.00 s and are not evidence of zero CPU. Peak RSS includes the largest observed child, not simultaneous aggregate process-tree memory. Managed activation/generation files occupied 25,526 logical bytes and 28,672 allocated bytes after normal cleanup; shared content cache is separate.

Process/network-only strace: invocation had two successful execs (Vix and exactly its managed executable), listing one (Vix), and neither had socket/connect calls. The pinned update had 132 successful execs including Vix, Git helpers, compiler/backend and runtime-dependency inspection; zero socket/connect calls for the local file-transport fixture. Failed PATH probes are not counted as successful processes. Traced timings are excluded from the performance table. These observations establish no implicit acquisition in the exercised dispatch/list paths, not restrictions on what plugin code itself may do.

## Review outcome

The approved minimal managed lifecycle is implemented and locally exercised. Public syntax is activated; independent executable dispatch does not require the Vix C++ SDK. General native qualification remains deferred as requested. Outstanding limitations are the explicit host/runtime-closure scope, native Windows/macOS execution evidence, operating-system runtime drift, absence of hard child-memory/disk quotas, potentially blocking sinks and deferred abnormal-termination cleanup. There is no claim of arbitrary resource deployment, plugin sandboxing, Registry publication, or cross-platform qualification from Linux tests.

Final discovery review additionally corrected the no-user-directory path: absent HOME/XDG_DATA_HOME (or LOCALAPPDATA) means no managed catalog during ordinary command/help discovery, preserving the existing A0000 unrecognized-subcommand diagnostic. Management still requires a valid absolute user data directory. The first targeted rerun correctly produced the existing `unrecognized subcommand` wording; the newly added test had expected `unknown command` and was corrected to assert the exact existing diagnostic, without altering presentation. These captures remain in `final-discovery-regression.log`; the corrected rerun is `final-discovery-regression-2.log`. This discovery-only change does not invalidate the installed-catalog performance samples or shared Engine results.

Final targeted rerun: 2/2 passed, 23.64 s (managed-plugin fixture 21.96 s). No warning/error lines in the final discovery build.

Implementation revisions:

- CLI: `897fe736290b7fd39e754811b75e60b07b536799`.
- Engine: `e0b711abe29dd711f2936a339ec1effac8609beb`.
- Canonical integration commit records these gitlinks, this internal record, the preserved accepted research record and the internal command contract; parent `34ca8e84e9e4a5bce18fe5ab6d78b740c7510c07`. No push or hosted CI.
