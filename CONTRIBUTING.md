# Contributing to Vix

Vix is a C++ programming platform. Contributions should preserve its explicit contracts, resource ownership, diagnostic evidence, and compatibility guarantees. Please read the [Code of Conduct](CODE_OF_CONDUCT.md) and [Security Policy](SECURITY.md) before contributing.

## Find the responsible repository

The root repository contains the Standard, Domains, assembly and qualification infrastructure. The CLI and Engine are independent repositories pinned as submodules under `modules/`; their authoritative integration branches are `main`. Public documentation is maintained in the [website repository](https://github.com/vixcpp/vixcpp.github.io). Choose the repository that owns the behavior being changed rather than duplicating an implementation elsewhere.

The root integration branch is `next` until a release is prepared. Do not change a submodule pin to an unpublished or unqualified commit. A change to the CLI or Engine should be validated in that module first, then pinned and qualified in the root.

## Public semantic changes

Changes to foundational public semantics use the [Vix Evolution Proposal process](veps/README.md). Anyone may propose one. A bug fix or internal refactor does not require a VEP when the documented contract remains intact. Discuss a proposal publicly before requesting a semantic decision; report vulnerabilities through [SECURITY.md](SECURITY.md) instead. Published compatibility and maintenance policy is on [vixcpp.com](https://vixcpp.com/docs/project/).

## Build and test

Use a compatible C++20 compiler and the dependencies described by the current CMake configuration. A representative Linux root build is:

```sh
git clone --recurse-submodules https://github.com/vixcpp/vix.git
cd vix
git switch next
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

The complete CI matrix contains additional compiler, sanitizer, platform, installed SDK, and relocation checks. Run focused tests during development and the relevant complete suite before proposing a merge. Preserve strict warnings and security assertions; do not disable a failing test to obtain a green result.

A useful change explains the behavior, the evidence behind it, the tests run, and compatibility or deployment effects. Performance claims require reproducible workloads and raw measurements. The initial benchmark method is in [benchmarks](benchmarks/README.md).

## Documentation and reports

Keep public explanations in the official website repository. Specifications state required behavior; proposals and technical reports must retain their status and evidence. Internal implementation comments and tests remain with their code. If a change alters public behavior, update the relevant website documentation in the same campaign or record the remaining documentation work explicitly.

Do not include credentials, private keys, user data, generated build artifacts, or local package caches in a commit. Report vulnerabilities privately using the [Security Policy](SECURITY.md).
