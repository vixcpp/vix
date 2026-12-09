# Vix 3 common build and installation gate — December 9, 2026

Internal engineering record. This records a validated incremental milestone, not a completed unified Toolchain or a production native Engine backend.

## Revisions and preservation

Starting root `71467e62479545efe2133c220a87082c18d02b63`, CLI `0ca3bd266f67afc7126bd2c93b8c1510a71545ca`, Engine `967176afab1b1e6c60947f95875199421456cbba`. Implementation root `83131d968a5adcf89b3804b12585b843b33b2f0f`, CLI `4b4424b23ea51019f1e3dd2845e7de73738eb543`, Engine `120e73505a09ebb3d08c20829c196efdf0a7f635`. Root implementation commits are `c1c218c`, `dd7a171`, `83131d9`; Engine commits are `73963fa`, `120e735`; CLI commit is `4b4424b`. This record is a later documentation-only root commit.

The preexisting untracked CLI `.vix/` directory was preserved. Canonical `compile_commands.json` SHA-256 remained `5cd26b08d237930a96998be23ea8031b5e4e4faf565b099cae4f7c2f64187c17`. No HTTP/TLS source was changed. No owner Cgride repository or `/usr/local` file was changed.

## Actual implementation

Engine `BuildGraphExecutor` now submits dirty compile batches to the existing `Engine::execute` scheduler rather than its own compile scheduler. An internal task callback lets Engine own task ordering and cancellation while an Engine build graph owns cache-specific execution. Task failures with zero exit status do not publish cache entries; cache hits do not emit a compile-start event.

Engine graph cache validates the compiler depfile's expected target and source and hashes depfile-only transitive headers. Missing or malformed dependency evidence disables caching. Changes to declared inputs during compilation reject publication. Object and manifest files are staged beside their destination and renamed on successful publication on POSIX; reads validate manifest key, expected paths, size and declared depfile existence. Tests covered transitive header edits, malformed depfiles, concurrent publication and source mutation during compile. This is a useful common cache facility, but `-MMD` excludes system headers and SDK/toolchain invalidation beyond context identity is not fully qualified. Windows replacement and cross-process locking are unqualified.

The external Ninja route now presents observed compile and link target events, including multiple link targets, instead of an advance generic compile claim. It reports the exact Ninja no-work result or a validated target artifact cache hit as `Up to date`. Fresh configure is shown explicitly. A multi-target installed fixture produced:

```text
  Configuring project
  Compiling math
  Linking libmath.a
  Compiling app
  Linking app
  Finished debug build in 0.4s
  Up to date app
42
```

Native installed fixture produced `Compiling app`, `Linking app`, `Finished debug build in 1.05s`, then `Up to date`. A cached standalone application printed only its own output. The styles and operation models still differ; the CLI remains fragmented. External build still has a POSIX live-process implementation separate from Engine observation, and native production projects still generate CMake. No new native backend was activated. The earlier private A/B/C prototype remains experimental; this milestone did not extend it to diamond, target collision, installed SDK, Clang/GCC or cross-compilation qualification. There is no defensible production migration claim yet.

## Automatic sanitizer gate

The owner's null-pointer program was reproduced using the isolated installed CLI. Explicit `--ubsan` exits 1 and reports `error[R0000]: null pointer dereference`. Automatic ASan+UBSan and explicit combined instrumentation exit 1 with a genuine raw UBSan `runtime error: store to null pointer` line but no private sanitizer report, so the semantic classifier does not assign R0000. Native automatic Run reproduces the same transport behavior. ASan-only handles an address failure through its own report path.

The direct GCC 13.3 experiment shows UBSan `log_path` creates a report with UBSan-only instrumentation, while combined address/undefined instrumentation prints the UBSan event to stderr without that report. A private `__ubsan_on_report` callback / preload experiment recovered kind and source location under combined instrumentation, but it changes application loading, depends on compiler/runtime behavior, and remains in the application process trust boundary. It has not been integrated or qualified. Treating arbitrary stderr as sanitizer evidence would regress the spoofing case. The full `vix_cli_run_sanitized_output` test passed; no fallback classifier was added. The product gate remains open. Automatic sanitizer defaults and coverage were unchanged.

