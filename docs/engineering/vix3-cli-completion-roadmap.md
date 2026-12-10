# Vix 3 CLI completion roadmap

Internal engineering record. This is the authoritative work queue for CLI and native Toolchain completion. Existing dated engineering reports are evidence, not competing plans. Update this file after each validated milestone. A behavior can be **Implemented** before it is **Validated** for its intended scope; **Completed** requires the acceptance criteria, installation gate, and owner decisions to be settled.

## Baseline — 2026-12-10

Starting revisions: root `2488ed4deb18d000c51aa147a2f4f38f307b1d98`, CLI `58850bbd50824ed74f93d04a02948782960dc567`, Engine `c74f0272bdd6233e6e298a6b44df82b64d238e4f`. Branch `next`; CLI is a detached submodule. The preexisting untracked `modules/cli/.vix/` is owner data and must be preserved. Active command resolves to `/home/softadastra/.local/bin/vix`, version `3.0.0-dev.2488ed4d`, stage `/home/softadastra/.local/share/vix/dev-stage-2488ed4d`, SHA-256 `b13b2467ca546cab6522e850ab4f402a3b87e148a9fd6b04350d5ba450c1e24d`.

The latest target-scoped SDK implementation is CLI `ef1a860` (included in `58850bb`): `[targets.sdk]` accepts `public` and `private`; `SdkUsage` consumes versioned installed metadata; the private planner composes requirements. CLI `58850bb` qualified relocated SDK use with its matching installed CLI. Root `21ad86c` generated relocatable SDK usage metadata; `b10586c` recorded relocation qualification; `2488ed4` adopted the Engine process ownership fix. Earlier [native package graph](vix3-native-package-graph-2026-12-10.md) predates this work and must not be read as the current SDK status.

Status vocabulary: **Pending** = not started; **In progress** = active work; **Implemented** = code exists but intended qualification is incomplete; **Validated** = acceptance evidence exists but installation or owner gate remains; **Blocked** = no useful dependent progress until an external decision or state change; **Completed** = acceptance, installation, and decisions finished. Linux qualification does not imply other platforms.

| Task | Objective and current status | Depends on | Acceptance criteria and verification evidence | Remaining blocker, relevant commits, installation, owner decision |
|---|---|---|---|---|
| D1 | **Validated** — audited emitted identities, inventoried 129 legacy interpreters, and established one evidence-scoped, provisional 32-entry catalog and old-to-new map. | None | Unique systematic codes, machine-readable semantic/evidence fields, current internal pages, mapping and negative cases; source tree CLI 113/113, Engine 21/21, installed SDK 17/17 and staged smoke 13/13. | CLI `e7fe023`, root `961895b`; active development installation `3.0.0-dev.961895b3`. Owner review before public freeze. |
| D2 | **In progress** — correct compiler/linker interpretation, independent errors, notes and source locations, and misleading help. | D1 | GCC and Clang owner fixtures plus negative lookalikes; original backend evidence retained; unsupported forms use truthful fallback. | GCC undeclared-name form, generic help and CMake category correction implemented in `e7fe023`; broader classifier audit and structured compiler output evaluation remain. |
| D3 | **In progress** — qualify sanitizer and process termination identities, output retirement, cancellation, and synchronization evidence. | D1 | Corroborated ASan/UBSan/TSan cases; spoofing regressions; SIGABRT/SIGSEGV distinct; measured direct/Vix abort timing; no claim of deadlock from silence; correct exit status. | Distinct confirmed sanitizer and signal identities implemented in `e7fe023`; latency and synchronization qualification remain. Combined raw UBSan boundary accepted. |
| S1 | **Pending** — automatic standalone SDK link plan using installed versioned metadata and existing resolver. | D1 for diagnostics only | Standard, Files, Process, Network, Concurrency, TLS, HTTP, HTTPS and combined real operations; link command, size, runtime dependency and relocation evidence; no mandatory `--sdk`. | Explicit `[targets.sdk]` remains. Native target default policy requires owner review if changed. CLI `ef1a860`; root `21ad86c`. |
| S2 | **Pending** — use native Engine for qualified standalone SDK builds and eliminate generated CMake on that path. | S1 | `vix file.cpp`, `vix run file.cpp`, `vix build file.cpp` use equivalent SDK resolution and real operations with CMake/Ninja absent; compatibility fallback retained only where necessary. | Production native backend remains generated CMake. |
| B1 | **Pending** — default standalone Build artifact and safe publication. | S2 | Stem output in invocation directory; `-o`/`--out` retained; source, symlink, directory, unrelated file, failure, cancel and concurrent cases; prior valid artifact preserved; truthful progress. | Exact ownership/replacement policy to be established; owner review for unresolved public contract. |
| B2 | **Pending** — Build/Run cache reuse and independent executable deployment. | B1 | Warm Run→Build avoids recompilation when configuration matches; plain/Standard/Files/Network/HTTP/TLS/HTTPS binaries run without Vix or compiler; runtime libraries and relocation verified. | Do not assert static or universal portability. |
| N1 | **Implemented** — existing private native planner and locked package graph; complete production equivalence boundaries. | S1, B1 | Broader packages, SDK metadata, ABI/compiler identity, external CMake-config boundary, include invalidation, concurrency, cancellation and shared-library discovery classified with tests. | Planner selected by `VIX_NATIVE_ENGINE_PLANNER=1`; root/CLI commits already in baseline. Production switch requires owner review. |
| N2 | **Pending** — common Build/Run/Dev/Test operation ownership and safe migration plan. | N1 | One request/configuration/artifact/progress/cancellation model without a new Engine; external CMake adapter retained; equivalence, obsolete path removal and recovery documented. | No production switch before owner review. |
| P1 | **Pending** — profile and improve demonstrated warm overhead. | N1 | Matched Release workload repetitions, wall/CPU/memory/process evidence, correctness preserved. | Earlier 20 vs 40 ms and 20 vs 50 ms samples are investigation inputs, not a production claim. |
| X1 | **Pending** — consistent terminal events and installed developer workflows. | D2, D3, S2, B2, N2, P1 | Installed CLI transcripts for standalone, native, external, dependencies, diagnostics and deployment; relevant full suites; final matched Release CLI+SDK stage activated atomically with rollback. | No push, hosted CI, release or official docs. |

