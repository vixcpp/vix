# Vix 3 final engineering audit before qualification

Status: development audit on canonical `next`; **not release qualification**. The audit began at canonical `d3c3e4c2798c67b9aa81c8471f1cdb1ce85e3018`, CLI `4cc3928d146d73d3bef811aa9cdcbd5a6974c79e`. Two independently reproduced CLI contract defects and one broken example were corrected in this audit; final validated revisions and suite results are recorded at the end. No hosted CI, push, Registry deployment or release was performed.

## Executive result

The Vix 3 implementation is broad and locally mature, with architectural separation between Standard, six Domains, Engine and Toolchain. Existing records provide native Linux, Windows and macOS engineering qualification for the applicable prior revisions and capability subsets. This audit does **not** establish release readiness: the present correction has only local Linux execution evidence; the Windows managed-upgrade implementation blocker remains; macOS execution of the new revision is pending; historical Network stalls remain unexplained; and separate security, TLS-shutdown and stable-SDK decisions remain owner/release gates.

Confirmed P1 corrections:

1. Build progress used unconditional ANSI sequences in redirected output and ignored `NO_COLOR`. The style layer now emits color only to a supported stdout terminal and honors `NO_COLOR`.
2. `run` still dispatched retired remote/container target URI forms into shell-backed legacy handlers. The public parser now rejects those forms before resolution or process launch. URL-like values after `--` remain plugin/application arguments.
3. `examples/network/tcp_client.cpp` contained a stray `trash:` label, which failed the strict unused-label warning policy. It was removed; all 15 example translation units pass C++20 syntax checks with `-Wall -Wextra -Werror`.

No P0 defect was confirmed in the scope audited. No production defect was established for the historical Network stalls, Git alias collision, deferred Windows upgrade, sanitizer resource constraints, or the strict TLS shutdown behavior; these are unresolved qualification issues, bounded limitations, or owner decisions as classified below.

## 1. Authoritative repository and revision inventory

The canonical tree is the authority. Historical standalone Vix, Registry and HTTP/TLS checkouts are not used to infer Vix 3 behavior. At the audit baseline, branch `next` pointed at `d3c3e4c2798c67b9aa81c8471f1cdb1ce85e3018`; the CLI gitlink and checkout were `4cc3928d146d73d3bef811aa9cdcbd5a6974c79e`; Engine was `e0b711abe29dd711f2936a339ec1effac8609beb`. All checked active domain, Standard and Engine sources were otherwise at their canonical gitlinks. The only initial worktree changes were private ignored/untracked `.vix` artifacts in the root and CLI.

The root has one active CLI implementation submodule plus a broad set of separately versioned Vix ecosystem modules. Exact recursive submodule revisions read at audit start:

```text
modules/agent f2c98b8a27b6b99203b7960ad8da7785e16d3d0e
modules/async 714bf5ddf22104c7458100dc55dfab717789e57b
modules/async/third_party/asio bd500f0a018db9a845ebaaed5c0318343ae9f497
modules/cache 80372a54cf21997174be252c11ebb74de4ea58a6
modules/cli 4cc3928d146d73d3bef811aa9cdcbd5a6974c79e
modules/conversion 7640cf94c4e48d029c60320893750767d6fccf11
modules/core 4a13a6dcce4e749732c496d17548702646b82559
modules/crypto d602f1873e67c634b6fb976090ed02e9fff14f22
modules/db 5b3f090537ec7302b2551ea5bcae39bbd995ac03
modules/engine e0b711abe29dd711f2936a339ec1effac8609beb
modules/env 184e34548e308d00177dba71bf66322857fb7fe9
modules/error ad3714089abf08912df1fcf55c31bd293ee431ac
modules/fs f615843b9e33845719ba2dc230cd67aefabbd146
modules/game 0210c843b2a56c9bb36c43fc28f28e5faca9b9d9
modules/io 47dc746c59e7667cbe05fd56b4ab8388af5166c5
modules/json a9e99193bbe7de50bb030dee489c5cfccb4b5782
modules/kv 601abc860bbccc479f2720076b97c917bce03995
modules/log d25d1d485db3d110115ea999f6e1bef05be944ec
modules/middleware 01a9c2ad4c0281394b4b87f004049a8c354b03ed
modules/net 2173f5783c965336019bf77b9b9c8e332e630056
modules/note f306ab8410d1057b2554c5832ede5a8f5f9a9d2b
modules/orm 80694f4609c123e7c5d0478678d4ece31c244727
modules/os 027695f8c60ec61d62cc848b222c313c3b766e21
modules/p2p 45980fd48518ef3f777b63ffa5853dd4797d41c7
modules/p2p_http e635c486beba0f983821284f0269f2d973a042e0
modules/path e5d72ff44ea5a2ac32ffc6e5e63c43446a64ef77
modules/process 28203d1c108c56cd46c7e689acb4335787d3e892
modules/realtime 7a1f449752472dd037d27fd8a7b1511b4a4314e8
modules/reply e4078a94655e6a51b642c7b51098c9780671e5f9
modules/requests 5b1f7d70aa1589b13aa084704b8fdaa42b8ba450
modules/sync a8ef70eb741840ce40abc66f2adfa12f9caff950
modules/template 5922e8fdc6c53efc0c52368ab5375c825d69f1db
modules/tests d17296049ff46089deaa35c5e73307b399fa4a3d
modules/threadpool aa511f1d11e1ee6f983535c08fe9222bbc4d2e82
modules/time 85fc9e6290e92b27f0d196bce7ac5228e66923bd
modules/ui 4a034a4c371ba298c37c7bf53330a248da99fb2f
modules/utils b6f96386294642ebdb6153cc7e2574c030c5a7b1
modules/validation 457ba858bc0fcee3055a80816b289cf5b7082af7
modules/webrpc f67cc7d0eee39d0dc35aeec215f12701719499f1
modules/websocket 4d01dc94ea3ac6809d44d66c671e96f2fc650034
third_party/asio-src bd500f0a018db9a845ebaaed5c0318343ae9f497
```

