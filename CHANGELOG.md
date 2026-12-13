# Changelog

This file records changes to the current Vix platform. Earlier development history is preserved in the official website repository's source archive. Archived entries can describe implementations that are no longer part of Vix and should not be treated as current feature documentation.

## Unreleased

## 3.0.0

Vix 3.0.0 brings the Vix Standard, the Files, Process, Network, Concurrency, TLS, and HTTP Domains, and the native Toolchain into one versioned distribution.

The Toolchain builds and runs standalone C++ sources and native `vix.toml` projects. It supports Git and Registry dependencies with reproducible lockfiles, testing and development workflows, and structured diagnostics. External CMake projects and explicitly required CMake-config packages retain their compatibility route.

The initial official host archive targets Linux x86-64 GNU. Separately qualified target SDK archives cover Android arm64-v8a API 21, Android x86-64 API 21, and WASI Preview 2. Their platform toolchains are supplied separately. Windows and macOS source and SDK CI qualification does not imply a published host distribution for those systems.

The release includes SHA-256 inventories, GitHub provenance attestations, and Ed25519-signed release metadata. Verify the archives and signing key using the official Downloads page before installation.

Maintained public documentation is at [vixcpp.com/docs](https://vixcpp.com/docs). Earlier engineering records are archived in the website repository for review.
