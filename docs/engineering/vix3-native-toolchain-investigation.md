# Vix 3 native Toolchain investigation

Internal engineering record, 2026-12-09. This records tested behavior and the remaining decisions. The general native qualification campaign remains deferred.

## Revisions and isolation

| Item | At start | Implementation result |
|---|---|---|
| Canonical `next` | `497fdd8ef341f9aec3bb8775bc96fa6429b48927` | `5f4f18ccf67bfbe1014ac8af41902afb97a62dab` for implementation, before this record-only commit |
| CLI submodule | `cdaa8978dce9bc7a0ffa41af99d24e2c22132fc6` | `2e19eba` |
| Engine submodule | `e0b711abe29dd711f2936a339ec1effac8609beb` | unchanged |

The starting CLI worktree already had edits to `CLI.cpp`, Build, Run, Dev and contract tests, plus a private `.vix/` directory. The implementation integrated the CLI edits and left `.vix/` untracked. HTTP/TLS files and the owner's `/usr/local` installation were not edited. All development builds used `/tmp/vix-toolchain-*`.

The owner's installed binary at `/usr/local/bin/vix` reported `3.0.0-dev.497fdd8`; its SHA-256 was `b83622f6557ba8985cb8037587b4c2be861d2c076fc9d4ff4138bd3eb3c4fe3c` and its observed file timestamp was 2026-12-09 12:53:39 +03:00. The banner establishes its embedded root revision string, not its exact CLI submodule commit. Its hash differed from existing checkout CLI binaries. A copy was used as the isolated baseline executable. The rebuilt standalone CLI reports its own submodule-derived identity (`vix v1.78.0-290-gcdaa897`); a distribution build should supply the Vix 3 umbrella version via `VIX_CLI_VERSION`.

## Reproduction and cause

An isolated Release SDK was installed from current source into `/tmp/vix-toolchain-sdk` using CMake 3.28.3, Ninja 1.11.1 and GCC 13.3.0. It exports `vix::vix_standard`, not `vix::vix`. Running a copied baseline binary against that SDK and a source using `<vix/Print.hpp>` reproduced `No umbrella Vix target found (vix::vix or Vix::vix)`. The generated script CMake file required a historical umbrella target even after `find_package(Vix CONFIG REQUIRED)` found the current package. The CMake cache confirmed `Vix_DIR=/tmp/vix-toolchain-sdk/lib/cmake/Vix`, so this was not a missing SDK or accidental checkout fallback.

The generated CMake fallback now prefers `vix::vix_standard`, retaining historical umbrella targets for compatible older packages. The same source then printed `Hello, world!` through the isolated SDK. A relocated copy at `/tmp/vix relocated sdk` also ran it, and its cache recorded the relocated `Vix_DIR`. A plain source used the existing direct compiler route. A Vix Standard source still uses generated CMake because the direct route's dependency and SDK linking rules are not yet sufficient to replace that fallback safely.

The exact two context IDs reported by the owner were reproduced in an isolated native project: `567d3226339573849d9049e5e4be2f83` for development with `diagnostic_mode = "none"`, and `1cb4053554461e4ed3428f9cda36e0c3` for development with `diagnostic_mode = "address-undefined"`. Their compiler path, family, version, target, platform and Ninja generator matched. `NativeBuildState::context_id` includes configuration, platform, compiler executable identity, generator and sanitizer mode. The distinct contexts are the expected result of Build's uninstrumented default and Run's ASan+UBSan default. `vix run --diagnostics=off` reused the uninstrumented Build artifact: its size and modification timestamp stayed `57944` bytes and `1796813089` before and after Run. Automatic diagnostics built a separate 295440-byte artifact. The default policy was preserved.

## Implemented CLI and presentation work

CLI commits: `2a04d3a` (SDK target and `-w`), `bb3965f` (version, `-o`, `-p`), `113285e` (direct `.cpp` routing and precise `-c`, `-l`, `-m`, `-r` aliases), `e43720f` (verified Build presentation and redirected color handling), and `2e19eba` (compiler invocation identity). The canonical pointer was advanced locally; no push or hosted CI was triggered.

`vix main.cpp` now inserts the source into the existing `run` command arguments. Built-in commands remain authoritative, and unknown commands still reach managed plugin dispatch. Only `.cpp` paths enter the direct form; directories and arbitrary binary paths do not. `vix run`, `vix run app`, `vix run main.cpp` and `vix build main.cpp` remain available. `--` remains the application argument boundary. `-v` remains global version; package `--version` stays command specific.

