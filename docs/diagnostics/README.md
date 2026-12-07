# Proposed Vix diagnostic catalog

Status: proposed definitive catalog for human review; **not publicly frozen**. Existing 27 assignments are preserved. Once approved/published, a code must never be reassigned. Retire meanings explicitly; allocate new numbers only when attribution is supported. `0000` is the category fallback, including useful specialized explanations that do not yet justify a separate stable identity. Severity is independent of identity; the heading can be error, warning or note.

These codes belong to internal CLI presentation, not Standard Error/Result. Original domain issue identities remain available in verbose diagnostic presentation. Backend-dependent examples are illustrative inputs, not a promise that every compiler/version produces the same wording. Ordinary application output is not a diagnostic source merely because it resembles one.

See [rule inventory](rule-inventory.md), [presentation and evidence contract](presentation.md), and [Phase 6 report](../engineering/vix-diagnostics-final-qualification.md).

| Code | Proposed semantic identity | Meaning |
|---|---|---|
| [C0000](C0000.md) | `compiler.unrecognized` | Compiler diagnostic |
| [C0001](C0001.md) | `compiler.missing_header` | Header not found |
| [C0002](C0002.md) | `compiler.syntax` | Compiler syntax error |
| [C0003](C0003.md) | `compiler.type_mismatch` | Type mismatch |
| [C0004](C0004.md) | `compiler.no_matching_overload` | No matching overload |
| [C0005](C0005.md) | `compiler.unused_warning` | Unused definition warning |
| [C0006](C0006.md) | `compiler.undeclared_name` | Undeclared name |
| [L0000](L0000.md) | `linker.unrecognized` | Linker diagnostic |
| [L0001](L0001.md) | `linker.unresolved_symbol` | Unresolved symbol |
| [L0002](L0002.md) | `linker.duplicate_symbol` | Duplicate symbol |
| [R0000](R0000.md) | `runtime.unrecognized` | Runtime diagnostic |
| [R0001](R0001.md) | `runtime.address_use_after_free` | Use of freed heap memory |
| [R0002](R0002.md) | `runtime.undefined_signed_overflow` | Signed integer overflow |
| [R0003](R0003.md) | `runtime.thread_data_race` | Data race |
| [B0000](B0000.md) | `build.unrecognized` | Build-system diagnostic |
| [B0001](B0001.md) | `build.missing_cmake_lists` | Missing CMakeLists.txt |
| [M0000](M0000.md) | `manifest.unrecognized` | Manifest diagnostic |
| [M0001](M0001.md) | `manifest.toml_syntax_error` | Malformed TOML syntax |
| [M0002](M0002.md) | `manifest.missing` | Manifest missing |
| [P0000](P0000.md) | `package.unrecognized` | Package diagnostic |
| [P0001](P0001.md) | `package.lock_missing` | Package lock missing |
| [P0002](P0002.md) | `package.offline_content_missing` | Offline package content unavailable |
| [G0000](G0000.md) | `registry.unrecognized` | Registry diagnostic |
| [G0001](G0001.md) | `registry.invalid_directory` | Invalid Registry routing configuration |
| [T0000](T0000.md) | `toolchain.unrecognized` | Toolchain diagnostic |
| [T0001](T0001.md) | `toolchain.compiler_missing` | Compiler unavailable |
| [A0000](A0000.md) | `arguments.unrecognized` | CLI argument diagnostic |

## Ownership and change policy

Compiler adapters own C; linker adapters own L; runtime/evidence adapters own R; build orchestration owns B; manifest adapters own M; package/dependency adapters own P; Registry adapters own G; toolchain discovery owns T; CLI validation owns A. These presentation categories do not replace the underlying domain's issue enum or code. In particular, matching an interpretation rule may add an explanation without establishing a new identity.

A proposed addition requires an evidence-backed attribution predicate, a distinction not already expressed by an existing identity, positive and negative regression cases, a documentation page, and catalog review. Numeric allocation is explicit and independent of file or registration order. After public approval, spelling/wording improvements may clarify a meaning but must not repurpose it; incompatible meaning needs a new assignment. Removed codes remain reserved. This phase proposes that policy and these assignments; it does not freeze them.