Standard, `domains/{files,process,network,concurrency,tls,http}`, root build integration and engineering records are tracked in the canonical repository rather than separate domain gitlinks. The six domains named by the Vix 3 contract are Files, Process, Network, Concurrency, TLS and HTTP. The other submodules are not implicitly promoted to stable Vix 3 Domains by being present in the repository.

### Public API and subsystem inventory

| Layer | Public/authoritative surface | Responsibility and boundary |
|---|---|---|
| Standard | `standard/include/vix/standard.hpp`; `Args`, `Cancellation`, `Completion`, `Deadline`, `Duration`, `Error`, `ErrorIdentity`, `Input`, monotonic/wall clocks and instants, `Print`, `Result` | C++20, header-only utility layer; independent of all six domains. `Error`/`Result` retain their established identity, propagation and `[[nodiscard]]` contracts. Print/Input have capability-specific platform availability; no blanket claim beyond their qualification reports. |
| Files | `domains/files/include/vix/files/{DirectoryIterator,Errors,File,FileInfo,Files,Options,Path}.hpp` | Native filesystem operations and path/file ownership. Platform-specific no-follow and metadata guarantees vary and are documented by individual operations. |
| Process | `domains/process/include/vix/process/{ChildInput,ChildOutput,Environment,Errors,Executable,ExitStatus,Process,ProcessDomain,ProcessSpec,Stdio}.hpp` | Public process specification, stdio, environment and status. It remains separate from Engine's build observation policy. |
| Network | `domains/network/include/vix/network/{Address,Endpoint,Errors,Operation,Provider,TcpConnection,TcpListener}.hpp` | TCP API, provider selection, operation/cancellation/deadline contracts. Linux/macOS/Windows have native qualification; Android and WASI are capability-scoped. |
| Concurrency | `domains/concurrency/include/vix/concurrency.hpp`, `ExecutionResource.hpp` | Execution resource/thread lifecycle contract; does not subsume Network operation ownership. Historical hosted shutdown stalls remain unexplained. |
| TLS | `domains/tls/include/vix/tls/{Errors,TlsChannel,TlsConfig}.hpp` | Experimental OpenSSL-backed TLS. Supported dependency range is OpenSSL 3.5.9 to before 3.6; authenticated shutdown/truncation is strict. |
| HTTP | `domains/http/include/vix/http/{Http,Https}.hpp` | Experimental HTTP/1.1 and HTTPS composition. It does not promote TLS/HTTP to stable targets. |
| Engine | `modules/engine/include/vix/engine.hpp` and `vix/engine/*.hpp` | Internal build planning/execution, process observation, capture, watch and artifact capabilities. Toolchain consumes Engine; Engine remains independent of CLI diagnostic presentation. |
| Toolchain | `modules/cli` plus root CMake/SDK packaging | Product CLI, package/Git resolution, diagnostics, plugins and distribution. It consumes Standard, domains and Engine; the domains do not depend on CLI. |

Current Standard header list is `Args.hpp`, `Cancellation.hpp`, `Completion.hpp`, `Deadline.hpp`, `Duration.hpp`, `Error.hpp`, `ErrorIdentity.hpp`, `Input.hpp`, `MonotonicClock.hpp`, `MonotonicInstant.hpp`, `Print.hpp`, `Result.hpp`, `WallClock.hpp`, `WallInstant.hpp`, `standard.hpp`, and `detail/{AllocationFailure,TimeContract}.hpp`. TLS and HTTP are optional experimental CMake targets and are not pulled into Standard. Android/WASI exclusions are capability-level, not permission to weaken a function's synchronization or error contract.

The audit found no demonstrated Standard-to-Domain dependency or Domain-to-CLI presentation dependency. Engine exposes a broad internal header surface, but it is a separate build component rather than part of the Standard umbrella. No accidental public exposure requiring removal was demonstrated. The active dependency direction remains:

```text
Standard <- Domains <- Engine <- Toolchain/CLI
                           \
                            -> process observation and build planning
CLI semantic interpretation -> diagnostic model -> present_diagnostic -> stderr
```

This diagram indicates source dependency direction, not a mandatory dependency between every pair of Domains. The core six domain targets remain separate CMake components.

## 2. Registered CLI and frozen contract

The authoritative contract is [`VIX_CLI_CONTRACT.md`](../VIX_CLI_CONTRACT.md). Current registered public built-ins are:

| Command | Contracted intent/forms | Relevant options and notes |
|---|---|---|
| `new` | `vix new <path>` | Minimal native project; no template selector or automatic build/install. |
| `init` | `vix init` | Initialize current directory without overwriting sources or guessing targets. |
| `build` | no arg, target, or `.cpp` | `--release`, `--clean`, `-j/--jobs`, `-d/--dir`, `--platform`, `--verbose`, `-q/--quiet`, diagnostics; single-source `--out`, compiler/linker args; external CMake `--cmake`. |
| `run` | no arg, target, or `.cpp`; `-- <program args>` | `--release`, `-d/--dir`, `--cwd`, repeatable `--env`, verbosity, diagnostic modes; mode-specific compiler/linker or CMake args. Exactly one implicit runnable target; arbitrary binaries and remote/container inputs are not public. |
| `dev` | no arg or native target; program args after `--` | Runtime/build/diagnostic options; native watch lifecycle is contracted. External CMake runs once; automatic external watching is not implemented. |
| `test` | no arg, literal substring filter, `--list` | `--watch`, `--fail-fast`, directory, verbosity and diagnostics; external-only terminal `--ctest` forwarding. |
| `fmt` | no arg, one file/directory, `--check` | `-d/--dir`, verbosity; clang-format 18.x family policy, safe ownership and replacement restrictions in internal contract. |
| `add` | Registry package or Git URL | Registry selector/version exact or compatible; Git branch/tag/full commit selectors mutually exclusive. |
| `remove` | Registry identity or Git URL | Removes only requested root requirement; no revision selectors. |
| `update` | exactly command | Re-resolves declared root graph; branch/tag refs follow intent, full commit remains pinned. |
| `install` | command, optionally `--offline` | Materializes exactly valid lock; strict offline behavior. |
| `publish` | exactly command | Registered and documented. Registry publishing uses configured identity, route and secret indirection. Official Registry deployment is deferred. |
| `plugin` | install/update/remove/list | Explicit Git metadata and target; only managed records dispatch. Built-ins take precedence; arguments after plugin name are exact child arguments. |
| `upgrade` | exactly command | Verified managed distribution runtime; manual installs refuse; externally managed installs report owner. |

Global options are `-h/--help`, `-v/--version`, `--verbose`, and `-q/--quiet`; global verbosity flags are mutually exclusive. Shell completions exist for Bash, Zsh and Fish. The completed command dispatch/help surface includes all built-ins, including Publish. Command parser gates and `CommandCoverageGateTest` exercise retired flags, hidden aliases and help exposure. Tests include registered CLI contracts, dependency workflows, plugins and distribution fixtures.

Observed minor documentation inconsistency: section 8 of the CLI contract repeats `vix test` under its canonical forms. This is a P2 editorial correction; it does not change dispatch behavior. Publish is consistently registered in dispatcher, global help, contract, completions and Registry publication tests. No contradictory Publish state was found in code; its future public disposition is explicitly reserved for owner review.

## 3. Confirmed defects corrected in this audit

### P1 — Build progress ignored redirected-output and NO_COLOR policy (corrected)

- **Component/source:** CLI Build presentation, `modules/cli/src/build/BuildStyle.cpp` (`output_is_tty`, `colorize`, `ansi`, progress/header/done paths; see final line refs after commit); declaration in `include/vix/cli/build/BuildStyle.hpp`.
- **Observed:** Build progress inserted raw ANSI constants regardless of the selected stream and did not honor `NO_COLOR`. Capturing progress in `std::ostringstream` retained escape bytes; redirected terminal output was inconsistent with diagnostics and other CLI presentation.
- **Expected:** Colors only for the supported terminal stream when terminal capabilities permit; `NO_COLOR` disables them; redirected/captured output is plain text.
- **Evidence/reproduction:** `test_build_progress_respects_redirected_output()` invokes build header/progress/done/success through an `ostringstream` and asserts no ESC. The pre-fix style code unconditionally emitted style constants. The updated Windows path also requires console VT processing to be active rather than assuming ANSI support.
- **Impact:** P1 user-facing contract inconsistency for redirected output and automation; no build result was affected.
- **Correction:** Stream-aware color/ANSI helper, `NO_COLOR` handling, Windows VT capability test; no flags or renderer added.
- **Regression coverage:** `vix_cli_cmake_build_errors_tests` and complete CLI suite; final results below. No Vix progress content is generated or fabricated by this change.
- **Remaining verification:** Native Windows console color path must be exercised in final qualification; current local Linux test only covers redirected output. Existing five-platform evidence is for prior source.