## Diagnostic design decisions awaiting qualification

- `0000` remains the truthful category fallback. A signal-only report is process termination evidence, not proof of a memory defect. Generic fallback text must not masquerade as a specialized identity.
- Proposed C ranges: `C1xxx` lookup/includes, `C2xxx` syntax/types, `C3xxx` calls/overloads, `C4xxx` templates/constraints, `C5xxx` warnings. L: `L1xxx` symbol resolution, `L2xxx` duplicate/ABI. R: `R1xxx` memory, `R2xxx` arithmetic/invalid operations, `R3xxx` synchronization, `R4xxx` process termination. B/M/P/G/T/A retain category-specific `1xxx` families as actual predicates justify. No code is allocated merely to fill a range.
- The current catalog, `docs/diagnostics/README.md`, per-code pages, and golden examples already duplicate meanings. The C++ catalog must be the machine-readable authority; documentation is derived or validated against it. All assignments remain provisional until reviewed. Retired codes remain reserved after public publication.
- Legacy runtime rules and compiler suggestion rules can provide interpretation but do not authenticate a sanitizer or determine an identity by source scanning. Revalidate every specialized help statement against backend evidence. A compiler note remains related evidence; a causal relationship is stated only when supported.

### Provisional identity migration map

The 27 previous assignments were not publicly frozen. Fallbacks `C0000`, `L0000`, `R0000`, `B0000`, `M0000`, `P0000`, `G0000`, `T0000`, `A0000` retain their category meaning. All specialized previous meanings map as follows; the old numbers are historical references and should not appear as current catalog entries.

| Previous | Current | Meaning |
|---|---|---|
| C0001 | C1001 | Header not found |
| C0002 | C2001 | Compiler syntax error |
| C0003 | C2002 | Type mismatch |
| C0004 | C3001 | No matching overload |
| C0005 | C5001 | Unused definition warning |
| C0006 | C1002 | Undeclared name |
| L0001 | L1001 | Unresolved symbol |
| L0002 | L2001 | Duplicate symbol |
| R0001 | R1004 | Heap use after free |
| R0002 | R2001 | Signed integer overflow |
| R0003 | R3001 | Data race |
| B0001 | B1001 | Missing CMakeLists.txt |
| M0001 | M1001 | Malformed TOML syntax |
| M0002 | M1002 | Manifest missing |
| P0001 | P1001 | Package lock missing |
| P0002 | P1002 | Offline package content unavailable |
| G0001 | G1001 | Invalid Registry routing directory |
| T0001 | T1001 | Compiler unavailable |

New evidence-backed candidates: R1001 null pointer access from corroborated UBSan; R1002 heap buffer overflow from corroborated ASan; R2002 division by zero from corroborated UBSan; R4001 observed SIGABRT; R4002 observed SIGSEGV without a confirmed cause. Other signals retain R0000. R0000's previous use for these distinct cases is retired as a specialized presentation. No identity is reserved for a deadlock without supported evidence, a condition-variable failure without a qualified predicate, or a guessed SDK header.

### Initial catalog audit findings

