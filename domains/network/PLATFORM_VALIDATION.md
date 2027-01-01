# Network platform validation

This document records source-level provider selection and the verification
needed before any platform is called supported. Source selection is not a
verification result.

## Android / Termux

The Android NDK selects the Linux-family provider, using Bionic's socket APIs
and the kernel `epoll`, `eventfd`, and `accept4` interfaces. The implementation
uses no GNU-libc-only API. The minimum supported NDK platform is Android API
21, and the configured ABI must be `arm64-v8a` or `x86_64`. Engine validates
the selected NDK target and rejects incompatible configurations instead of
silently falling back to the host toolchain.

Cross-compile the registered Network targets in a prepared native qualification
workspace. This operation directory contains verified sources, a locally built
reference Seed and the explicitly supplied local dependencies:

```sh
qualification=/absolute/path/to/prepared/native-operation
toolchain="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64"
triple=aarch64-linux-android21
python3 -B scripts/native_qualification.py compile-tests \
  --directory "$qualification" --pattern network:: --profile debug \
  --triple "$triple" --compiler "$toolchain/bin/$triple-clang++" \
  --c-compiler "$toolchain/bin/$triple-clang" \
  --sysroot "$toolchain/sysroot" --jobs 2
```

Repeat with `triple=x86_64-linux-android21`. Select the NDK prebuilt directory
for the actual build host; the example above uses Linux x86-64. Compilation
and linkage do not demonstrate Android execution. The evidence logs report
the published target artifacts; inspect their architecture before deploying
them to a compatible authorized Android emulator or device.

For example, set the following variables to the three actual published paths
and deploy them to `/data/local/tmp/vix-network`:

```sh
adb shell mkdir -p /data/local/tmp/vix-network
adb push "$public_consumer" /data/local/tmp/vix-network/public-consumer
adb push "$transport_contract" /data/local/tmp/vix-network/transport-contract
adb push "$continuations_lifecycle" /data/local/tmp/vix-network/continuations-lifecycle
adb shell chmod 755 /data/local/tmp/vix-network/public-consumer \
  /data/local/tmp/vix-network/transport-contract \
  /data/local/tmp/vix-network/continuations-lifecycle
adb shell /data/local/tmp/vix-network/public-consumer
adb shell /data/local/tmp/vix-network/transport-contract
adb shell /data/local/tmp/vix-network/continuations-lifecycle concurrent-startup
adb shell /data/local/tmp/vix-network/continuations-lifecycle drain-on-process-exit
```

For native Termux validation, configure and run the tests on-device rather than
cross-running a target binary on the build host. With a compatible locally
built Vix and its declared dependencies available, run from the Vix workspace:

```sh
vix test network:: --backend native --dir "$VIX_SOURCE" --fail-fast
```

Run the `--ipv6-only` transport test separately where the device enables IPv6
loopback. A capability-specific skip is not evidence that IPv6 passed. Repeat
runtime tests on both ABIs; a cross-compile alone does not establish Bionic,
emulator, or Termux runtime behavior.

## WASI and browser WebAssembly

The source-level wasi-libc Preview 2 provider and cooperative poll adapter are
now described in [`WASI_P2_INTEGRATION.md`](WASI_P2_INTEGRATION.md). They are
selected only for the pinned `wasm32-wasip2` target and are not yet compiled or
runtime verified. Emscripten and Preview 1 remain unsupported.

WASI Preview 1, WASI 0.2 Component Model interfaces, and emerging WASI 0.3
interfaces must not be treated as interchangeable. Browser WebAssembly
remains unsupported for arbitrary raw TCP. Provider implementation and test
registration do not establish successful compilation or host-runtime behavior.

## Required verification matrix

| Platform                     | Build evidence                                                     | Runtime evidence required                                                                             |
| ---------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------- |
| Linux x86_64, glibc          | Native build and registered public/transport/lifecycle tests       | Native loopback suite                                                                                 |
| Linux ARM64, glibc           | Native ARM64 build, or cross-build plus ARM64 runner               | Native ARM64 loopback suite; cross-build alone is insufficient                                        |
| Linux x86_64 and ARM64, musl | Build with musl toolchain for each architecture                    | Execute in matching musl environment                                                                  |
| Android `arm64-v8a`, API 21+ | NDK cross-build of library and registered consumer/transport tests | Emulator/device runtime plus Termux validation                                                        |
| Android `x86_64`, API 21+    | NDK cross-build of library and registered consumer/transport tests | x86_64 emulator/device runtime                                                                        |
| macOS x86_64                 | Native build and all registered Network tests                      | Native TCP, cancellation, deadline, shutdown suite                                                    |
| macOS Apple Silicon          | Native ARM64 build and all registered Network tests                | Native TCP and lifecycle suite                                                                        |
| Windows x86_64, MSVC         | Native build and all registered Network tests                      | Native Winsock transport, race, wakeup, and lifecycle suite                                           |
| Windows ARM64, MSVC          | Native ARM64 build and all registered Network tests                | Native ARM64 Winsock runtime suite                                                                    |
| WASI Preview 2              | Native `wasm32-wasip2` registrations; actual build still required   | Pinned SDK/Wasmtime public, denied-capability and loopback tests                                       |
| Browser WebAssembly          | Unsupported                                                        | No raw-TCP claim or verification                                                                      |

For every native CI entry, run the exported public-consumer test and all
provider-appropriate transport/lifecycle tests. Keep IPv6 capability checks
separate and report skips distinctly. Cross-compilation, emulation, and native
execution must be reported as different evidence classes.