### P1 — Retired `run` remote/container URIs reached legacy shell handlers (corrected)

- **Component/source:** `modules/cli/src/commands/RunCommand.cpp`, `normalize_public_run_arguments()` before positional path handling. At the audited baseline, `resolve_target()` classified these URIs around lines 442–480 and `run_container_target()` invoked helpers through `std::system()` around lines 528–607.
- **Observed:** The parser accepted `docker://`, `container://`, `ssh://`, `http://` and `https://` as a positional target. `resolve_target()` classified them as a container target, and `run_container_target()` formed `docker`, `ssh` or `curl` commands through `std::system`. Thus a form explicitly retired by CLI contract section 13 could succeed if a helper was installed. The old contract test only expected nonzero; absent helpers made that test pass without proving rejection.
- **Expected:** These inputs must fail as Vix argument errors before helper resolution or execution. Arguments after `--` remain exclusively owned by the child program and must not be parsed as Vix targets.
- **Evidence/reproduction:** Source trace from normalizer to `resolve_target()` to `run_container_target()`; test now places fake `docker`, `ssh`, and `curl` executables first in PATH, checks all five retired schemes are rejected without any invocation, and verifies a URL-shaped argument after `--` reaches the sample project unchanged.
- **Impact:** P1 public grammar violation; potential unintended helper execution. This was not evidence of an exploitable shell injection; legacy argument quoting was present, but retaining uncontracted execution semantics was still incorrect.
- **Correction:** Public run normalization rejects the five URI prefixes as retired arguments before target resolution. The obsolete URI target classification, `run_container_target()`, its `std::system()` calls and the now-unused `<cstdlib>` include were removed. No new command or option was introduced.
- **Regression coverage:** Strengthened `RunExecutionPathsContractTest.sh`; complete CLI suite below.
- **Remaining verification:** The fake-helper and `--`-forwarding cases passed in the complete 109-test CLI suite. Windows native execution of the updated parser remains pending the final general matrix.

### P1 — Network TCP client example failed strict C++20 compilation (corrected)

- **Component/source:** `examples/network/tcp_client.cpp:27` at audit baseline.
- **Observed:** An unrelated `trash:` label preceded the valid `Provider::create()` result handling. GCC with `-Wall -Wextra -Werror` rejected it as `-Wunused-label`; examples are not part of a registered build target, so the defect had escaped the ordinary CTest inventory.
- **Expected:** The maintained example source should compile against the current Network API under project warning policy.
- **Evidence/reproduction:** The first audit syntax pass failed only this file with `label ‘trash’ defined but not used`; after removing the label, all 15 examples passed `-fsyntax-only` with C++20, `-Wall -Wextra -Werror`, and include paths from the existing canonical Debug compile database.
- **Impact:** P1 example correctness/maintainability issue; the sample could not be compiled as written.
- **Correction:** Removed the stray label only; no API usage changed.
- **Regression coverage:** The manual syntax-only compilation covered all example translation units; examples currently have no registered CMake target.
- **Remaining verification:** Network client/server runtime interaction requires two running programs and was not executed here; the API compilation itself passed.

No other independently reproducible P0/P1 defect was established during this bounded source and contract audit. This is not a proof that no defect exists in unexecuted platform paths.

## 4. Domains, Engine, and platform capability audit

| Component | Audited responsibilities/contracts | Evidence and result | Open qualification/capability limits |
|---|---|---|---|
| Standard | Header-only C++20, allocation failure policy, Result/Error identities, Print/Input and Args contracts, umbrella independence | Public consumers, standalone headers and SDK relocations are represented in prior qualification records; no Domain dependency or changed Result policy found | Input floating parsing is capability detected; Android/WASI exclusions are not inferred as supported; full final matrix still required |
| Files | Path, file, metadata, iteration and native path behavior | Public API and platform implementation/test structure reviewed; no actionable defect demonstrated in this audit | Windows/macOS edge cases remain governed by their native file/formatter/plugin qualification, not Linux assumptions |
| Process | Structured executable/argv, environment, stdio, exit and interruption | Public Process model separate from Engine observation; prior CLI/Engine native fixtures cover stream/status and Windows binary pipes | PTY transformation/stream merging; provider-specific cancellation and interactive behavior require target-native evidence |
| Network | Background/cooperative providers, transport and operation ownership, cancellation/deadlines | Existing final Phase 6 hosted run 61 documented 18/18 jobs; prior targeted investigation after the phase2d 180 s stalls passed on Linux x86_64 ASan/UBSan and macOS ARM64 | Original repeated hosted stalls remain unexplained, not classified harmless or fixed by later passes. Retain separate release qualification concern |
| Concurrency | Execution-resource lifecycle and shutdown | Phase 6 found and corrected a lost wakeup in `release_notification_obligation()`; local 120/120 Debug, 40/40 TSan at that correction, and later full platform matrix are recorded | No recurrence established. Keep the historical stall history visible in the final campaign; don't treat finite repetition as root-cause proof |
| TLS | OpenSSL-backed TLS channel, auth, truncation and shutdown | OpenSSL 3.5.9 native integration runs and 21-case interop matrix passed for the listed platforms in run 61 | Experimental only; strict authenticated close is deliberate. Historical curl HTTPS 204 returned a valid response then `peer_closed` during strict shutdown in its recorded client/runtime; user-visible completion contract remains owner review. No Windows sanitizer attribution is implied |
| HTTP | HTTP/1.1 framing and HTTPS integration | Debug/Release/interoperability and HTTP-only dependency isolation in run 61 | Experimental only; HTTP-only must remain independent of OpenSSL. No stable target promotion implied |
| Engine | Process observation, capture, build task execution, watch and artifact data | Process observation is the common CLI infrastructure; bounded evidence is distinct from ordinary forwarding and capture completeness is explicit | Blocking output sinks, descendant-held descriptors after drain grace, PTY byte transformations, and no hard child memory/disk quota; Windows/macOS behavior is qualification-specific |