Activated short options are `-h`, `-v`, `-q`, `-d`, `-r`, `-j`, `-c`, `-l`, `-m`, `-o`, `-p` and `-w` in their compatible command scopes. The backend channels currently forward exactly one argv token per `-c`/`--compiler-arg`, `-l`/`--linker-arg` or `-m`/`--cmake` occurrence. Their `=value` forms are exact alternatives. `-m` is restricted to external CMake projects; compiler and linker arguments are restricted to one source. Terminal `--ctest` and opaque plugin argv remain separate. Grouped `-c -Wall -Wextra` and analogous forms were **not** activated: without a count or delimiter, a following `-l`, `-o` or `--help` can be either backend data or a Vix option. Two reviewable options are repeated single-argument flags (`-c=-Wall -c=-Wextra`) or a length-prefixed group (`-c 2 -Wall -Wextra`). A sentinel-ended group would require an escape rule for a literal sentinel. The owner must select the public grouped grammar before implementation.

Native Build now parses actual successful Ninja progress lines with the existing `BuildOutputParser`, emits target names only from observed compile/link events, and says `Up to date` only on the explicit `ninja: no work to do.` line. Unknown output and compiler warnings remain available, and verbose mode shows raw backend output. The elapsed time uses `steady_clock` around the native build operation. Captured output from the isolated install:

```text
  Compiling hello
  Linking hello
  Finished debug build in 1.14s
```

```text
  Up to date
```

The Style helpers now omit ANSI color on redirected output and with `NO_COLOR`. The global help and successful native Build checks passed. Other direct ANSI constant uses throughout the CLI need a separate audit before claiming complete terminal consistency. Version output is one line, `vix <build identity>`.

Compiler selection was checked with GCC and Clang++ in the same isolated native project: Clang++ created a third build context and compiled separately. The audit then found that `clang` and `clang++` symlinks can resolve to the same binary, while compiler behavior can depend on the invoked filename. `NativeDevelopmentRuntime` had canonicalized the symlink target in its context identity, which could reuse a context configured for the other driver name. It now records the absolute invoked path while still checking the executable's stat and version. A regression with two symlinked compiler invocation paths confirmed two contexts and two compilations. This preserves compiler selection when `CXX` changes; `CC` remains relevant only where the selected backend configures C sources.

## Current build ownership and architecture decision

Native Build, Run, Dev and Test all call `NativeDevelopmentRuntime` preparation and build functions. That runtime discovers and parses `vix.toml`, resolves locked packages, generates a package-scoped CMake graph, selects a context, validates generated input and snapshot caches, configures CMake when needed, observes target/artifact metadata through CMake File API, then invokes `cmake --build`. Run executes the selected artifact; Dev wraps build and execute with watching; Test builds and invokes selected CTest registrations. Equivalent native diagnostic modes share a context and artifact. External CMake projects use a separate BuildCommand/CMake adapter route. Single-source compilation has a distinct direct helper for plain sources and a generated CMake fallback for SDK/compiled dependencies. SDK probing, compiler selection and incremental validation are therefore not genuinely unified across all project kinds.

The Engine contains build graph, task, cache and process abstractions, but `Engine::execute` currently returns `Unsupported`; the native runtime does not execute its graph through that method. The direct source helper builds a command string and scans headers itself; it does not use compiler-generated depfiles as the authoritative dependency source. Promoting it to all SDK/Domain consumers would risk incorrect linking and invalidation. No second engine was added.

Architecture A (`vix.toml` -> Vix model -> generated CMake -> Ninja) remains the working implementation. Architecture B (Vix plan -> Ninja) could remove CMake configuration and File API cost while keeping Ninja's depfile and parallel scheduling strengths, but needs proven translation of target visibility, transitive package usage, package-scoped identities, shared/static/interface libraries, compiler differences, cross builds and CMake-config SDK consumers. Architecture C (Vix plan -> Engine -> compiler) additionally needs a completed scheduler, depfile invalidation, linker command model and artifact resolver. The simple direct source route is not an equivalent native-project prototype. **No major backend migration is approved or demonstrated.** Vix should continue to own the manifest, dependency graph, context and artifact decisions; CMake remains valid for external CMake projects, and Ninja remains a valid executor. An equivalent private multi-target and Git-dependency prototype of B and C is required before replacing A.

## Installed workflows, diagnostics and streams

