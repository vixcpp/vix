# Vix 3 native Engine planner — December 10, 2026

Internal engineering record. This is a private development path, not a production backend migration.

## Revisions and scope

Starting root `f4954549d355f185e6d3ece156baf4d5f800ec33`, CLI `0ae5b4e92058c4aafb8f02d1e1b936534fb02222`, Engine `120e73505a09ebb3d08c20829c196efdf0a7f635`. Resulting revisions are recorded with the local commits and final turn report. The existing CLI `.vix/` and root compilation database were preserved. HTTP/TLS and the owner's Cgride repository were untouched.

## Implemented experimental path

`VIX_NATIVE_ENGINE_PLANNER=1` selects a native manifest planner for Build, Run, Dev and Test. The normal native generated-CMake route remains the default. The planner consumes the parsed `NativeProject` and produces structured `Engine::BuildTask` compile, archive and link tasks. The existing Engine owns dependency scheduling, bounded concurrency, structured process execution, interruption and task results. The CLI owns manifest interpretation, build-context selection and presentation. Run and Dev select one executable and its dependency closure; Test builds each selected manifest registration through the same planner.

This qualified subset supports package-free Linux GCC/Clang projects with executable, static, shared and interface targets; public/private include and definition propagation; internal target dependencies; a diamond dependency; repeated static archive ordering; SONAME and `$ORIGIN` shared-library loading; compiler-generated `-MD` dependency files; object-cache validation; temporary outputs and final artifact publication. Target tasks are planned from actual manifest targets. The operation uses the existing native build-state context with `native-engine` backend identity, so it cannot silently reuse a CMake artifact. Engine task starts drive real compile/link messages. A no-work message is emitted only when the plan has no tasks.

The CLI integration fixture creates a project in a path containing spaces. It restricts PATH to tools without CMake or Ninja, compiles and runs a multi-target graph, verifies an unchanged artifact inode/size/mtime on a warm build, changes a header and checks the resulting program value, executes Run and a registered Test, and starts Dev with the same plan. GCC and Clang runs passed as focused tests. An installed Vix Standard header consumer compiled and executed using the staged `dev-stage-f738bed7` SDK. The initial cold build was also manually traced with `strace -f -e execve`: only compiler, assembler, linker and archiver processes appeared; no CMake or Ninja invocation appeared. Static library inputs appeared in dependency order, including the repeated diamond archive. The persistent CTest fixture does not trace cold compilation because ptrace occasionally keeps Engine's captured process pipes open beyond its one-second descendant grace under parallel test load; Engine correctly rejects incomplete evidence.

## Cache and correctness boundary

The planner uses `-MD`, which includes system headers, rather than standalone `-MMD`. It validates the compiler depfile target, source and listed files, and ObjectCache hashes the dependency set. The planned command hash covers structured compiler arguments, and the build fingerprint includes compiler invocation identity, profile, sanitizer mode, project root and selected SDK prefix. Link signatures include their ordered inputs. A successful warm build retained the executable identity. Failed or cancelled Engine graphs discard temporary outputs. Compiler and link outputs are published only after all task outputs and compiler dependency files pass preflight.

This does not yet qualify include-search changes caused by newly appearing files, concurrent source mutation, cross-process publication races, SDK library/version changes, or every toolchain-system-header mutation. The planner rejects unsupported target configurations explicitly; there is no claim of complete incremental correctness.

## Missing production equivalence

The planner currently rejects `project.packages` and `packageUses` after lock verification. It does not translate materialized Git/Registry package targets, their package-scoped identities or CMake-config integration requirements into Engine tasks. The existing `PackageBuildGraph` validates and emits the locked graph directly as CMake text; it does not expose a backend-neutral resolved target graph. Extracting that resolved graph and sharing its verified package materialization is the next essential connection. Same-name package targets, transitive Git graphs, offline reuse and dependency revisions remain unqualified in this private path.

Installed SDK support is currently header-path support for Standard; there is no authoritative SDK usage metadata for Domain link dependencies. Domain, relocated SDK and HTTP-only link behavior remain unqualified for direct native compilation. C source, cross-compilation, macOS and Windows are unsupported in this private path. The production CMake backend remains required for these consumers and for external CMake projects.

No equivalent A/B/C benchmark is claimed for this increment. The planner's real manifest graph can support a matched comparison after package and SDK usage requirements are represented. Earlier handwritten A/B/C figures are research results and do not establish production migration readiness. Owner review is required before changing the production native default. After equivalence, remove generated-native CMake graph emission and native CMake configuration paths while retaining the external CMake adapter and exported SDK CMake package.

## Verification and installation

The independent Engine suite passed 21/21 with no sanitizer or ccache overrides. The final CLI suite result and any installation change are recorded in the final turn report. The active user-local development distribution at this point is `vix 3.0.0-dev.f738bed7`, resolved from `/home/softadastra/.local/share/vix/dev-stage-f738bed7/bin/vix`, SHA-256 `69bc2eec7a574abae02a9895c47bfb9c12dd1825557bb69ddf41c243f1bffa45`. The private planner has not been activated as the production default.
