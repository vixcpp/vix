# Managed Vix distribution and upgrade

## Scope and revisions

This record covers the managed distribution bootstrap and the existing `vix upgrade`
flow. The starting revisions were canonical `b908cf34b49a5b0506e08fa419186ef0f1ea6288`,
CLI `897fe736290b7fd39e754811b75e60b07b536799`, and Engine
`e0b711abe29dd711f2936a339ec1effac8609beb`. The CLI changes below are local Linux
engineering work; they do not qualify a release or a non-Linux runtime.

## Existing architecture and changes

`UpgradeCommand` locates the running executable and its receipt, verifies whether the
installation is managed, and delegates release selection and installation to
`UpgradeRuntime`. The runtime uses the distribution-specific signed release metadata,
trust store, host selection, digest verification, `SafeTarGzExtractor`, versioned
directories, an activation abstraction, and a small installation receipt. This trust
path remains separate from Git package acquisition and plugin records.

The work in `modules/cli/src/distribution/Runtime.cpp` and
`modules/cli/src/commands/UpgradeCommand.cpp` adds the following safeguards:

- A per-installation interprocess lock serializes upgrades. POSIX validates a
  no-follow regular lock file, ownership, permissions, and link count before `flock`.
  The Windows source path uses a native handle and `LockFileEx`, but was not compiled
  or run on Windows in this environment.
- An upgrade rereads the receipt after acquiring the lock and uses the active version
  pointer as the authority. If a previous process switched the pointer but stopped
  before receipt publication, an already-current signed release reconciles the
  receipt to the active version.
- Stale staging and receipt-temporary data are retired only while holding that lock
  and after safety checks. New staging is removed on normal failure. A promoted
  version is removed after failed activation only if rollback succeeds; it is retained
  if rollback fails because it may still be active.
- Receipt reads are limited to 64 KiB and reject links/reparse points. Publication
  uses an exclusively created temporary file, file flush, and replacement. The
  upgrade path attempts to restore the previous activation if receipt publication
  fails.
- Bootstrap and upgrade require a regular `bin/vix`, `share/vix`, and executable mode
  on POSIX. Existing archive validation limits expanded data to 512 MiB and an
  individual file to 256 MiB. The supported archive format remains tar.gz.
- Existing versions are retained. This avoids deleting files that a running process
  may still need, but storage has no automatic quota or generation-retirement policy.

`vix upgrade` remains option-free. Manual/archive installations are refused, external
installations report their recorded owner, and managed receipts from a non-current
distribution generation fail closed. The implementation does not change release
selection, signature policy, or distribution-generation compatibility.

`modules/cli/src/CLI.cpp` now resolves the running executable using the native wide
Windows API on Windows and a canonical executable path on POSIX. When the executable
is inside a complete managed SDK layout, the CLI prepends that installation prefix to
the child process `CMAKE_PREFIX_PATH`, preserving the caller’s existing prefixes
after it. This makes generated native projects discover the SDK that belongs to the
selected Vix installation. Plain C++ projects without that layout are unaffected.

## Verification evidence

The focused distribution tests use a local fixture signing authority. They verify
signature and digest checks, a real local tar.gz passed through `SafeTarGzExtractor`,
artifact permissions and SDK files, activation rollback, invalid receipt size,
stale receipt reconciliation, staging cleanup, unsafe lock/temp links on POSIX,
and two concurrent upgrade calls (one upgrade and one already-current result, with a
single artifact fetch). A plugin activation-record marker outside the distribution
root remains byte-for-byte unchanged during the fixture upgrade.

`UpgradeCommandOwnershipTest.py` invokes the actual CLI for missing receipts,
archive/manual installs, an externally managed install, unsupported old-generation
receipts, and rejection of an extra `upgrade` option.

`UpgradeSdkDiscoveryTest.py` copies the actual CLI to a versioned installation path
containing spaces. It creates a synthetic SDK fixture beside that executable and a
decoy `CMAKE_PREFIX_PATH` SDK that fails if selected, clears `VIX_ROOT`, and runs
`vix new`, `vix build`, and `vix run --diagnostics=off`. The program prints
`selected-sdk: Hello, world!`, proving that the copied CLI selected its adjacent SDK
instead of the decoy. This validates discovery and use of the selected prefix; it does
not replace an end-to-end test with a full signed production SDK archive. Sanitizers
are disabled for this fixture because the test is about SDK selection, not sanitizer
runtime qualification.

The complete configured Debug CLI suite was built and run on Linux x86_64:

| Check | Result |
|---|---:|
| CLI build (`cmake --build build-ninja -j 4`) | Passed |
| Complete registered CTest suite | **108/108 passed**, 66.66 s elapsed |
| Focused distribution runtime test, 10 repetitions | **10/10 passed**, 0.07–0.12 s each; median 0.09 s |
| SDK discovery end-to-end regression | Passed; 1.41 s in the final complete run |

