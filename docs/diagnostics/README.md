# Proposed Vix diagnostic catalog

Status: provisional catalog for human review; **not publicly frozen**. The C++ entries in `modules/cli/include/vix/cli/diagnostics/Catalog.hpp` are the machine-readable authority for identity, evidence and limitations; these pages give examples and are checked against those entries. The previous provisional numeric assignments were reorganized before public freeze; see the migration map in the [CLI roadmap](../engineering/vix3-cli-completion-roadmap.md). Once approved/published, a code must never be reassigned. `0000` is the category fallback, not a specialized diagnosis. Permitted severities are entry-specific.

These codes belong to internal CLI presentation, not Standard Error/Result. Original domain issue identities remain available in verbose diagnostic presentation. Backend-dependent examples are illustrative inputs, not a promise that every compiler/version produces the same wording. Ordinary application output is not a diagnostic source merely because it resembles one.

See [rule inventory](rule-inventory.md), [presentation and evidence contract](presentation.md), and [Phase 6 report](../engineering/vix-diagnostics-final-qualification.md).

| Code | Proposed semantic identity | Meaning |
|---|---|---|
| [C0000](C0000.md) | `compiler.unrecognized` | Compiler diagnostic |
| [C1001](C1001.md) | `compiler.missing_header` | Header not found |
| [C2001](C2001.md) | `compiler.syntax` | Compiler syntax error |
| [C2002](C2002.md) | `compiler.type_mismatch` | Type mismatch |
| [C3001](C3001.md) | `compiler.no_matching_overload` | No matching overload |
| [C4001](C4001.md) | `compiler.template_argument_kind` | Template argument kind mismatch |
| [C4002](C4002.md) | `compiler.dependent_typename_missing` | Missing dependent typename |
| [C4003](C4003.md) | `compiler.template_substitution_rejected` | Template candidate rejected by substitution |
| [C4004](C4004.md) | `compiler.dependent_member_type_invalid` | Invalid instantiated dependent member type |
| [C5001](C5001.md) | `compiler.unused_warning` | Unused definition warning |
| [C1002](C1002.md) | `compiler.undeclared_name` | Undeclared name |
| [L0000](L0000.md) | `linker.unrecognized` | Linker diagnostic |
| [L1001](L1001.md) | `linker.unresolved_symbol` | Unresolved symbol |
| [L2001](L2001.md) | `linker.duplicate_symbol` | Duplicate symbol |
| [R0000](R0000.md) | `runtime.unrecognized` | Runtime diagnostic |
| [R1001](R1001.md) | `runtime.null_pointer_access` | Null pointer access |
| [R1002](R1002.md) | `runtime.heap_buffer_overflow` | Heap buffer overflow |
| [R1004](R1004.md) | `runtime.address_use_after_free` | Use of freed heap memory |
| [R2001](R2001.md) | `runtime.undefined_signed_overflow` | Signed integer overflow |
| [R2002](R2002.md) | `runtime.division_by_zero` | Division by zero |
| [R3001](R3001.md) | `runtime.thread_data_race` | Data race |
| [R3002](R3002.md) | `runtime.mutex_unlock_without_ownership` | Mutex unlock without ownership |
| [R3003](R3003.md) | `runtime.lock_order_inversion` | Lock-order inversion |
| [R4001](R4001.md) | `runtime.program_aborted` | Program aborted |
| [R4002](R4002.md) | `runtime.segmentation_fault` | Segmentation fault |
| [B0000](B0000.md) | `build.unrecognized` | Build diagnostic |
| [B1001](B1001.md) | `build.missing_cmake_lists` | Missing CMakeLists.txt |
| [M0000](M0000.md) | `manifest.unrecognized` | Manifest diagnostic |
| [M1001](M1001.md) | `manifest.toml_syntax_error` | Malformed TOML syntax |
| [M1002](M1002.md) | `manifest.missing` | Manifest missing |
| [P0000](P0000.md) | `package.unrecognized` | Package diagnostic |
| [P1001](P1001.md) | `package.lock_missing` | Package lock missing |
| [P1002](P1002.md) | `package.offline_content_missing` | Offline package content unavailable |
| [G0000](G0000.md) | `registry.unrecognized` | Acquisition diagnostic |
| [G1001](G1001.md) | `registry.invalid_directory` | Invalid Registry routing configuration |
| [T0000](T0000.md) | `toolchain.unrecognized` | Toolchain diagnostic |
| [T1001](T1001.md) | `toolchain.compiler_missing` | Compiler unavailable |
| [A0000](A0000.md) | `arguments.unrecognized` | CLI argument diagnostic |

## Ownership and change policy

Compiler adapters own C; linker adapters own L; runtime/evidence adapters own R; build orchestration owns B; manifest adapters own M; package/dependency adapters own P; Registry adapters own G; toolchain discovery owns T; CLI validation owns A. These presentation categories do not replace the underlying domain's issue enum or code. In particular, matching an interpretation rule may add an explanation without establishing a new identity.

A proposed addition requires an evidence-backed attribution predicate, a distinction not already expressed by an existing identity, positive and negative regression cases, a documentation page, and catalog review. Numeric allocation is explicit and independent of file or registration order. After public approval, spelling/wording improvements may clarify a meaning but must not repurpose it; incompatible meaning needs a new assignment. Removed codes remain reserved. This phase proposes that policy and these assignments; it does not freeze them.
