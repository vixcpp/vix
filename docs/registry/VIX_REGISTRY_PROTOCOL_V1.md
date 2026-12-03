# Vix Registry Protocol v1 (current-generation reconstruction)

Status: implementation-derived protocol specification; not yet a frozen interoperability standard.

This document describes the wire and data formats implemented by the current-generation CLI. It does not grant any Registry special status. `vix` is an ordinary logical Registry ID. Implementations must use the configured Registry ID, endpoint, authority ID, and trust key; the CLI has no built-in official endpoint or key.

Normative terms in this reconstruction describe behavior required by the current reader/writer implementation. Items marked **underspecified** are not safe to guess in an independent production implementation and require a future protocol decision.

## 1. Identity and package contract

A Registry release identity is `(registry-id, publisher, package-name, version)`. Registry ID is part of identity; the endpoint is configuration and is not embedded in the lock identity. Registry IDs, publisher names, and package names must satisfy the current CLI validators. A release version is canonical SemVer `major.minor.patch[-prerelease]`; metadata parsing rejects a version whose parse-and-render form differs from its input.

A publishable package has a format-1 `vix.package.toml`, including a `[package]` table with `source = "registry"`, `registry`, `publisher`, `name`, and `version`; a supported `[integration]`; at least one `[[exports]]`; and valid dependency declarations. The exact field rules are those in the current CLI's `parse_package_contract_text` and `validate_package_contract`. The submitted `contract_toml` is the CLI's canonical serialization of that parsed contract. The package tree must satisfy the path, symlink, and export validation performed by the CLI. No Git repository, tag, or commit is required.

The contract's identity must equal the top-level submission identity. An authority must reject disagreement rather than choosing one representation.

## 2. Canonical package content (P10O)

The content object is a byte sequence. SHA-256 is computed over the entire sequence and represented as `sha256:` followed by 64 lowercase hexadecimal digits. It is not a hash of a compressed archive.

The canonical byte grammar is:

```text
VIX-PACKAGE-CONTENT-v1\n
entry-count=<canonical unsigned decimal>\n
```

Each entry follows in bytewise ascending order of its UTF-8 relative path:

```text
entry\n
path=<UTF-8 byte length>:<path bytes>\n
type=4:file\n
executable=1:0\n                 # or executable=1:1\n
content=<canonical unsigned decimal byte length>:<raw file bytes>\n
```

or, for a supported symlink:

```text
entry\n
path=<UTF-8 byte length>:<path bytes>\n
type=7:symlink\n
target=<UTF-8 byte length>:<relative target bytes>\n
```

Lengths count bytes, not Unicode code points. Raw file content may contain any byte, including NUL and LF; the terminating LF is after exactly the declared number of content bytes. Paths are normalized relative UTF-8 paths and may not be empty, absolute, contain `.`/`..` or empty path segments, duplicate another entry, or make a leaf an ancestor of another entry. Symlink targets must be relative UTF-8 and remain inside the package root. Directories, special files, and unsupported entry types are not represented. File executable state is one boolean; other mode bits, ownership, timestamps, and empty directories are not represented.

Frozen implementation test vectors:

| Tree | P10O bytes / digest |
|---|---|
| Empty tree | `VIX-PACKAGE-CONTENT-v1\nentry-count=0\n`; `sha256:9b059bd13a4a359dbbe59af8a5f21e7cbad75537d026f3d596552340ff15ee6e` |
| `README.md` containing `hello\n`, non-executable | `VIX-PACKAGE-CONTENT-v1\nentry-count=1\nentry\npath=9:README.md\ntype=4:file\nexecutable=1:0\ncontent=6:hello\n\n`; `sha256:d633ec17ea4a23eb01253549ffee6864784f3cf934ba30c809bbd08ecaefe6b3` |

## 3. Publication submission

The publisher configuration selects an HTTPS base endpoint by the package's Registry ID and names an environment variable containing a bearer token. Current format-1 publisher configuration is:

```toml
format = 1

[registries.corp]
endpoint = "https://packages.example.invalid/v1"
token_env = "CORP_VIX_PUBLISH_TOKEN"
```

The endpoint must be HTTPS; trailing slashes are removed before appending `/packages`. The CLI sends one `POST {endpoint}/packages`, with TLS peer and host verification enabled and redirects disabled. The JSON request fields are:

```json
{
  "protocol": "vix-package-publication-v1",
  "registry": "corp",
  "publisher": "acme",
  "package": "widget",
  "version": "1.2.3",
  "contract_toml": "...canonical format-1 package contract...",
  "content_id": "sha256:<64 lowercase hex>",
  "content_p10o_base64": "<standard base64 of exact P10O bytes>"
}
```