The first full suite attempt inside the restricted sandbox was not valid qualification:
loopback sockets were denied, ccache’s default directory was read-only, and the
LeakSanitizer subprocess tests reported that LSan does not work under the sandbox’s
ptrace environment. The complete suite was rerun with a writable ccache directory and
permitted local execution; all 108 tests passed. The 0.09 s distribution test is a
small deterministic local fixture using an in-process signed manifest source and
fetcher plus real digest/signature checks and real extraction. It is not a production
release download measurement. The fixture does not separate remote acquisition time
from other stages, so no Internet or production-upgrade speed claim is made.

## SDK and plugin independence

The SDK test proves adjacent-SDK selection for an isolated, relocated installation
path with spaces and verifies generated-project discovery, compilation, and runtime
output. It does not exercise a production signed release archive or a relocated
Windows installation.

The distribution runtime test verifies that upgrade does not mutate a plugin
activation record stored outside the distribution root. The full existing managed
plugin suite also passed as part of the 108-test run. Upgrade does not resolve project
dependencies, rewrite project files, rebuild plugins, or delete shared package
content. This is Linux evidence; it is not a claim that plugin executables were
requalified against every upgraded SDK or platform.

## Trust, activation, and recovery guarantees

- Release metadata still must pass the existing signature, schema, channel, host, and
  generation checks. The selected artifact must satisfy signed size metadata when
  present and its digest before extraction.
- Tar paths and entry kinds are validated by the existing safe extractor. This flow
  does not activate a failed fetch, digest check, extraction, or artifact validation.
- POSIX activation remains the existing versioned-directory plus `current` symlink
  replacement. Upgrade does not overwrite the running executable in place. A failed
  activation or receipt replacement attempts to restore the prior pointer.
- Concurrency is serialized by the installation lock; the test demonstrates two
  simultaneous callers against the fixture runtime.
- Temporary files and staging data are cleaned on ordinary error returns and stale
  staging is removed during a later locked invocation. Abrupt termination can leave
  staging or a newly promoted but inactive version until the next operation.
- File flush and atomic rename/replacement improve ordinary failure recovery, but do
  not establish power-loss durability or resistance to arbitrary concurrent mutation
  of installation paths.

## Unsupported capabilities and remaining qualification

- **Windows self-upgrade is unsupported.** `PosixInstallationActivator` explicitly
  rejects Windows activation and rollback. The CLI now explicitly refuses a current
  managed Windows receipt after ownership and generation checks instead of reaching
  the POSIX activation path. Windows receipt/path and lock code is source-only here;
  no MSVC compile, bootstrap, upgrade, SDK, or running-process test was available. A
  native Windows activation design and qualification remain required before claiming
  Windows managed self-upgrade.
- macOS was not available locally. POSIX code reuse is not native macOS qualification.
- Old version directories are retained; no safe generation reclamation policy or
  disk quota exists. Disk use may grow across upgrades.
- Cleanup after process termination by power loss or forced kill is best effort and
  deferred to a later operation. There is no claim of immediate cleanup.
- Artifact acquisition is bounded by the existing implementation, but there is no
  hard installer memory or disk quota. Local fixture timings do not model HTTPS,
  DNS, mirrors, or production release services.
- No production release endpoint or credentials were contacted, and no release was
  published.

## Relevant files

- `modules/cli/src/distribution/Runtime.cpp`
- `modules/cli/src/commands/UpgradeCommand.cpp`
- `modules/cli/src/CLI.cpp`
- `modules/cli/include/vix/cli/distribution/Distribution.hpp`
- `modules/cli/tests/DistributionRuntimeTests.cpp`
- `modules/cli/tests/UpgradeCommandOwnershipTest.py`
- `modules/cli/tests/UpgradeSdkDiscoveryTest.py`

## Native activation and selected-SDK follow-up (2026-12-08)

This follow-up started from canonical `c30446b5bcd80b7738f69884794a2fc66675db8a`
and CLI `bf660e0a1118b9bd3b21477392079b086008591d`.

### Confirmed correction: selected SDK in a reused build context

A focused regression reproduced a real SDK handoff defect. A native project built
with one versioned Vix executable retained the previous installation's `Vix_DIR`
when a second Vix version was used in the same project build directory. CMake's
`Vix_DIR` cache entry outranked the newer installation's `CMAKE_PREFIX_PATH`, so a
build could consume headers and package metadata from a different Vix version than
the selected executable.

The CLI now exports `VIX_SELECTED_SDK_PREFIX` when it identifies a complete adjacent
SDK. Generated native CMake records that prefix as Vix-owned cache state and updates
`Vix_DIR` when it still matches the previously recorded Vix-owned value. If a caller
has selected a different `Vix_DIR`, generated configuration preserves it. The
native build-context digest includes the selected SDK prefix so a changed installation
causes CMake reconfiguration without discarding the build directory.

