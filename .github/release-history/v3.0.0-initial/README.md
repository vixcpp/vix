# Initial Vix 3.0.0 publication: superseded evidence

This historical record is not an active distribution source. The initial Linux-only publication was superseded by the complete five-host Vix 3.0.0 release. The software version did not change. Existing downloaded files retain their original bytes and can be checked against the digests below and the archived signed manifest.

- Original release URL: https://github.com/vixcpp/vix/releases/tag/v3.0.0
- Original publication time: 2026-12-14T04:15:55Z
- Original tag object: `30fe5bdb4e3258b83f45d6383316f0cf82cd531d`
- Original root revision: `fa7bbb0153c202f32dbd1630473c537d0ac762c8`
- Original pinned CLI revision: `ce8e3498f4e5565a277138705fa33293d43ab9d0`
- Original signed sequence: `192`
- Original provenance: https://github.com/vixcpp/vix/actions/runs/49205003335
- Production release key ID: `vix-release-2026-01`
- Production Ed25519 public key (hex): `1deb80c4346d314805a785126b99471caacd1d052860dd1b21d34bce265a32eb`

The replacement was published on 2026-12-14T23:23:00Z from root revision `53e3ca96b8f89355fa272e1c937568025de93f05` and pinned CLI revision `076a8be52e91219d7ed5425770acf73f28750440`. Its signed sequence is 193. The [replacement qualification](https://github.com/vixcpp/vix/actions/runs/49364789122) and [protected publication](https://github.com/vixcpp/vix/actions/runs/49418394807) record the transition. The current release contains five complete native archives and one authoritative signed manifest. The original asset names and hashes below remain evidence for copies downloaded before the correction.

The original `release-manifest.toml` and `release-signature.toml` are retained here verbatim. They were verified against the configured public Ed25519 release authority before retirement. `SHA256SUMS` and `release-build-info.toml` are also verbatim copies. The table includes every original asset, including auxiliary evidence.

| Original asset | Bytes | SHA-256 |
|---|---:|---|
| `release-build-info.toml` | 300 | `14fa16f12cbe57d4629782b7ad146973cd61cde935d2b27cbe0ba8280745adb1` |
| `release-manifest.toml` | 1415 | `81a09b94a052e02a3ff76818ad484e05f504ef0e5281d4aa536caa507ad3a342` |
| `release-signature.toml` | 207 | `4e62b3ff2655f6fa215b5072bd64fdddf39546a4a74af64df77c325a998ae3c2` |
| `runtime-dependencies-ldd.txt` | 1699 | `76dc0d52191206d5e1e8382d7c1e864ccef9feac184825f40d1bde8ee3ad48bb` |
| `runtime-dependencies-readelf.txt` | 5862 | `b942e86512df2b0d3a30130002583aba68ce56b803211a598ed6a83439a68106` |
| `SHA256SUMS` | 300 | `6f4b962305852814caeb8e916eb76e6330997678150a859fab3b0e84f0f05d1e` |
| `staged-runtime-check.txt` | 1488 | `fd3f930c2bc427aa9c4758dc5bced5474d2b67695da8cc2aa3fe925c9c28c5dd` |
| `vix-installer-x86_64-linux-gnu-3.0.0.tar.gz` | 4959116 | `5c62d9fae4a396d3e70cd6109f47adb38d2367facf0855ce31ea3eebea03b859` |
| `vix-sdk-android-arm64-v8a-api21-3.0.0.tar.gz` | 2755551 | `fe531da894ada11379512a63e1c4005f12b74d1f1753977d907a5764605ce97a` |
| `vix-sdk-android-arm64-v8a-api21-3.0.0.tar.gz.sha256` | 111 | `2a6ae6be65be43c1db491a3236fccc9fafbb2df368e651941e1169089b6cd8b8` |
| `vix-sdk-android-x86_64-api21-3.0.0.tar.gz` | 2608828 | `83615873e56089e99990da24970a4bdef98d06257ad2eceed4a5cb4efb1c7aec` |
| `vix-sdk-android-x86_64-api21-3.0.0.tar.gz.sha256` | 108 | `16e9d0459b1f8f3e5556a07fb7fb3750e7f820f4a1838be4aad4be97bbebf896` |
| `vix-sdk-wasm32-wasip2-3.0.0.tar.gz` | 736023 | `97ccdce9f9a07da60f9d2f7d59b65c7f393fbbc7550f9e9c25238fd99961207f` |
| `vix-sdk-wasm32-wasip2-3.0.0.tar.gz.sha256` | 101 | `b6861443ad65ec00b30597011c110ab884c4c2f2461afcee754305f158becd61` |
| `vix-x86_64-linux-gnu-3.0.0.tar.gz` | 12681469 | `20871d7d4c9bff404e77bd2e18520cfb778785a870cf4e5076a74f9fe62bd260` |

Original release notes:

Vix 3.0.0 brings the Vix Standard, the Files, Process, Network, Concurrency, TLS, and HTTP Domains, and the native Toolchain into one versioned distribution.

The Toolchain builds and runs standalone C++ sources and native `vix.toml` projects. It supports Git and Registry dependencies with reproducible lockfiles, testing and development workflows, and structured diagnostics. External CMake projects and explicitly required CMake-config packages retain their compatibility route.

The initial official host archive targets Linux x86-64 GNU. Separately qualified target SDK archives cover Android arm64-v8a API 21, Android x86-64 API 21, and WASI Preview 2. Their platform toolchains are supplied separately. Windows and macOS source and SDK CI qualification does not imply a published host distribution for those systems.

The release includes SHA-256 inventories, GitHub provenance attestations, and Ed25519-signed release metadata. Verify the archives and signing key using the official Downloads page before installation.

Maintained public documentation is at [vixcpp.com/docs](https://vixcpp.com/docs). Earlier engineering records are archived in the website repository for review.