The CLI sets `Authorization: Bearer <token>`, requests JSON, and performs no retry. A 2xx response must contain a JSON object with a recognized `status`. Recognized application statuses include `accepted`, `already_exists_same_content`, `unauthorized`, `invalid_package`, `content_mismatch`, `version_conflict`, and generic Registry error; only the first two are successful outcomes. This means the current writer can represent digest mismatch as a 2xx application-level failure, an unusual but implemented response path. HTTP 409 is treated as idempotent success only if its JSON status is exactly `already_exists_same_content`; otherwise it is a version conflict. Other non-2xx responses are classified by HTTP status (401/403 unauthorized, 400/422 invalid package, 5xx Registry error); their response JSON is not used by the client. Exact HTTP status assignment for every non-409 error is not fully frozen by the writer.

The authority must authenticate and authorize the publisher for the requested namespace, parse and validate the package contract, verify identity agreement, decode and validate P10O, and recompute its SHA-256 before acceptance. For `(registry,publisher,package,version)`, an identical digest is idempotent; a different digest is an immutable-version conflict. The protocol does not prescribe account, token issuance, namespace transfer, or revocation mechanisms.

**Success boundary:** current CLI success means the configured endpoint returned a recognized acceptance status. It does not independently prove that the version has been indexed, is discoverable, or can be installed. End-to-end publication status is therefore authority-defined and not currently represented by a separate publication-state API.

## 4. Read-side metadata and signed head

Each configured Registry has an `id`, `authority-id`, and ordered `locations`. Trust configuration separately maps an authority ID/key ID to an Ed25519 public key (32 raw public-key bytes represented as 64 hex characters). Current format-1 consumer configuration is:

```toml
format = 1

[[registry]]
id = "corp"
authority-id = "corp-root"
locations = ["https://packages.example.invalid/v1"]

[[trusted-key]]
authority-id = "corp-root"
key-id = "2026-01"
algorithm = "ed25519"
public-key = "<64 hex characters>"
```

Registry metadata reads may use HTTPS or a local `file://` mirror. The current installer derives content locations from the same ordered `locations`; a separate content-location field is not accepted by the current config parser.

The reader requests these paths relative to each location base:

```text
metadata/v1/registries/{registry-id}/head.toml
metadata/v1/registries/{registry-id}/snapshots/{sequence}/sha256/{snapshot-hex}/snapshot.toml
metadata/v1/registries/{registry-id}/snapshots/{sequence}/sha256/{snapshot-hex}/publishers/{publisher}/packages/{package}.toml
objects/sha256/{first-two-hex}/{remaining-62-hex}
```

`head.toml` is format 1 with exactly `format`, `registry-id`, positive `sequence`, `snapshot-digest`, `authority-id`, `key-id`, and hex `signature`. Unknown keys are rejected. The signature is Ed25519 over the following byte-exact payload, with decimal lengths/counts rendered without leading zeroes. Define `F(n,v)` as UTF-8 `decimal-byte-length(n):n decimal-byte-length(v):v` with no separator between those two encoded values. Define `N(n,i) = F(n, canonical-decimal(i))`. The payload is:

```text
VIX-REGISTRY-HEAD-v1\n + N("format",1) + F("registry-id",registry-id)
 + N("sequence",sequence) + F("snapshot-digest",snapshot-digest)
 + F("authority-id",authority-id) + F("key-id",key-id)
```

The prefix includes its final LF; encoded fields have no separators or trailing LF. For example `F("format","1")` is `6:format1:1`. The signature is hex decoded to exactly 64 Ed25519 signature bytes. The configured authority/key must verify it.

The snapshot digest is SHA-256 over this direct concatenation:

```text
VIX-REGISTRY-SNAPSHOT-v1\n + N("format",1) + F("registry-id",registry-id)
 + N("sequence",sequence) + N("package-count",package-count)
```

followed by one pair-sorted package entry per `(publisher, package-name)`, each encoded as:

```text
F("publisher",publisher) + F("package-name",name) + F("observation-digest",digest)
```

The prefix is included once, and field encodings concatenate directly. The snapshot TOML is format 1 containing `registry-id`, `sequence`, and a `packages` array sorted strictly by publisher then package name. Its array elements contain exactly publisher, package-name, and observation-digest. The client recomputes the canonical digest and rejects identity, order, duplicate, unknown-field, or digest mismatches.

The package observation TOML is format 1 with registry ID, sequence, snapshot digest, publisher, package name, and `[[releases]]` entries containing version, content ID, and the serialized package contract. Its observation content digest is computed over the parsed release semantics, not raw TOML whitespace. Releases must bind to the query identity and validate as package contracts. The exact semantic encoding uses the same `F`/`N` functions above and is implemented by `registry_observation_content_digest` in `RegistryMetadataSource.cpp`.

The byte sequence starts `VIX-REGISTRY-OBSERVATION-CONTENT-v1\n`, then encodes format, registry ID, sequence, publisher, package name, release count, and each release in the metadata array order. Each release encodes its registry, publisher, package, version semantics, content ID, and contract semantics. Version semantics are `N("major",major) + N("minor",minor) + N("patch",patch) + F("prerelease",prerelease-or-empty)`. Contract semantics encode format, identity-source and identity fields, version semantics, dependency count and dependencies in declared order, integration semantics, then export count and exports in declared order. A Registry dependency encodes alias, source=`registry`, registry, publisher, package, version-kind (`exact` or `compatible`), and version semantics. A Git dependency encodes alias, source=`git`, normalized repository, repository-root (`true`/`false`), revision-kind (`commit`, `tag`, or `branch`), and revision string. Native Vix integration encodes `integration=native-vix`, include-root count and roots in order; CMake integration encodes `integration=cmake-config:<config-name>`. Each export encodes name and its mapped project target or CMake target. All values are length-prefixed using `F`; no whitespace or separators are inserted. These field names/order and source-defined semantic values are frozen by the current implementation, not by a separately versioned schema document.