`docs/engineering/vix3-phase6-platform-qualification.md` is the detailed capability authority. Its latest Phase 6 run 61 recorded 18/18 jobs at source `81317d5dd85ad3634c959e8d024ad40ba5f1976e`: Linux x86_64/ARM64, Windows x86_64/MSVC and macOS ARM64/x86_64 applicable Foundation and experimental Network/TLS/HTTP tests; musl x86_64/ARM64, Android NDK cross-builds and WASI were narrower capability jobs. This does not qualify the present CLI corrections or turn TLS/HTTP into stable products. Android device execution, Windows ARM64 and full WASI host behavior were not established there.

The previously observed `vix_network_phase2d_test` stalls on Linux ASan/UBSan and macOS ARM64 are documented at the 180-second timeout. A later targeted hosted rerun passed in both affected environments, but no cause was established. Continue treating the event as an unresolved release qualification concern; do not claim root-cause resolution.

## 5. Diagnostics audit

The semantic architecture is retained: specialized compiler, template, CMake and runtime rules interpret backend evidence into a shared semantic model/catalog; `present_diagnostic()` is the presentation boundary; Engine does not depend on CLI presentation. Original child stdout/stderr and actual termination status remain distinct. Corroborated sanitizer report destinations are required for definitive ASan/UBSan/TSan claims on supported POSIX paths; sanitizer-shaped child output and a nonzero status alone do not establish a finding. Source coordinates and related locations are rendered only when reported with sufficient certainty. Backend fallback preserves raw evidence. Diagnostic code assignments remain provisional.

The catalog has **27 existing provisional codes** across `C`, `L`, `R`, `B`, `M`, `P`, `G`, `T`, `A`: compiler C0000–C0006, linker L0000–L0002, runtime R0000–R0003, build B0000–B0001, manifest M0000–M0002, package P0000–P0002, Registry G0000–G0001, toolchain T0000–T0001, arguments A0000. The source inventory covers 129 recognized rule/classifier components (12 compiler, 39 template, 39 runtime, 39 CMake); these are not 129 code identities. No codes are allocated or frozen in this audit.

Final prior diagnostic evidence: `docs/engineering/vix-diagnostics-final-qualification.md` records final renderer/catalog source, actual native run 47874114589 passing five-platform focused diagnostics, full local CLI Debug/Release and sanitizer subsets, 27 exact plain/ANSI code examples, and actual Vix command captures for compiler/linker errors, ordinary separate streams, fake sanitizer output, ASan and UBSan. Windows sanitizer report attribution remains explicitly unsupported. Network tests were intentionally not part of the final diagnostic run. Historical domain identities remain unchanged.

No false location, invented fix or speculative sanitizer attribution was found in the inspected examples and implementation guarantees. Residual constraints are not defects by themselves: 16 MiB retained evidence/inspection cap is not an on-disk quota; capture can be incomplete when descendants retain descriptors; synchronous sinks may block; abnormal termination can leave artifacts; PTYs may transform bytes; same-privilege children can forge local evidence; unknown toolchain output falls back rather than being force-classified.

## 6. Git-first packages and managed executable plugins

### Git package lifecycle

The existing resolver and lockfile preserve source identity and exact immutable commit identity. Branch and named-tag requirements follow their reference on `update`; full commits stay pinned. `install` materializes only a valid current lock and strict `--offline` avoids network, metadata resolution and remote source access. Transitive/shared graphs, package-scoped generated target identities, content digest verification, mutation journaling/recovery and concurrent operation exclusion are exercised by the recorded actual-command workflows. Registry configuration is not required for Git-only graphs.

Documented hard limits versus limitations:

