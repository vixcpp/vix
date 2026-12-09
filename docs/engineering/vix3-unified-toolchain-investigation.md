# Vix 3 unified Toolchain investigation

Internal engineering record, 9 December 2026. This record extends
`vix3-native-toolchain-investigation.md`. It describes implemented behavior and
remaining architectural work separately. The requested one Engine architecture
has **not** yet been achieved.

## Revisions and provenance

- Starting canonical `next`: `7c7b44788a02ebdd5a3bfaccba5a1ac4581d22d8`.
- Starting CLI: `2e19eba288cdc8c4dbd4f2f2510f8b5ef0c8b51a`.
- Engine: `e0b711abe29dd711f2936a339ec1effac8609beb` (unchanged).
- CLI commits: `c290992` (Fmt discovery), `93ee868` (external Run target),
  `4d9e794` (test cancellation), `e2652cc` (Vix 3 version), `fd6a844`
  (sanitizer titles), `2387f5c` (structured standalone CMake configure),
  `182a040` (structured standalone CMake build).
- Canonical implementation commit before this record: `a5b836f` (CLI pointer
  and umbrella version). The record commit advances the CLI pointer to `182a040`.
- `/usr/local/bin/vix` reports `3.0.0-dev.497fdd8`; its SHA-256 is
  `b83622f6557ba8985cb8037587b4c2be861d2c076fc9d4ff4138bd3eb3c4fe3c`.
  The isolated baseline copy `/tmp/vix-toolchain-sdk/bin/vix-baseline` has the
  same digest. The owner's installation was not modified.
- The current standalone CLI build initially reported a historical
  `v1.78.0-...` Git describe tag. Current standalone builds use
  `3.0.0-dev.<CLI revision>`; umbrella builds use
  `3.0.0-dev.<canonical revision>`. Explicit distribution overrides remain.

The Cgride checkout was inspected read only. Its pre-existing modification to
`tests/umbrella_header_test.cpp` and Vix's private `.vix/` artifacts were
preserved. No hosted CI, release, push, or second checkout was used.

## Human-reported external project behavior

Cgride has a root CMake project, no `vix.toml`, existing `build-debug`,
`build-ninja`, `build-dev`, and Vix-owned `.vix/build` contexts. The two existing
Vix build logs show 159 and 106 Ninja actions, including test executables. The
159-action log ends with `ninja: build stopped: interrupted by user.` The
old external Run route invokes Build with `--quiet` and no target, so it starts
CMake's default `all` build silently before selecting a runnable artifact.
This accounts for the observed silent interval; it was not application output
or a wait for user input. Cgride itself was never built by this investigation.

An isolated external fixture with one working executable and a broken unrelated
static library reproduced the behavior: the installed baseline Run failed on
the unrelated source. Current Run configures, selects the unique executable,
builds only its dependency closure, and executes it; default Build still fails
on the broken library as expected. An ambiguous two-executable fixture now
reports both available runnable choices before building. The external Test
adapter still builds CMake's default target set because CTest JSON does not
provide an authoritative test-to-target identity. It must not guess one.

The reported `vix test` interruption was reproduced in an isolated CMake
fixture: before correction, exit 130 also printed `error[B0000]: Build failed`
and Ninja's interruption line. Current Test passes its cancellation flag into
the embedded Build call; interruption during configure, build, and CTest exits
130 without a compiler-failure diagnostic. POSIX terminal process groups were
used in the tests. This does not yet prove unified child ownership for every
CLI route or every platform.

## Formatting ownership

The baseline automatic Fmt required a usable CMake File API reply. Existing
`CMakeCache.txt` and `compile_commands.json` were insufficient. It also rejected
nested targets even when a reply existed. Current Fmt discovers owned C++ files
from the source tree without configuring CMake; existing File API metadata
identifies generated sources to exclude. It includes newly created nested
sources and excludes `.vix`, build directories, vendored directories, nested
Git repositories, submodules, and symlinks according to the existing safety
policy. `--check` remains read only.

Cgride's `examples` and `modules/*` are Git submodules. Its three root-owned
C++ files are the only files selected by both `fmt` and `fmt .` under the
current ownership policy. The reported count of three was therefore correct;
the automatic metadata prerequisite was the defect. The current read-only
`fmt --check --verbose` selected those exact three files.

The filesystem fallback cannot identify a generated source written directly
into a source root without metadata. Build-tree generated files are excluded;
configured File API generated-source markers are also honored. This boundary
needs a stronger ownership contract before source-root generation can be
classified reliably.