## Staged product and installation status

Release SDK and CLI from implementation root `83131d96` are staged at `/home/softadastra/.local/share/vix/dev-stage-83131d96`. The staged CLI reports `vix 3.0.0-dev.83131d96`, SHA-256 `349d2bc2492207c91551c10849b96f40b145f2a5964012facb46ece9a04cd317`. The matching root SDK includes Standard, Network, experimental HTTP/TLS/HTTPS and a private OpenSSL 3.5.9 runtime. A CMake consumer used the installed SDK targets and resolved `libssl.so.3` and `libcrypto.so.3` inside that prefix; the same consumer passed after relocation to a path containing spaces. The staged CLI ran standalone Vix Standard, native Build/Run/Fmt, and external Build/Run; Git-first dependency and managed plugin regressions passed against this staged executable. No canonical checkout path appeared in installed Vix CMake package files.

The stage is **not activated** because the automatic sanitizer product gate remains unresolved. Normal `type -a vix` and `command -v vix` still resolve `/usr/local/bin/vix`, version `3.0.0-dev.497fdd8`, SHA-256 `b83622f6557ba8985cb8037587b4c2be861d2c076fc9d4ff4138bd3eb3c4fe3c`. Its matching recovery binary is at `/home/softadastra/.local/share/vix/recovery-497fdd8/vix` with the same hash. `/usr/local` is root-owned and passwordless sudo is unavailable. A clean, earlier PATH slot `/home/softadastra/.local/bin/vix` is available for a reversible user-local activation after the product gate is resolved or the owner accepts the documented limitation. No sudo password was requested. The prior `dev-stage-9d847862` and `dev-stage-dd7a1711` remain preserved.

## Regression and measurement evidence

Final source-tree Engine suite: 21/21; final source-tree CLI suite: 111/111, no leak-detection or ccache overrides. Focused external presentation contracts: 4/4. Staged Git-first and managed-plugin workflows passed. Installed SDK standalone/native/external/relocated consumers passed. Cancellation fixture previously passed five POSIX cases against the preceding stage; this CLI revision changed presentation only, and the full CLI cancellation test passed. Windows and macOS remain untested.

Matched Release comparison of earlier `9d847862` stage and the Engine `dd7a1711` stage, nine isolated warm repetitions with ccache disabled: plain source Build median 3.874 vs 3.302 ms; native warm Build 19.207 vs 18.430 ms; external warm Build 18.888 vs 18.047 ms. Native ranges overlapped broadly (18.17–69.52 vs 18.17–71.10 ms). Cold samples were single runs and are not speedup evidence. A warm native sample executed Vix, CMake and Ninja; the current production backend still incurs backend startup. No new controlled A/B/C backend performance claim is made for `83131d96`.

## Remaining work and decisions

The native project model, external CMake adapter and direct source route still lack one authoritative operation request/result, configuration and artifact policy. External POSIX live build and runtime process paths still need consolidation with Engine process ownership. The native Engine planner needs actual resolved project-model inputs and equivalence coverage before any migration. SDK/system-header invalidation, cancellation across dependency acquisition and every phase, and cross-platform process behavior need qualification. Formatting ownership was preserved; no new Fmt work was done.

Owner decision needed: whether to keep local activation gated until a qualified combined-sanitizer report channel is implemented, or accept the documented raw-evidence limitation for this development installation. A semantic classification must not be fabricated. After that decision, activate the verified stage atomically through a user-local symlink or a privileged full CLI+SDK install; verify `type -a`, resolved executable hash/version, SDK, diagnostics and consumer workflows. The reversible user-local recovery is removal of the new `~/.local/bin/vix` symlink, which restores `/usr/local/bin/vix` as first match. Do not replace only the system CLI binary.