- Git subprocess protocol stdout/stderr/payload caps and deadlines exist in the newer managed-plugin Engine path; a cap rejects incomplete protocol instead of installing truncated bytes.
- These are **not** a Git heap limit, repository disk quota, whole-operation deadline, or bound on all canonicalization copies. Older Git acquisition records report uncapped object database growth, process joins and abnormal-termination temporary state. Do not combine the best subprocess policy with claims of end-to-end quotas.
- Shared verified content has no general quota/garbage collector. `git lfs` content and tracked submodules/gitlinks are rejected. Arbitrary third-party CMake source adapters and invented package metadata are unsupported.
- Git source identity remains conservative; distinct transport spellings are not merged without evidence. Credential-bearing URL forms are rejected/redacted under existing policy.

The basename-derived root dependency alias can collide for independent repositories with the same basename. Current behavior fails safely without manifest/lock publication; existing explicit manifest aliases can distinguish them. **P2 proposal:** deterministic, stable disambiguation may improve ergonomics, but persisted alias meaning must not silently change. Owner decision required on schema/API and migration semantics before implementing.

### Managed executable plugins

Only explicitly installed activation records under the managed user store participate in lookup. Built-ins win; ordinary discovery/list/help does not execute tools or access the network; unknown names do not search PATH or project directories. Plugin source is Git-acquired and verified; explicit installation authorizes building it as the current user, not trusting/sandboxing it. Exact dependency graph handoff, native executable target selection and supported runtime closure are validated before publishing immutable generations. A failed update keeps the previous active generation. Generation leases protect active/running executables; removal disables future dispatch and does not kill running processes. Plugin state is independent from projects and Vix distribution receipts.

Initial runtime closure is intentionally narrow (self-contained executable or supported static/interface package closure). Managed shared-library/resource deployment, arbitrary external CMake adapters and prebuilt executable distributions are unsupported. Windows/macOS paths were implemented in parts but the prior plugin report still required deferred native proof for console/job ownership, reparse points, runtime dependency inspection and executable behavior. Process independence is not a sandbox. Blocking sinks, no hard child memory/disk quotas, and cleanup after SIGKILL/power loss remain limitations.

## 7. Distribution and SDK audit

The Linux signed-distribution and plugin-preservation integration is accepted as existing evidence and was not rerun. The final existing record, `docs/engineering/vix-managed-distribution-upgrade.md`, includes two signed local archives with actual built CLI and installed SDK, actual signed metadata, the real acquisition/verification/extraction/receipt/activation path, `vix new/build/run`, SDK reselection in a reused project cache, already-current behavior, and a real Git-installed native plugin invoked before/after upgrade. Plugin activation record, source commit, executable digest and mtime remained unchanged, proving Vix upgrade did not update/rebuild that plugin. The prior recorded suite at that phase was 109/109 on Linux.

Adjacent SDK selection is tied to the selected Vix executable; Vix-owned `Vix_DIR` cache state updates when switching Vix versions, whereas explicit external `Vix_DIR` is preserved. Plain C++ projects remain supported. Distribution receipts remain distinct from plugin records; project manifests/locks/shared package storage are not rewritten by upgrade.

**Native Windows implementation blocker:** managed self-upgrade/bootstrap is not implemented. Current Windows paths explicitly refuse unsupported activation; there is no stable launcher, active-version record, native activation/rollback, PATH exposure, or native managed install. The retained design/checklist is a user-scoped launcher plus validated active-version record and `CreateProcessW`, with native Unicode argv, reparse-point safety, concurrent activation, DLL/executable locking and recovery tests. This is not merely a lack of local testing.

**macOS qualification gate:** POSIX symlink/rename activation APIs are applicable by source review, but actual signed-distribution/plugin preservation execution on ARM64/x86_64 has not been established by Linux. Native run is required. Old generations are intentionally retained; no age-only cleanup. Disk growth and abnormal-termination staging leftovers remain explicit.

## 8. Publish disposition (owner decision; unchanged)

`vix publish` remains a public registered command and has real configured-Registry implementation/tests. Official Registry deployment is deferred, but Git dependencies and plugins do not require it. Whether Publish belongs in the initial Vix 3 command surface is not decided by this audit and has not been changed.

If the owner chooses deactivation while preserving internal Registry work, the exact public-surface changes are: remove the `PublishCommand` include and entry from `modules/cli/src/commands/Dispatch.cpp`; remove global help output from `modules/cli/src/CLI.cpp`; revise the frozen command list and Publish section in `docs/VIX_CLI_CONTRACT.md`; remove `publish` from Bash/Zsh/Fish completions; adjust command coverage and invalid-command tests; remove or reclassify only the Publish-specific end-to-end test registration/fixtures in `modules/cli/tests/CMakeLists.txt` and related contract gates. Keep `PackagePublication` transport, signer, Registry metadata/content infrastructure and internal tests if still needed; do not remove shared Registry features or dependency support as collateral. This change alters frozen public syntax and requires explicit owner approval.

