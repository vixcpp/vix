# Vix 3 Engine execution milestone

Internal engineering record, 9 December 2026. This continues
`vix3-unified-toolchain-investigation.md`. It records a validated implementation
milestone and the limits that still prevent a unified Toolchain claim.

## Revisions and preservation

- Starting canonical `next`: `5ebcc39a83465c3ecd7ddc0d626844ddbddc68d3`.
- Starting CLI: `182a040775d362f0f9975e81012cfe26a0562286`.
- Starting Engine: `e0b711abe29dd711f2936a339ec1effac8609beb`.
- Engine implementation: `967176afab1b1e6c60947f95875199421456cbba`.
- CLI implementation: `9da3f019dbc7d530e3a699f6a9c3614771defb26`.
- Canonical implementation pointer commit: `be1011fc4ac0787edb9f9d66ebdb651e3c863ec1`.
- Follow-up CLI publication guard: `0ca3bd266f67afc7126bd2c93b8c1510a71545ca`.
- Latest canonical code pointer commit: `9d847862d37c07d4c8298a01687a1ca84f5f5dd3`.
- The private untracked CLI `.vix/` tree, canonical `compile_commands.json`,
  HTTP/TLS work, and the owner's Cgride checkout were not modified. Root SDK
  compilation used the `vix_canonical_architecture` target rather than `all`,
  because the latter has a source-tree compile database copy target.

## Implemented execution foundation

`Engine::execute` now accepts resolved `BuildTask` objects with exact executable
and argv tokens, working directories, inherited environment and task-local
overrides. It validates IDs and dependency edges, rejects cycles, schedules
ready tasks with bounded parallelism, and stops scheduling dependents after
failure. Existing Engine process observation owns POSIX process groups and
interruption; result objects retain per-task stdout and stderr evidence,
completion state, exit status, and cancellation. Live task events contain data
only; terminal wording remains a CLI responsibility. A failed or interrupted
task cannot be reported as a completed task.

The standalone direct compiler is a real consumer of `Engine::execute`.
Build, Run, and Dev source-file routes call one direct artifact builder. The
compiler receives argv tokens without shell reconstruction. Successful GCC or
Clang compilation writes a compiler `-MMD/-MF` dependency file and a temporary
binary; the successful binary, dependency file, and metadata are then
published. Missing or changed direct and transitive headers invalidate the
cache. A failed or cancelled compile does not publish its temporary binary.
The publication guard also rejects a compiler dependency file that does not
actually name the compiled source. Its focused cache, build-path and
cancellation tests passed after the full-suite run.
Direct compiler identity includes the invocation path and resolved target
file metadata. Vix Standard and compiled Domain usage retain the generated
CMake compatibility route; the direct route is qualified for simple sources.

This does **not** make all development commands use one build planner.
Native projects still use `NativeDevelopmentRuntime`; external CMake projects
still use an adapter; SDK/package resolution and presentation remain partly
separate. The new Engine task executor has no general object or artifact cache
contract. No major native backend migration was activated. CTest JSON still
lacks authoritative test-to-build-target ownership, so external Test keeps its
conservative default-target build. Automatic sanitizer policy and CLI grammar
are unchanged.

## Behavioral and regression evidence

- Engine tests: 21/21 passed, Release build, unchanged environment.
- CLI tests: 111/111 passed, Release build, unchanged environment. The first
  run exposed Build and Dev still using the old standalone compiler route;
  routing them through the shared builder resolved those failures before the
  final full run. No leak-detection override or ccache override was applied.
- Direct source tests exercised a path containing spaces, exact compiler argv,
  empty and spaced arguments, direct and transitive header changes,
  macro-dependent includes, removed headers, and recovery after a missing
  header. Cancellation returned 130 and retired the compiler/application
  child process in the tested POSIX cases. The Windows path was not qualified.
- A separate installed-prefix `build main.cpp` followed by
  `run main.cpp --diagnostics=off` retained the same artifact inode, size,
  and modification timestamp (`8936088:15960:1796824289`) in an isolated
  cache. Run executed that artifact and printed `artifact-ok`.
