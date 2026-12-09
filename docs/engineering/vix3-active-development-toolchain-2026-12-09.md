# Vix 3 active development Toolchain — December 9, 2026

Internal engineering record for the owner's diagnostic decision, user-local installations and the subsequent external process milestone. The production Toolchain is still partly fragmented.

## Revisions and preservation

The preceding record ended at root `24414f52bebe2ae7279fb643327c59c5e7a769d3`, CLI `4b4424b23ea51019f1e3dd2845e7de73738eb543`, Engine `120e73505a09ebb3d08c20829c196efdf0a7f635`. This record's implementation ended at root `f738bed7e04a01a6ccd4a608a2cc36559eaf649e`, CLI `0ae5b4e92058c4aafb8f02d1e1b936534fb02222`, Engine unchanged at `120e73505a09ebb3d08c20829c196efdf0a7f635`. Root implementation commits: `1a82599` and `f738bed`. CLI implementation commits: `ce9ba0a` and `0ae5b4e`. This record is a later documentation-only root commit.

The CLI submodule's preexisting untracked private `.vix/` was preserved. No HTTP/TLS source, owner Cgride repository, system installation, official documentation or website was changed. The root `compile_commands.json` hash remained `5cd26b08d237930a96998be23ea8031b5e4e4faf565b099cae4f7c2f64187c17`.

## Owner diagnostic decision and observed behavior

The owner accepted raw UBSan evidence in combined ASan+UBSan development mode. Automatic instrumentation remains enabled. For the original null-pointer store, explicit `--ubsan` exits 1 with `error[R0000]: null pointer dereference`; automatic combined instrumentation exits 1 with the genuine raw `runtime error: store to null pointer` line. The classifier does not claim R0000 without a qualified private report. The spoofed stderr regression remains intact and passed in the 111-test CLI suite. No LD_PRELOAD, callback injection, application-loading change, or stderr-based fallback was introduced. This is a development-installation acceptance, not stable-release diagnostic qualification.

## Implemented consolidation

The default external target graph route now presents compile starts from Engine task events and link starts from observed Ninja output. It derives compile target identity from the task's declared CMake object output rather than the requested target name. A verified warm graph result reports `Up to date app`, not a false `Compiled 1 dirty files` claim. The regression checks multi-target output and artifact inode, size and modification time across the warm build. Standalone direct compilation uses the common plain status style on stderr; application stdout remains separate.

The ordinary quiet external configure/build route now uses `vix::engine::process::observe` with a structured argv, inherited environment, owned process group and Engine interrupt forwarding. Its sink writes complete backend bytes to the build log and forwards observed bytes to the existing build parser. Retained memory evidence remains bounded; a complete sink log remains authoritative for diagnostics. The CLI result carries Engine's `interrupted` state so interrupted configure/build returns 130 without B0000. The five POSIX cancellation cases and 4 MiB backend-capture contract passed. Interactive progress/verbose handling still uses the legacy POSIX route; it has not been removed or described as unified. External Run/Test process paths, native generated-CMake compilation, and direct-source execution retain backend-specific responsibilities.

Actual installed transcripts (durations are observations, not benchmark claims):

```text
$ vix build app          # external, first
  Configuring project
  Compiling app
  Linking app
  Finished debug build in 0.3s
$ vix build app          # external, unchanged
  Up to date app
$ vix plain.cpp --diagnostics=off
  Compiling plain         # Toolchain status on stderr
$ vix run --diagnostics=off   # native app
Hello, world!
```

Formatting stayed independent of CMake configuration. In one deliberately unformatted external fixture, `fmt --check` correctly returned a formatting requirement; `fmt` then `fmt --check` reported one file formatted and one unchanged. No ownership policy changed.

## Activated distribution and installed evidence

The first owner-authorized user-local activation was the verified `dev-stage-83131d96` prefix. A second validated presentation milestone activated `dev-stage-1a825990`. The final active distribution is `/home/softadastra/.local/share/vix/dev-stage-f738bed7`, built as Release from implementation root `f738bed7`, CLI `0ae5b4e`, Engine `120e735`. The normal shell's first match is `/home/softadastra/.local/bin/vix`, an atomic symlink to that prefix's `bin/vix`; `readlink -f` resolves to `/home/softadastra/.local/share/vix/dev-stage-f738bed7/bin/vix`. It prints `vix 3.0.0-dev.f738bed7`; SHA-256 is `69bc2eec7a574abae02a9895c47bfb9c12dd1825557bb69ddf41c243f1bffa45`. `/usr/local/bin/vix` remains unchanged and later in PATH.

Post-activation normal `vix` passed plain and Vix Standard standalone sources, native creation/Build/warm Build/Run/Fmt, external Build/warm Build/Run/Fmt, explicit UBSan and automatic combined diagnostics, Git-first dependency consumption, and managed plugin dispatch. Native `CMakeCache.txt` selected `Vix_DIR=/home/softadastra/.local/share/vix/dev-stage-f738bed7/lib/cmake/Vix`, not the older system SDK. A full installed CMake SDK consumer linked Standard, Network, experimental HTTP/TLS/HTTPS and loaded OpenSSL 3.5.9 `libssl`/`libcrypto` from the same prefix. The relocated full SDK consumer loaded those libraries from its copied prefix containing spaces. Staged cancellation tests passed all five cases before activation. No system files or shell configuration were changed.

Recovery: atomically replace `/home/softadastra/.local/bin/vix` with a symlink to `/home/softadastra/.local/share/vix/dev-stage-1a825990/bin/vix`, whose complete matching distribution remains available. Removing the user-local symlink restores `/usr/local/bin/vix` as the first PATH match. The prior `83131d96` stage and root-owned system installation remain intact.

## Tests and measurements

After the final external process change, the complete CLI suite passed 111/111 in 82.41 s with no leak-detection or ccache overrides. The unchanged Engine suite had passed 21/21 in the preceding implementation milestone. Focused cancellation, backend-capture, external-build and presentation tests passed. The staged Git-first and plugin suites passed, then passed again via the normal active path. Linux/POSIX is the tested platform; macOS and Windows are unqualified.

An isolated external default-target no-work comparison used Release `1a825990` and `f738bed7`, equivalent fixtures, `CCACHE_DISABLE=1`, graph executor off, and nine warm repetitions per version. Wall-time medians were 19.457 ms and 27.644 ms; ranges were 18.820–21.368 ms and 18.710–113.246 ms. The latter distribution had substantial environmental variation, so this does not establish a speed regression or improvement. The work still needs repeat runs and phase profiling. The earlier A/B/C native backend results remain private prototypes, not production measurements.

## Remaining architecture and migration boundary

The current changes consolidate a real external process consumer and truthful progress, but there is no single authoritative operation model across standalone, native and external projects. Native production still translates `vix.toml` to generated CMake/Ninja. The preferred Engine-native planner has not yet been connected to actual resolved native package graphs or qualified for diamond dependencies, same-name package targets, installed/relocated SDKs, compiler matrix, cross-compilation, static link order and shared-library discovery. The interactive external process renderer, application/test process paths, and other command-specific presentation remain legacy responsibilities. No native backend migration was attempted.

Engine's dependency-aware cache improvements from the preceding milestone remain in place. `-MMD` excludes system headers; SDK and toolchain inputs beyond context identity, cross-process publication races, and concurrent source mutation need further qualification. Windows atomic replacement and process ownership require native testing. The automatic combined-sanitizer semantic report transport remains a documented limitation accepted only for development installation. Continue architectural consolidation without re-opening that gate or fabricating diagnostic evidence.