## 9. Severity-classified findings

### P0 — security/data corruption/severe contract violation

None confirmed in this audit. Existing explicit credential validation, digest/signature verification, immutable lock materialization, built-in precedence and conservative sanitizer provenance were reviewed in their evidence records; this is not a formal security audit.

### P1 — release-blocking functional/public issues

| Finding | Status | Source/evidence | Correction or next action |
|---|---|---|---|
| Build progress color policy violated redirected/NO_COLOR behavior | Corrected in this audit | `modules/cli/src/build/BuildStyle.cpp`; captured-stream regression | Current update applies stream/terminal/NO_COLOR policy. Run complete CLI suite. Windows console capability requires native verification. |
| Retired remote/container URIs still reached legacy shell handlers | Corrected in this audit | Baseline `RunCommand.cpp::resolve_target` / `run_container_target`; section 13 contradicted by reachable code | Reject in public normalization and remove the `std::system()` route; fake docker/ssh/curl fixtures prove no invocation and preserve `--` child-argument ownership. |
| TCP client example failed strict compile because of stray label | Corrected in this audit | `examples/network/tcp_client.cpp:27`, warning-as-error compile | Removed stray label; all 15 examples pass C++20 syntax check with strict warnings. |
| Windows managed Vix upgrade/activation | **Implementation blocker, not a reproduced defect in supported Windows behavior** | Distribution code explicitly returns unsupported; no native launcher/activation implementation | Implement and natively qualify before claiming Windows managed self-upgrade. Existing plugin support does not close this gap. |

### P2 — nonblocking maintenance, reliability or usability

| Finding/limitation | Evidence | Recommended action and required validation |
|---|---|---|
| Historical Network phase2d test stalls (Linux sanitizer and macOS ARM64, 180 s); cause unresolved | Targeted hosted reruns later passed both affected environments; original stalls remain in CI history | Keep as a separate release qualification concern; inspect phase output/reproduce only with new evidence, do not assert resolved from repetition alone. |
| Same-basename Git root alias collisions | Controlled local two-repository fixture safely fails; explicit existing aliases work | Owner decide deterministic disambiguation without changing stored aliases; tests for old-lock compatibility and graph determinism. |
| Acquisition and evidence limitations | Git/Engine records: no hard repository disk quota or universal whole-operation bound; backend report files may grow; sinks can block; abnormal cleanup best-effort | Retain accurate contract; any future hard limits require provider-enforced storage/process mechanism and complete failure/recovery tests. |
| CLI contract has duplicate `vix test` canonical form and stale prose/research references | `docs/VIX_CLI_CONTRACT.md` section 8 | Editorial cleanup in a separate owner-approved documentation pass; no runtime impact. |
| `VIX_BUILD_EXAMPLES` is declared but unused | Root `CMakeLists.txt:159` calls it “Build umbrella examples”; source search finds no conditional use or example target registration | P2 build configuration mismatch. Decide whether to wire example targets or remove the misleading option in a separate build-scope change; no build behavior change made in this audit. |
| Shell completion parity | Bash/Zsh omit a top-level `help` candidate that Fish lists; `vix help <topic>` remains accepted | Decide whether infrastructure topic completion is desired; test all generated completion lists against dispatcher plus explicitly documented exceptions. |
| curl HTTPS 204 client-close observation | Historical TLS report records response received followed by strict server `peer_closed`; newer client versions may differ | Preserve strict TLS close semantics; owner decides desired HTTP response-completion/API meaning and adds cross-client native tests before any change. |

### P3 — deferred scope/future research

- Registry deployment/publication policy (including Publish surface decision).
- Git LFS and tracked submodule acquisition.
- Maintainer-authored safe adapters for unannotated third-party CMake packages.
- Managed plugin shared libraries/resources, prebuilt plugin delivery, sandboxing, or new plugin kinds.
- Safe distribution-generation pruning with ownership leases; currently retain old generations.
- Android device runtime and WASI host process/runtime integrations beyond current capability checks.
- Windows ARM64, if it enters the supported host matrix.

## 10. Final qualification matrix and release campaign plan

This matrix separates prior actual evidence from current-revision qualification. “Qualified previously” refers to the cited revision and exact subset; it does not mean this audit's correction has passed on that platform.