The current emitted catalog has 32 entries after the provisional reorganization: 9 category fallbacks, 18 migrated specialized entries, and 5 new runtime entries. The 129 legacy interpreters are 12 compiler rules, 39 template rules, 39 runtime rules and 39 CMake classifiers. They are explanation sources, not independent code authorities. The C++ catalog now records category, semantic name, permitted severities, required evidence, supported sources, help policy, limitation and documentation path. The renderer resolves code through this catalog.

Observed baseline defects in copied owner fixtures with installed `3.0.0-dev.2488ed4d`: `error2.cpp` emitted C0000 for GCC's `‘vix’ has not been declared` and suggested a missing header without verified SDK declaration data; `no_type_named.cpp` produced a second undeclared-variable finding whose help also guessed a header; GCC template instantiation context did not appear in the rendered finding; `substitution_failure.cpp` retained the primary overload failure and a second substitution error; `template_argument_mismatch.cpp` retained the compiler's expected-type note; `dependent_typename.cpp` failed with GCC and Clang under C++20. The copied `error1.cpp` produced genuine raw UBSan evidence in combined mode, consistent with the accepted transport boundary. The exact isolated path was `/tmp/vix-owner-diagnostics-ylbg1dq3`; original files were read only.

The current compiler identity predicate recognized GCC's `was not declared in this scope` but omitted its `has not been declared` form. The generic undeclared-name help presumed a header association. The narrow correction recognizes that GCC form and advises checking spelling, declaration and scope. Verified `vix::print` header guidance is deferred until an authoritative declaration-to-header mapping exists. This correction is implementation work, not full D2 qualification.

## Milestone log

### D1 diagnostic foundation — validated and installed

Starting revisions are in the baseline section. Resulting implementation root `961895b30951af1250e3fe52312b9440680c585b`, CLI `e7fe02376f6f2d8068cdd464a60758b489aeddff`; Engine remains `c74f0272bdd6233e6e298a6b44df82b64d238e4f`. The CLI commit also includes narrow D2/D3 corrections that were independently exercised by the same diagnostic suite. It does not qualify D2 or D3 as a whole.

Source tree: complete CLI `113/113` in 99.73 s with four parallel CTest workers; independent Engine `21/21` in 2.50 s. Focused CMake/catalog/runtime/owner example checks `6/6` after the final classifier correction. GCC and Clang `-std=c++20 -fsyntax-only` rejected the five ill-formed copied owner compiler sources; Vix retained the expected evidence and corrected undeclared-name identity/help. `abort.cpp` under the local Debug CLI returned 134 and emitted R4001 after a measured 1439.5 ms cold run and 2112.4 ms warm run while the full suite loaded the host; direct GCC binary returned signal 6 after 1279.0 ms in that same contested measurement. These timings do not isolate Vix overhead or establish a process-retirement cause. Repeat without competing load.

The optimized Release SDK and CLI were built from root `961895b` with GCC 13.3.0 and OpenSSL 3.5.9, then installed together at `/home/softadastra/.local/share/vix/dev-stage-961895b3`. The staged executable reports `vix 3.0.0-dev.961895b3`, SHA-256 `086a58b57c8fce44707bacd732d459974ff21acd2f88a62607f94a717f00cea7`; native SDK metadata records the full root revision and relative paths for Standard, Files, Process, Network, Concurrency, TLS, HTTP, HTTPS and managed SSL/Crypto. Installed native SDK workflow: 17/17, including cold `execve` trace without CMake/Ninja, all component operations, HTTP without SSL/Crypto runtime dependencies, relocated Files/TLS/HTTPS, new include-candidate invalidation, and rejected mutated SDK artifacts/metadata. Captured observations are in `/tmp/vix-d1-sdk-workflow-961895b3/observations.json` and the cold trace in the same directory.

Separate staged smoke: 13/13 plain/Standard Run, Release Build with explicit output, direct executable operation, copied undeclared/abort diagnostics, native New/Build/Run, external CMake Build/Run. Transcript: `/tmp/vix-d1-stage-smoke-o2n0g7gz/transcript.json`. Normal `vix` was activated atomically by replacing only `/home/softadastra/.local/bin/vix`; it resolves to the new stage, reports the expected version and hash, and ran an explicit Files SDK native target without `VIX_SELECTED_SDK_PREFIX`, proving adjacent matching SDK selection. The previous complete stage `/home/softadastra/.local/share/vix/dev-stage-2488ed4d` remains the rollback target. `/usr/local/bin/vix` was not changed. The root build's compile-database copy refreshed ignored `compile_commands.json`; it was restored to the exact pre-build SHA-256 `aa7bed6cc3075753ec82b69e9cba135a41ff215f872b144ec389dcf1107267be`.

The code remains provisional. Public diagnostic numbers await owner review. Compiler context retention, synchronization misuse, runtime delay, autonomous standalone SDK, binary publication and production backend migration remain open. The next task is D2, followed by D3.