The first full CTest pass exposed a stale argument-diagnostic assertion from
before direct `.cpp` execution. It expected an unrecognized command for a
missing `unavailable.cpp`. The test now expects the source-path diagnostic;
the focused assertion passes.

## Architecture after these changes

The authoritative low-level process observation API is in Engine, and native
development uses it for configure/build/test. The CLI still contains legacy
external CMake Build execution, a separate native runtime, direct standalone
compilation, and a generated-CMake standalone fallback. `Engine::execute` still
returns Unsupported. This is **not** a unified build engine. No facade or
parallel replacement engine was introduced here.

External Run now asks the existing Build pipeline to select the runnable target
after configuration and before execution. Its artifact is resolved from the
configured CMake snapshot. Native Build/Run/Dev/Test reuse their existing
native runtime and compatible diagnostic contexts as established in the
previous record. Standalone direct source execution and `vix run <source>`
continue to share their existing path. The direct helper still constructs a
shell command string and uses source/header fingerprints rather than compiler
depfiles as the authoritative invalidation source. The generated-CMake
compatibility path remains necessary for SDK and Domain cases not proven on
the direct route.

Standalone generated-CMake **configuration and build** now run through Engine's
structured process observer with a working directory and argv vector. Output
is retained in `configure.log` and `build.log`; a successful CMake warning or
ANSI bytes no longer enter application stdout. The build path retains its
complete backend log through an observer sink. A real installed SDK consumer
and a fixture with a deliberate CMake developer warning verified the stream
boundary. The direct standalone compile helper still uses a shell command.

The owner-requested replacement backend decision remains open. A private
A/B prototype under `/tmp/vix-native-backend-prototype.py` built the same
two-executable graph with a static library, shared library, interface usage
requirement, and a locally committed Git dependency. Both backends produced
the expected program and test results. Both performed seven actions after a
dependency header changed and reported no work on an unchanged build. B used
compiler depfiles and four-way Ninja execution. Across five independent
fixtures, A's median CMake configure/cold/warm/header times were
522.6/708.2/33.0/683.2 ms; B's cold/warm/header times were
332.8/7.7/311.9 ms. The small graph, separate invocation overhead, differing
generated flags, and local Git package path limit any performance conclusion.
The prototype did not prove package-scoped collision handling, installed SDK
integration, cross compilation, arbitrary public/private requirements,
compiler/linker diversity, or Engine option C. It is experimental evidence,
not a migration candidate. Generated CMake/Ninja therefore remains the native
execution backend. External CMake support remains intact.

## Installed workflows and diagnostics

The CLI Release build was installed into `/tmp/vix-unified-sdk` and copied to
`/tmp/vix unified relocated sdk`. Those CLI-only prefixes contain `vix` and
module libraries but no umbrella `Vix` CMake package; their standalone
`vix/Print.hpp` success may have selected another installed SDK. They are not
yet valid proof of isolated umbrella SDK relocation. A separate current-source
umbrella SDK was then built and installed into `/tmp/vix-unified-full-sdk`, with
a relocated copy at `/tmp/vix unified full relocated sdk`. With `VIX_ROOT`
pointing at each prefix, a real `vix/Print.hpp` consumer compiled and ran from
a path with spaces. Each generated CMake cache recorded `Vix_DIR` inside the
selected prefix, despite the unrelated system SDK. Its stdout was exactly the
application's line after the structured configure correction.

With a writable isolated `HOME`, normal and relocated prefixes both completed:
`--version`, `--help`, direct and explicit Run of a plain source, standalone
Build, Vix Standard source with diagnostics off, `new`, native Build twice,
native Run, native Test, and native `fmt --check`. Paths included spaces. The
first run without an isolated HOME failed because this sandbox cannot write to
the inherited home directory; this was a test-environment fault. The first
plain Run with automatic instrumentation also hit the previously recorded
LeakSanitizer ptrace limitation; diagnostics-off runs passed. Production leak
detection was not disabled.
For one installed native project, a second diagnostics-off Run left the
uninstrumented executable's modification time and SHA-256 unchanged while
executing it successfully. Its context was `diagnostic_mode = "none"`; Test
created a separate `address-undefined` context, consistent with the retained
automatic diagnostic policy. This verifies reuse for that configuration,
not across incompatible diagnostic modes.

Actual current installed transcripts, `NO_COLOR=1`, from the full SDK prefix:

```text
$ vix --version
vix 3.0.0-dev.182a0407
$ vix build
  Compiling app
  Linking app
  Finished debug build in 1.24s
$ vix build
  Up to date
$ vix run --diagnostics=off
Hello, world!
$ vix main.cpp --diagnostics=off
plain
$ vix fmt --check
  0 formatted, 1 unchanged, 0 require formatting, 0 failed
```