| Target | Existing evidence | Current audit correction | Required final campaign |
|---|---|---|---|
| Linux x86_64 glibc | Native Debug/Release/ASan-UBSan-LSan, SDK consumers, diagnostics, package/plugin/distribution flows; prior phase reports include complete local suite evidence | Local Debug/build and complete CLI regression suite on corrected CLI | Complete installed/relocated SDK, CLI contracts, diagnostic provenance, plugin/distribution, relevant domain Debug/Release/sanitizer suites; rerun focused test after any fix |
| Linux ARM64 glibc | Native run 61 Foundation plus experimental Network/TLS/HTTP; package/diagnostic evidence at their recorded refs | Not executed for this audit change | Native full applicable contracts and domain/CLI tests; include recorded intermittent Network lifecycle cases |
| macOS ARM64 | Native run 61 Foundation, Network/TLS/HTTP and interop; prior diagnostics run | Not executed for this audit change | Native current CLI contract/color tests, real formatter/replacement, distribution/plugin upgrade fixture, domain tests |
| macOS x86_64 | Native run 61 Foundation, Network/TLS/HTTP and interop; prior diagnostics run | Not executed for this audit change | Same applicable set as ARM64; include macOS-specific build output and distribution activation |
| Windows x86_64 MSVC | Native run 61 Foundation, Network/TLS/HTTP, Debug/Release, installed/relocated SDK and interop subsets; prior CLI/diagnostic process evidence | Not executed for this audit change; BuildStyle uses VT capability check; parser correction is portable C++ | Native current CLI tests, console/redirect color, Unicode paths/argv, process and package/plugin, SDK; managed Vix upgrade remains blocked until implementation exists |
| Linux musl x86_64/ARM64 | Prior capability-specific build/host jobs documented in Phase 6 report | Not executed | Reconfirm targeted CLI/domain contracts if officially supported; keep separate from glibc guarantees |
| Android arm64-v8a/x86_64 | NDK cross-build capability evidence; no device runtime claimed | Not executed | Device/emulator runtime before runtime claims; preserve Android-specific Standard/Network restrictions |
| WASI Preview 2 | Capability-specific build checks only for selected components; no general host Process/Network claim | Not executed | Select host ABI/runtime and qualify per capability; no inference from cross-build |
| Windows ARM64 | No evidence in cited campaign | Not executed | Not supported/qualified until deliberately added and run |

For the eventual owner-authorized general qualification: run exact revision Debug/Release CLI suites; Standard standalone and installed/relocated SDK consumers; all six Domains' public consumer tests and applicable provider suites; ASan/UBSan/LSan on supported runtimes plus targeted TSan; CLI native and external build/test routes; plugin install/update/lease/removal and process control; signed distribution bootstrap/upgrade/rollback and SDK/plugin-preservation; native formatter metadata/replacement; Network lifecycle including the historical phase2d scenario; and terminal/NO_COLOR and child stream/status checks. Report skipped, unsupported and blocked cases independently. Full hosted release qualification is outside this audit.

## 11. Verification and final commits

The complete CLI test build used the existing `.vix/builds/phase6-cli` CMake configuration with tests enabled, GCC 13.3.0, C++20 warnings-as-errors and `/usr/bin/python3` 3.12.3. The final incremental build succeeded. Complete registered CTest suite: **109/109 passed**, zero skipped, zero failed, **221.59 seconds**, using permitted host execution. This includes the strengthened Build progress regression, retired-URI/helper non-invocation and `--` forwarding regression, complete CLI command contracts, diagnostics, dependency workflows, managed plugins, signed distribution/plugin-preservation integration and SDK discovery. Separately, all **15/15** example translation units passed syntax-only compilation with GCC 13.3.0, C++20, `-Wall -Wextra -Werror`, and include paths harvested from the existing canonical Debug compilation database. The pre-fix TCP client example failed on an unused label; the post-fix full example pass succeeded.

The first sandboxed full-suite attempt is retained as a blocked environment run, not a product qualification: 15/109 tests failed amid LeakSanitizer's explicit ptrace restriction, denied loopback sockets, and Git child/capture failures; the added URL argument test also had an over-specific working-directory assertion. That assertion was corrected to check only forwarded argv. The rerun outside those restrictions passed all 109 registered tests, including the genuine sanitizer and loopback fixtures. No assertion was weakened to hide a product failure.

The root's complete applicable Domain suite and installed/relocated SDK evidence are reused because no Standard, Domain or Engine source changed. The detailed Phase 6 record has local Linux canonical Debug, Release and ASan/UBSan/LSan suites at 46/46; hosted run 61 records 18/18 jobs with the platform-specific scope described above. These are revision-scoped prior results, not fresh tests of the CLI correction. The complete CLI suite itself executed sanitizer and process fixtures; no separate sanitizer-instrumented CLI rebuild was triggered by these changes, so no new whole-CLI sanitizer configuration is claimed.

Formatting follows the existing two-space Allman source style; no unrelated reformat was made. CLI/root `git diff --check`, shell `bash -n`, and the example C++20 syntax checks passed. Validated CLI implementation commit: `cdaa8978dce9bc7a0ffa41af99d24e2c22132fc6`. Engine remains `e0b711abe29dd711f2936a339ec1effac8609beb`; all other module revisions in the inventory are unchanged. The canonical audit report and example correction are committed locally on `next` after this CLI gitlink update. Root `.vix/` evidence is Git-ignored; CLI `.vix/` private artifacts remain untracked in the submodule and untouched. No hosted result is claimed for the audit correction.