`UpgradeSdkDiscoveryTest.py` now verifies all three cases in one project with a path
containing spaces: Vix version one selects SDK one; version two replaces only the
previous Vix-owned cache selection and runs against SDK two; an explicitly changed
external `Vix_DIR` remains selected. The test uses synthetic SDK markers and the
actual CLI/build flow. It is an SDK-selection regression, not a signed-distribution
installation test.

### Platform review and explicit gaps

The POSIX activation implementation uses the existing versioned directory plus
`current` symlink and same-filesystem rename. Its locking and no-follow checks are
compiled only through POSIX branches. The code uses APIs available on macOS
(`flock`, `O_NOFOLLOW`, `fsync`, symlink creation, and POSIX rename replacement), and
the distribution paths remain relative to the selected version directory. A path
with spaces is now included in the POSIX activation regression. This establishes
Linux behavior and prepares the same fixture for macOS; it does not establish native
macOS behavior, macOS permissions, SDK discovery, or either macOS architecture.

Windows remains unimplemented for managed bootstrap and self-upgrade. The checked-in
installer still rejects Windows; `default_managed_vix_home()` and executable exposure
still reject Windows; the activator returns an explicit unsupported error. No
launcher, active-version record, registry PATH handling, or Windows generation
activation was added. The host has no MSVC, Windows SDK, MinGW, or Windows runtime, so
there is no way in this environment to compile, link, or verify Unicode argument
forwarding, DLL locking, reparse-point handling, console interruption, or receipt
recovery. This is a concrete implementation and qualification blocker, not a claim
that Windows is merely untested. No unsafe replacement fallback was introduced.

Old version directories continue to be retained. No safe process/SDK lease protocol
exists to prove that a generation is no longer needed by a running process or build;
age is insufficient evidence. Plugins, shared package content, and unrelated user
files are not reclaimed. Storage may grow across upgrades. Abnormal termination may
leave staging or inactive version data for later inspection/cleanup. No power-loss or
arbitrary concurrent filesystem mutation guarantee is made.

### Distribution and plugin lifecycle evidence limits

The existing distribution regression suite verifies real signature and digest checks,
a real safe tar.gz extraction, permissions and SDK layout checks, activation rollback,
recovery, and serialized concurrent upgrade operations. Its end-to-end archive fixture
still uses a synthetic executable. A separate local probe staged the actual built Vix
CLI and the actual SDK produced by `cmake --install build-ninja --prefix <temporary-prefix>`
under a versioned installation path containing spaces. Through the staged managed
entry symlink, the real commands `vix new`, `vix build`, and `vix run` succeeded.
This verifies use of the packaged SDK by the actual executable and path handling, but
the probe manually staged files and did not exercise signed acquisition, receipt
publication, or activation.

No local signed archive containing the actual Vix binary and complete packaged SDK
was installed through the distribution runtime in this follow-up. Therefore project
creation/build/run after a real signed-fixture bootstrap and upgrade remains unverified
as an integrated distribution path.

The existing test confirms an upgrade leaves a plugin activation marker outside the
Vix installation tree unchanged, and the managed-plugin end-to-end suite independently
passes. An actual plugin executable was not invoked on both sides of a real distribution
upgrade in this follow-up. Plugin survival through an actual upgraded installation is
therefore not newly qualified here.

### Verification for this follow-up

- `vix_cli` and `vix_cli_distribution_runtime_tests` Debug build: passed with GCC 13.3.0
  and the configured C++20 warnings-as-errors settings.
- Focused CTest (`vix_cli_native_package_build_graph_tests`,
  `vix_cli_distribution_runtime_tests`, `vix_cli_upgrade_sdk_discovery`): **3/3 passed**
  (3.08 seconds total).
- Complete configured CLI CTest suite, Linux x86_64, permitted local execution:
  **108/108 passed**, 166.52 seconds.
- The initial sandboxed full-suite attempt passed 97/108. Failures included LSan's
  explicit “does not work under ptrace” fatal error, denied loopback sockets, and Git
  child launch failures. Two additional CLI-contract failures in that attempt passed
  in the permitted rerun. The sandbox result is not counted as product qualification.
- POSIX activation path-with-spaces test passed as part of the focused and complete
  Linux runs. It remains pending execution on macOS ARM64 and x86_64.
- No Windows or macOS compilation/link/runtime result is available. No native
  cross-platform claim is made.

The correction and Linux verification do not close the requested Windows activation,
macOS native qualification, actual signed-artifact integration, or running-plugin
preservation gates. These remain explicit blockers for this distribution task.