Observation conformance vector: Registry `vix`, publisher `demo`, package `widget`, sequence `1`, one release `1.2.3`, content ID `sha256:` followed by 64 lowercase `b` characters, and this contract:

```toml
format = 1
[package]
source = "registry"
registry = "vix"
publisher = "demo"
name = "widget"
version = "1.2.3"
[integration]
type = "native-vix"
include-roots = ["include"]
[[exports]]
name = "core"
project-target = "core"
```

must produce observation content digest `sha256:37067150a2e6f21d139c43680d47aa94d61ae28ceb8713a1f11d1a830bdb012f`. The byte-level semantic field order is the field order in `registry_observation_content_digest` and its helpers in `RegistryMetadataSource.cpp`; the CLI regression test freezes this vector. The snapshot's observation digest binds the package document; the signed head binds the snapshot digest.

Snapshots and package observations are immutable and addressed by sequence plus digest. A publisher should write every immutable P10O object and metadata object before atomically replacing the mutable `head.toml`. Readers reject missing/malformed objects and digest/signature mismatches; they do not infer publication from a successful upload response.

## 5. Content acquisition and locks

The object path is derived from the locked package P10O digest: remove `sha256:`, use the first two hex digits as the directory and the remaining 62 as filename. The object body is the exact P10O byte sequence, without a wrapper. Clients parse P10O, recompute SHA-256, and only admit bytes matching the lock digest to the local content store. Mirrors within a single Registry configuration are ordered transport locations, not cross-Registry fallback.

The lock identity includes Registry ID, publisher, package name, exact version, and content digest. It does not currently pin metadata sequence, snapshot digest, authority/key, or mirror. Those trust/routing values come from local Registry configuration. A distinct Registry ID remains a distinct identity even when publisher/name/version collide.

## 6. Publication ordering, immutability, and failure semantics

An authority that wants successful submission to imply indexed readiness should perform this transaction:

1. Authenticate and authorize.
2. Validate identity, contract, canonical P10O and digest.
3. Serialize same-version submissions for the same identity.
4. Reject different content for an existing release; return idempotent same-content status for an identical one.
5. Durably place the digest-addressed object and immutable metadata/snapshot objects.
6. Verify every object referenced by the candidate head is durable and readable.
7. Atomically publish the signed head last.
8. Only then return the authority's documented ready/accepted result.

The reader's cryptographic and digest checks protect integrity against storage/CDN modification, but first contact has no freshness guarantee against replay of an older valid head. Previously persisted snapshot state can detect rollback/equivocation relative to that state. The protocol does not define key rotation/revocation, expiration, timestamp, transparency log, withdrawal/tombstone, or cache invalidation semantics. CDN TTL/invalidation and publication availability are deployment policy. A CDN is not the publication authority merely because it serves signed bytes.

## 7. Error and underspecified behavior

Current implementation recognizes publication statuses for accepted, identical duplicate, unauthorized, invalid package, digest mismatch, version conflict, and generic Registry/transport failure. It has no request ID/idempotency token, asynchronous job polling, pending/indexing status, or response schema version beyond the request protocol marker. A lost response after commit is ambiguous to the publisher; retrying identical bytes is expected to be safe at the authority, but the CLI itself does not retry.

Not frozen by current code: maximum submission payload, canonical HTTP response status for each failure, token format/issuer, namespace authorization and transfer, concurrency transaction boundary, object-store consistency requirements, publication receipts, metadata freshness/revocation, version withdrawal, and whether an acceptance response guarantees indexing. Independent implementations should not invent interoperable semantics for these gaps.

## 8. Implementation references

The source of truth for this reconstruction is the current CLI package code: `PackagePublication.cpp`, `PackageContentDigest.cpp`, `RegistryMetadataSource.cpp`, `RegistryContentTransport.cpp`, `PackageCommandRuntime.cpp`, `PackageContentAcquisition.cpp`, `Lockfile.cpp`, and their corresponding `NativePackage*`, `NativeRegistry*`, and content-digest tests. This document does not claim independent implementation conformance or production Registry availability.

The Linux-only `modules/cli/tests/RegistryReferenceAuthority.py` fixture implements the tested native-vix/no-dependency subset, and `RegistryReferenceSigner.cpp` uses Vix's Ed25519 implementation for ephemeral keys. The fixture requires Python 3.11+, the `openssl` command for a temporary localhost HTTPS certificate, and the CLI test build. It intentionally is not a deployable or complete Registry server.