- An installed CLI test from a staged prefix selected its matching SDK even
  when an unrelated `/usr/local` SDK was available. Plain C++, Vix Standard,
  native New/Build/Run/Fmt, relocation, and an external CMake Build/Run/Test/Fmt
  consumer passed. A deliberately unformatted external source correctly made
  `fmt --check` fail; `fmt` then made the check pass.
- The final staged CLI also passed the installed-path Git-first workflow,
  including a diamond dependency graph, and the managed plugin command
  regression using the built plugin activation fixture.
- The standalone null-pointer program returned 1 in both explicit and
  automatic diagnostic modes. Explicit `--ubsan` emitted `R0000` at the real
  `main.cpp:5:8`. Automatic ASan+UBSan emitted raw UBSan runtime evidence.
  Parsing arbitrary application stderr as a sanitizer report falsely
  classified a spoofing fixture, so that proposed fallback was removed.
- Fmt ownership remains as previously validated: source discovery needs no
  CMake configuration, respects Git submodules and build-directory exclusions,
  and check mode is read only. No Fmt implementation changed here.

Actual staged terminal excerpts (redirected application output was retained
separately; this environment's PTY displays application newlines as CRLF):

```text
$ vix plain.cpp --diagnostics=off
  › Compiling plain
plain-ok
$ vix new app && cd app && vix build && vix build
  Created native C++ project app
  Compiling app
  Linking app
  Finished debug build in 1.08s
  Up to date
$ vix run --diagnostics=off
Hello, world!
$ vix fmt --check
  0 formatted, 1 unchanged, 0 require formatting, 0 failed
```

The external CMake output still uses a different `Compiling ... (dev)` and
checkmark presentation. One common presentation vocabulary is outstanding.

## Private A/B/C backend experiment

A and B use the prior private equivalent fixture; C now invokes this actual
Engine task executor on its 10-task compile/archive/link graph. The fixture
contains executable, static, shared and interface targets, a local Git source
dependency, public/private usage requirements, and compiler depfiles. The
resulting app printed `13`; its test executable passed. A header edit selected
seven Engine tasks. Five repetitions were run without concurrent compilation:

| Operation | A: generated CMake + Ninja | B: direct Ninja | C: Engine tasks |
| --- | ---: | ---: | ---: |
| Configure median, ms | 188.2 | n/a | n/a |
| Cold median, ms | 319.2 | 130.3 | 183.7 |
| Warm median, ms | 12.6 | 2.2 | 1.9 |
| Header rebuild median, ms | 304.5 | 129.1 | 126.4 |

Cold ranges were A 318.3–345.0, B 126.6–148.1 and C 136.9–195.5 ms.
These are private prototype timings, **not production backend speedups**.
The fixture lacks diamond and target-name collision cases, installed and
relocated SDK consumers, GCC/Clang matrix, and cross-compilation validation.
The native backend migration boundary therefore remains for owner review.

## Release measurement and installation state

The first canonical implementation was built as an optimized Release CLI and
SDK in isolated build directories. Its staged CLI was
`3.0.0-dev.be1011fc`, SHA-256
`e5a1514ff009a703fd4d1bfc235c72d5223a94abddc77630d4e4ce80ddc64213`.
The final publication-guard revision was rebuilt as
`3.0.0-dev.9d847862`, SHA-256
`64b1e54821aa10e7d95db19d6fa5c90cb275689f4f12a24e4a805f5e87a99383`.
Its matching full SDK includes Standard, Files, Process, Network,
Concurrency, experimental HTTP, TLS, HTTPS, and OpenSSL 3.5.9. The validated
pair is preserved at
`/home/softadastra/.local/share/vix/dev-stage-9d847862`.
An unrelated system OpenSSL 3.0.13 could not configure the experimental
components; the existing qualified private OpenSSL 3.5.9 installation was
read, not modified, and copied into the new stage. A relocated full-SDK
CMake consumer resolved Vix's experimental components and OpenSSL headers and
libraries exclusively from the relocated prefix. The final staged CLI passed
standalone Vix Standard, native project and external CMake smoke tests.

Nine-run Release medians from isolated consumers, in milliseconds: version
3.74; help 3.74; unchanged plain-source Run 6.94; unchanged plain-source Build
4.63; unchanged native Build 46.69; unchanged native Run 31.97; native Fmt
check 48.12; unchanged external Build 21.22; external Run 13.09; external Fmt
check 51.22. Ranges were variable (native Build 37.22–110.39; external Build
19.5–396.67), so these are workload observations rather than before/after
claims. One plain-source cold invocation was 417.48 ms; one compiler cold
invocation was 437.14 ms. These single samples are insufficient for a cold
comparison. A `strace` of an unchanged native Build showed three successful
`execve` calls: Vix, CMake, Ninja. Twenty-four additional `execve` calls were
failed PATH probes for CMake.

The normal shell still resolves `/usr/local/bin/vix`, version
`3.0.0-dev.497fdd8`, SHA-256
`b83622f6557ba8985cb8037587b4c2be861d2c076fc9d4ff4138bd3eb3c4fe3c`.
That binary and its root-owned SDK were **not replaced**. `/usr/local/bin` is
not writable by this user, and `sudo -n true` reports a required password.
A verified copy of the preceding binary is at
`/home/softadastra/.local/share/vix/recovery-497fdd8/vix`; the existing SDK
would be left untouched by a versioned-prefix install. The remaining automatic
sanitizer classification gap also needs resolution before declaring the full
supported installation scope clear of product defects. Accordingly, no normal
PATH post-install smoke test or post-install hash can be claimed.

## Remaining decisions and qualification

Resolve the automatic ASan+UBSan report transport without trusting
application-controlled stderr. Decide the native backend migration only after
the missing prototype coverage. Unify native/external/standalone operation
configuration, artifact and presentation responsibilities, and qualify
dependency acquisition and watch interruption. Establish a supported compiler
dependency-output contract beyond the tested GCC/Clang POSIX path. Re-run the
general native qualification campaign after planned Vix 3 development and
qualify Windows/macOS in their native environments. Keep the current sanitizer
defaults until a consistent development-profile policy is reviewed.

Installation requires an owner-run privileged step after the remaining product
gate is cleared. The safe approach is to copy the validated staged pair to a
new versioned `/usr/local/vix-dev-<revision>` prefix, verify its executable
and package, then atomically replace `/usr/local/bin/vix` with a symlink to
that prefix. Recovery replaces the symlink with the preserved previous binary;
the old `/usr/local` SDK is left in place. Do not copy only the CLI executable.

The precise privileged operation, **only after the diagnostic gate is cleared**,
is:

```sh
test ! -e /usr/local/vix-dev-9d847862
sudo install -d -m 0755 /usr/local/vix-dev-9d847862
sudo cp -a /home/softadastra/.local/share/vix/dev-stage-9d847862/. /usr/local/vix-dev-9d847862/
sudo chown -R root:root /usr/local/vix-dev-9d847862
sha256sum /usr/local/vix-dev-9d847862/bin/vix
sudo ln -s /usr/local/vix-dev-9d847862/bin/vix /usr/local/bin/vix.next-9d847862
sudo mv -Tf /usr/local/bin/vix.next-9d847862 /usr/local/bin/vix
```

The expected digest before switching is
`64b1e54821aa10e7d95db19d6fa5c90cb275689f4f12a24e4a805f5e87a99383`.
The `test` and digest require review; do not continue if either differs.
If post-install smoke testing fails, restore atomically with:

```sh
sudo install -m 0755 /home/softadastra/.local/share/vix/recovery-497fdd8/vix /usr/local/bin/vix.restore-497fdd8
sudo mv -Tf /usr/local/bin/vix.restore-497fdd8 /usr/local/bin/vix
```