An installed Git dependency workflow passed, including diamond dependencies,
build, Run, update, and expected error cases. The installed managed plugin
install/dispatch regression also passed outside the sandbox. The external
CMake target/context regression passed against the installed binary.

Real `vix/Print.hpp` null-pointer execution with explicit `--ubsan` now renders
`error[R0000]: null pointer dereference` with the compiler-reported location.
An ASan heap-buffer-overflow title is also normalized when a corroborated
sanitizer report is available. No new diagnostic identity was assigned. The
automatic null-pointer path still emitted raw UBSan evidence in one real test;
its report-collection and mode-resolution route needs further investigation.

## Controlled Release measurements

Current CLI Release binary, GNU C++ 13.3.0, Ninja, `CCACHE_DISABLE=1`,
`NO_COLOR=1`, isolated writable HOME and XDG cache, five independent cold
fixtures with one warm repetition each. Wall and total child CPU times were
measured with Python `perf_counter` and `RUSAGE_CHILDREN`. These are small local
measurements, not a before/after performance claim.

| Operation | n | Median wall | Range wall | Median child CPU |
|---|---:|---:|---:|---:|
| Version | 10 | 4.3 ms | 4.1–5.1 ms | 3.4 ms |
| Help | 10 | 4.5 ms | 4.1–5.4 ms | 3.6 ms |
| Plain standalone Run, cold, diagnostics off | 5 | 81.9 ms | 73.0–86.1 ms | 81.1 ms |
| Plain standalone Run, warm, diagnostics off | 5 | 19.2 ms | 17.8–22.6 ms | 18.1 ms |
| Minimal native Build, cold | 5 | 1056.0 ms | 1039.6–1196.4 ms | 1056.0 ms |
| Minimal native Build, warm | 5 | 23.7 ms | 21.8–73.6 ms | 22.7 ms |
| Minimal external CMake Build, cold | 5 | 248.2 ms | 238.8–285.7 ms | 235.8 ms |
| Minimal external CMake Build, warm | 5 | 20.5 ms | 17.8–20.8 ms | 19.6 ms |
| External CMake Fmt check | 5 | 48.2 ms | 44.2–48.5 ms | 47.6 ms |

The fixtures and benchmark script are private under `/tmp`. Peak memory,
filesystem work, subprocess count, compiler/SDK changes, Git consumers, and
matched pre-change timings were not measured in this pass. The owner-provided
times remain human observations from a different executable.

## Tests and remaining work

Focused tests passed: 12 formatting cases, external CMake build-state/target
script, three real process-group cancellation cases, one CMake warning stream
case, and diagnostic foundation tests. The initially invoked full CTest suite
was invalid as a complete run because most registered test executables had not
been built. After building all 605 local test actions, a complete run reported
96/110 passing. Its 14 failures included known LeakSanitizer/ptrace behavior,
sandbox-denied loopback sockets, sandboxed Git blob acquisition, and ccache
read-only errors; one stale direct-source argument assertion was corrected
after that run. After the latest code changes, the sandboxed run passed 98/111;
its remaining failures were ptrace LeakSanitizer, read-only ccache, denied
loopback sockets, and blocked Git fixture acquisition. A complete run outside
the sandbox with `LSAN_OPTIONS=detect_leaks=0` and `CCACHE_DISABLE=1` passed
111/111 in 111.33 s. After the final standalone build process migration, the
same complete suite passed 111/111 in 85.96 s. These runs did **not** exercise
leak detection and do not establish a green unmodified
production-instrumentation suite. The installed Git and plugin checks were
repeated against final CLI revision `182a040` with `/usr/bin/python3` 3.12
outside the sandbox; both passed.

The root SDK build's existing `copy-compile-commands` target wrote
`compile_commands.json` at the canonical root. Git status did not show a tracked
change, but a previously ignored private copy could have been replaced. Its
prior contents were not captured, so no restoration was attempted.

Still required for the requested one Toolchain outcome: one authoritative
operation/configuration/result model; connection of Engine planning/execution;
removal of duplicate external/native/standalone process and cache decisions;
full cancellation and child ownership; quiet cached Run with truthful activity
for long operations; Test target closure where CMake exposes reliable ownership;
terminal presentation unification; compiler depfiles for direct sources;
semantic diagnostics on all paths; full equivalent A/B/C native backend prototypes;
matched before/after profiling; a non-ptrace native qualification environment.

Owner review is required before a native backend migration, a change to
automatic sanitizer policy, or an ambiguous grouped forwarding grammar.
General native qualification remains deferred until the remaining Vix 3 work
is complete.