The isolated CLI executed `--version`, `--help`, direct `main.cpp`, `run main.cpp`, `build main.cpp -o ...`, `new hello` under a parent path with spaces, native `build`, `run --diagnostics=off`, `test`, `fmt --check`, and `plugin list`. The native template had no registered tests, so `vix test` exited 0 without a test run. `fmt --check` reported one unchanged file. The relocated SDK's Vix Standard consumer passed. The actual installed-command managed plugin regression also passed: it built a plugin with transitive local Git package dependencies, activated and updated it, and verified opaque argv, binary stdin/stdout/stderr, exit codes and rejection of unsafe activation. Its first sandboxed run failed at Git blob batch access; the focused Git content test also failed inside the sandbox and passed outside it. The installed plugin regression passed outside the sandbox without a product code change.

Real single-source programs gave semantic diagnostics for missing header `C0001`, syntax `C0000/C0002`, type conversion `C0003`, template overload `C0004`, and undefined symbol `L0001`. Invalid command arguments gave `A0000`. An invalid native manifest failed with `B0000` and a TOML parser note. A TSan race produced `R0003` with a source and conflicting access. The owner's null pointer source reached execution after the SDK fix and UBSan reported a null store at the real source line; an ASan heap overflow also produced real sanitizer evidence. Those two reports remained mostly raw sanitizer text, so semantic runtime presentation is still incomplete. Ordinary source exit status 19 was preserved. A binary stream probe passed bytes `41 00 42 ff` through stdin and stdout unchanged, inherited an environment variable and an application argument, kept application stderr, and returned exit status 17. Pipes/redirection are supported by this observed process path; background execution and Ctrl+C were not separately qualified. `--env` and `--cwd` remain useful process-local overrides with semantics beyond shell inheritance.

The copied baseline's umbrella failure exposed CMake source locations and a legacy umbrella message. The current null-pointer path did not reproduce that configure failure. ANSI escaping in all interpreted backend evidence still needs focused validation; preserving raw application bytes takes precedence over indiscriminate stripping. SDK-missing and AddressSanitizer/UBSan semantic classifier coverage remain open. TSan race classification was observed. No new diagnostic identity was assigned.

## Test and performance evidence

The Release CLI was built in `/tmp/vix-toolchain-cli-release`; the SDK in `/tmp/vix-toolchain-sdk-build`. Focused Global, direct execution, Run core, Build core, Build diagnostic parity, advanced options (with leak detection disabled in the test environment), and Tests command contracts passed. The complete CLI contract script was run once. It initially reported six failures: an outdated direct-source coverage gate (corrected and passed), three LeakSanitizer failures in this ptrace environment, the advanced Run test (passed with `ASAN_OPTIONS=detect_leaks=0`), and a native CTest output assertion (isolated from sanitizer instrumentation and passed). The native Test runtime explicitly sets `ASAN_OPTIONS=detect_leaks=1`, so this ptrace environment still prevents its default instrumented CTest check. Sanitizer defaults were not weakened in product code.

The compiler-invocation regression and native clean-state regression both passed after the presentation change. Preliminary `hyperfine -N` warm measurements used the copied installed baseline and a rebuilt Release CLI, not matched binaries from known identical source revisions. Startup `--version` had 25 runs each: medians 2.90 ms and 2.91 ms, population standard deviations about 0.67 and 0.70 ms. Warm native Build had 12 runs each in two campaigns: baseline/current medians 55.72/26.30 ms, then 28.49/44.16 ms; variation was high and the direction reversed. Warm plain-source Run had 15 runs each: baseline/current medians 45.85/99.19 ms, also with differing binary provenance and notable variation. These numbers do **not** support a speedup or regression claim. Cold build, equivalent direct-compiler, SDK-version-change, header-change, multi-target, Git-dependency and peak-resource comparisons remain unmeasured. The owner's 1.58–1.82 s cold and 23–81 ms warm observations remain human measurements, not controlled benchmarks. Profiling is required before optimization.

## Remaining owner decisions and qualification

1. Select a grouped backend-argv grammar, or keep repeated precise flags. Do not infer argument ownership heuristically.
2. Review whether to unify development diagnostic defaults across Build/Run/Dev/Test. Retain today's automatic sanitizer policy until approved; its distinct artifacts are intentional.
3. Authorize any native backend migration only after equivalent private prototypes prove multiple target kinds, public/private transitive requirements, package identities, cross-compiler behavior, SDK consumers, depfile correctness and measured cost.
4. Decide how Vix Standard and supported Domain linking should enter a direct source plan without guessing arbitrary libraries from source text. A common toolchain/SDK resolver and compiler depfile model should precede activation.

Native qualification after planned Vix 3 development must cover the full installed matrix on Linux, macOS and Windows where supported; CMake and Ninja parity; real SDK relocation and conflicting SDK selection; Git package consumers; managed plugin dispatch; all diagnostic classes; process signals and streams; performance under controlled cold/warm conditions; and regression suites without this ptrace LeakSanitizer restriction.
