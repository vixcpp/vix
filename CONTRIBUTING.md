# Contributing to Vix

Vix is a C++ programming platform. Contributions should preserve its explicit contracts, resource ownership, diagnostic evidence, and compatibility guarantees. Please read the [Code of Conduct](CODE_OF_CONDUCT.md) and [Security Policy](SECURITY.md) before contributing.

## Find the responsible repository

The root repository contains the Standard, Domains, assembly and qualification infrastructure. The CLI and Engine are independent repositories pinned as submodules under `modules/`; their authoritative integration branches are `main`. Public documentation is maintained in the [website repository](https://github.com/vixcpp/vixcpp.github.io). Choose the repository that owns the behavior being changed rather than duplicating an implementation elsewhere.

The root integration branch is `next` until a release is prepared. Do not change a submodule pin to an unpublished or unqualified commit. A change to the CLI or Engine should be validated in that module first, then pinned and qualified in the root.

## Build and test

Use a compatible C++20 toolchain and the providers declared in `vix.toml`.
The internal build uses Engine through Seed or the development CLI. From a
prepared source distribution, use its generated system-toolchain entrypoint;
it does not require an installed Vix, CMake, Ninja, Git or Python.

For a Git checkout, the maintainer preparation helpers require Git and Python
3.11+. The authenticated reference below is specifically GNU/Linux x86-64 with
GCC 13 and a `/usr` tool root; it is not a universal foreign-host recipe:

```sh
git clone --recurse-submodules https://github.com/vixcpp/vix.git
cd vix
git switch next
python3 -B scripts/bootstrap_reference_seed.py --repository . \
  --reference bootstrap/reference/linux-x86_64-gcc13 \
  --output /tmp/vix-reference-seed --tool-root system=/usr
/tmp/vix-reference-seed/vix-seed . --target bootstrap::seed --profile release --jobs 2
```

Preparation rejects an existing output rather than replacing it. The verified
reference Seed builds the current Seed; the build result reports its artifact
path. Full CLI/SDK builds also need the matching local OpenSSL provider declared
in `third_party/openssl/vix.toml`, with the provenance and upstream license in
that directory. Provider preparation is explicit and target-specific; no
compiler or dependency is downloaded during native manifest loading/building.

With the development CLI and prepared dependencies, use the root workspace:

```sh
vix build cli::cli --backend native -r
vix build cli::installer --backend native -r
vix build cli::release-tool --backend native -r
vix test engine:: --backend native --fail-fast
vix test cli:: --backend native --fail-fast
```

CMake remains supported for external projects, independently prepared library
packages and installed SDK consumers. Compatibility metadata is generated from
native models; owner CMake source lists are not a second internal authority.

The complete CI matrix contains additional compiler, sanitizer, platform, installed SDK, and relocation checks. Run focused tests during development and the relevant complete suite before proposing a merge. Preserve strict warnings and security assertions; do not disable a failing test to obtain a green result.

A useful change explains the behavior, the evidence behind it, the tests run, and compatibility or deployment effects. Performance claims require reproducible workloads and raw measurements. The initial benchmark method is in [benchmarks](benchmarks/README.md).

## Documentation and reports

Keep public explanations in the official website repository. Specifications state required behavior; proposals and technical reports must retain their status and evidence. Internal implementation comments and tests remain with their code. If a change alters public behavior, update the relevant website documentation in the same campaign or record the remaining documentation work explicitly.

Do not include credentials, private keys, user data, generated build artifacts, or local package caches in a commit. Report vulnerabilities privately using the [Security Policy](SECURITY.md).
