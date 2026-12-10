# Vix 3 native package graph — December 10, 2026

Internal engineering record. The private Engine path is still experimental; production native projects retain generated CMake/Ninja.

## Starting point and implementation

Starting root `d113653be10d3eca1902522f937ff0a1083137dd`, CLI `1860d06879824221195d7dac1cfd8591633f5302`, Engine `52213eaa0a9d410db08bdd8aa00b1d9ad9591478`. Resulting revisions and distribution identity are reported with the local commits and final turn report.

The existing locked package acquisition block was extracted into one shared `prepare_locked_packages` operation. Production native configuration and the private Engine path now use the same lock verification, content store, Git/Registry acquisition and materialization rules. The existing `PackageBuildGraph` validation records resolved targets with locked package node IDs, source roots, package-scoped build identities and resolved target edges. Its CMake projection and the Engine planner consume these verified identities. The Engine planner converts the verified target records into one task graph without invoking CMake or Ninja. A referenced CMake-config export is rejected explicitly by the private planner.

The real Git-first workflow passed through the private path with packages `a` and `b` both declaring `helper` and `core`, a shared-library package, a transitive `leaf` package and diamond edges. It built and ran the selected executable, retained the artifact's inode/size/mtime on a warm build, reused cached locked materializations with Git unavailable from PATH, and rebuilt after a lock revision update changed the program result from 32 to 36. The private build environment contained compiler tools but no CMake or Ninja. Existing production Git/package workflows remained green.

The package graph is now retained as data, but validation and CMake text emission still share one function. Extracting a standalone backend-neutral resolver function is a remaining cleanup before production migration. The generated CMake output is computed in memory by the private path and is not configured or executed. Package-scoped identities use the locked node ID and local target name; they are not derived from repository basenames.

## SDK finding and owner decision

The installed SDK's authoritative CMake exports distinguish Standard, Files, Process, Network, Concurrency, experimental TLS, experimental HTTP and experimental HTTPS composition. Installed HTTP links Network and Standard without OpenSSL; TLS links Network, Standard and OpenSSL SSL/Crypto; HTTPS composes HTTP and TLS. Those properties establish the source for a packaging-time, versioned, relocatable usage manifest. The native manifest has no approved per-target SDK component selection syntax. A proposed minimal `[targets.sdk]` table with `private` and `public` component lists was sent for owner review. No public grammar or SDK metadata format was activated in this milestone. Native direct builds remain qualified for Standard headers only; the six Domain execution matrix and managed OpenSSL relocation remain open.

## Correctness, qualification and migration boundary

The package path uses the existing Engine scheduler and object cache, compiler `-MD` depfiles, temporary artifacts and final publication checks. Warm artifact identity and locked revision invalidation were observed in actual Git consumers. Newly appearing include candidates, concurrent source mutation, cross-process publication, SDK library/metadata invalidation and all Domain link closures still require qualification. Cross-compilation, macOS and Windows have not been tested. No equivalent A/B/C performance comparison is claimed until SDK usage and package planning reach the same target requirements as the production backend.

After final source changes, the complete CLI suite passed 112/112 in 98.68 seconds and the independent Engine suite passed 21/21 in 0.58 seconds, without leak-detection or ccache overrides. The private Git-first workflow and planner tests are included in the CLI suite. The root compilation database and CLI private `.vix/` remain preserved.

The production native backend remains unchanged. Migration requires SDK usage metadata, an approved component-selection contract, full Domain consumers, equivalent backend measurements, more cache and platform qualification, and owner review. After migration, native generated-CMake configuration and graph emission can be removed while retaining the external CMake adapter and installed CMake package exports.

## Follow-up: backend-neutral resolution

The locked graph now has a separate `resolve_package_build_graph` entry point. It validates the exact materialized packages, package contracts, revisions, target identities and target edges without producing backend configuration. The private Engine planner consumes this result. The production CMake generator renders its existing projection from the same resolved result. The resolver still validates CMake-config package declarations for production compatibility; referenced CMake-config exports remain unsupported by the private Engine planner. Focused graph, private planner and Git-first workflow tests passed. The complete CLI suite passed 112/112 in 100.29 seconds, and the Engine suite passed 21/21 in 0.60 seconds, with no sanitizer or ccache overrides.
