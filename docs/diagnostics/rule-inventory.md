# Interpreter-to-catalog inventory

Reviewed inventory: **129** components: 12 compiler rules, 39 template rules, 39 runtime rules and 39 CMake classifiers. These are not 129 independent diagnostic identities. Predicate order and specialized suggestions remain in their existing source files. No number is derived from file order or registration order.

Review status for all 129 rows is shown by their code policy below. The 51 compiler/template interpreters remain callable by compatibility and direct rule tests. Ordinary CLI compiler findings no longer consume their general heuristic suggestions: `ErrorHandler.cpp::compiler_identity` selects the evidence-scoped C code, and catalog help supplies guidance for a supported specialized code. A narrowly qualified `UniquePtrCopyRule` explanation remains for generic C0000 when the captured diagnostic explicitly identifies a deleted copy constructor. The installed GCC native, external and direct-source parity cases support it. Clang's captured note in the owner fixture says only that the constructor is deleted, so that case retains the compiler evidence without copy-specific help. C0000 otherwise retains the compiler message and notes without speculative help. This disables unqualified rule interpretations in the ordinary product path while retaining their source and compatibility contract. The C4 review narrowed `NoTypeNamedRule`, `SubstitutionFailureRule` and `InvalidTemplateTemplateArgumentRule`; `DependentTypenameRule` now accepts Clang's explicit form. The changed predicates have direct negative regressions. A direct rule rendering test is not proof that the rule identifies arbitrary GCC/Clang findings correctly.

The 39 runtime interpreters produce interpreted R0000 data; they do not authenticate a sanitizer or own presentation. Actual child sanitizer routes require corroborated invocation evidence and use `SanitizerDiagnostic.cpp` to select supported R1xxx–R3xxx identities or R0000. Process wait status separately supports R4001 and R4002. Ordinary program output never becomes corroborated by matching a rule. An uncorroborated report cannot activate a runtime interpreter, even if its text matches a rule. Their synthetic fixture tests retain compatibility behavior; no claim is made that all 39 have real sanitizer qualification.

The 39 CMake classifiers remain in the explicit CMake-config compatibility and external CMake routes. They preserve first-match priority and have realistic log-snippet regression coverage, including negative lookalikes from earlier narrowing. Wrapper configuration failures may therefore have B0000 even when a nested compiler log contains a compiler error. No classifier receives a new semantic code from log spelling alone, and arbitrary external CMake behavior remains unqualified. The supported Engine-native route does not call them.

| Component | Source / predicate authority | Code policy |
|---|---|---|
| `CoutNotDeclaredRule` | [rules/CoutNotDeclaredRule.cpp](../../modules/cli/src/errors/rules/CoutNotDeclaredRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `DanglingStringViewRule` | [rules/DanglingStringViewRule.cpp](../../modules/cli/src/errors/rules/DanglingStringViewRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `DeleteMismatchRule` | [rules/DeleteMismatchRule.cpp](../../modules/cli/src/errors/rules/DeleteMismatchRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `HeaderNotFoundRule` | [rules/HeaderNotFoundRule.cpp](../../modules/cli/src/errors/rules/HeaderNotFoundRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `MissingSemicolonRule` | [rules/MissingSemicolonRule.cpp](../../modules/cli/src/errors/rules/MissingSemicolonRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `ProcessNullptrAmbiguityRule` | [rules/ProcessNullptrAmbiguityRule.cpp](../../modules/cli/src/errors/rules/ProcessNullptrAmbiguityRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `ReturnLocalRefRule` | [rules/ReturnLocalRefRule.cpp](../../modules/cli/src/errors/rules/ReturnLocalRefRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `SharedPtrRawPtrMisuseRule` | [rules/SharedPtrRawPtrMisuseRule.cpp](../../modules/cli/src/errors/rules/SharedPtrRawPtrMisuseRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `UniquePtrCopyRule` | [rules/UniquePtrCopyRule.cpp](../../modules/cli/src/errors/rules/UniquePtrCopyRule.cpp) | Narrow C0000 help exception: explicit deleted copy-constructor evidence; real GCC parity and negative Clang/other-deleted-operation checks |
| `UseAfterMoveRule` | [rules/UseAfterMoveRule.cpp](../../modules/cli/src/errors/rules/UseAfterMoveRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `UseOfUninitializedRule` | [rules/UseOfUninitializedRule.cpp](../../modules/cli/src/errors/rules/UseOfUninitializedRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `VectorOstreamRule` | [rules/VectorOstreamRule.cpp](../../modules/cli/src/errors/rules/VectorOstreamRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `AllocatorValueTypeMismatchRule` | [template/AllocatorValueTypeMismatchRule.cpp](../../modules/cli/src/errors/template/AllocatorValueTypeMismatchRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `AmbiguousOverloadRule` | [template/AmbiguousOverloadRule.cpp](../../modules/cli/src/errors/template/AmbiguousOverloadRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `BadOverrideRule` | [template/BadOverrideRule.cpp](../../modules/cli/src/errors/template/BadOverrideRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `ConceptConstraintFailureRule` | [template/ConceptConstraintFailureRule.cpp](../../modules/cli/src/errors/template/ConceptConstraintFailureRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `ConstQualifierRule` | [template/ConstQualifierRule.cpp](../../modules/cli/src/errors/template/ConstQualifierRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `ConstexprEvaluationFailureRule` | [template/ConstexprEvaluationFailureRule.cpp](../../modules/cli/src/errors/template/ConstexprEvaluationFailureRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `CoroutineReturnTypeRule` | [template/CoroutineReturnTypeRule.cpp](../../modules/cli/src/errors/template/CoroutineReturnTypeRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `CtadFailureRule` | [template/CtadFailureRule.cpp](../../modules/cli/src/errors/template/CtadFailureRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `DeletedFunctionRule` | [template/DeletedFunctionRule.cpp](../../modules/cli/src/errors/template/DeletedFunctionRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `DependentTypenameRule` | [template/DependentTypenameRule.cpp](../../modules/cli/src/errors/template/DependentTypenameRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `InaccessibleMemberRule` | [template/InaccessibleMemberRule.cpp](../../modules/cli/src/errors/template/InaccessibleMemberRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `IncompleteTypeRule` | [template/IncompleteTypeRule.cpp](../../modules/cli/src/errors/template/IncompleteTypeRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `InvalidAwaitableRule` | [template/InvalidAwaitableRule.cpp](../../modules/cli/src/errors/template/InvalidAwaitableRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `InvalidDowncastRule` | [template/InvalidDowncastRule.cpp](../../modules/cli/src/errors/template/InvalidDowncastRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `InvalidInitializerListRule` | [template/InvalidInitializerListRule.cpp](../../modules/cli/src/errors/template/InvalidInitializerListRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `InvalidPromiseTypeRule` | [template/InvalidPromiseTypeRule.cpp](../../modules/cli/src/errors/template/InvalidPromiseTypeRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `InvalidReferenceBindingRule` | [template/InvalidReferenceBindingRule.cpp](../../modules/cli/src/errors/template/InvalidReferenceBindingRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `InvalidTemplateTemplateArgumentRule` | [template/InvalidTemplateTemplateArgumentRule.cpp](../../modules/cli/src/errors/template/InvalidTemplateTemplateArgumentRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `InvalidUseOfVoidRule` | [template/InvalidUseOfVoidRule.cpp](../../modules/cli/src/errors/template/InvalidUseOfVoidRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `LambdaCaptureLifetimeRule` | [template/LambdaCaptureLifetimeRule.cpp](../../modules/cli/src/errors/template/LambdaCaptureLifetimeRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `MissingBeginEndRule` | [template/MissingBeginEndRule.cpp](../../modules/cli/src/errors/template/MissingBeginEndRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `MissingCoReturnRule` | [template/MissingCoReturnRule.cpp](../../modules/cli/src/errors/template/MissingCoReturnRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `MoveOnlyCopyRule` | [template/MoveOnlyCopyRule.cpp](../../modules/cli/src/errors/template/MoveOnlyCopyRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `NarrowingConversionRule` | [template/NarrowingConversionRule.cpp](../../modules/cli/src/errors/template/NarrowingConversionRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `NoMatchingOverloadWithConstraintsRule` | [template/NoMatchingOverloadWithConstraintsRule.cpp](../../modules/cli/src/errors/template/NoMatchingOverloadWithConstraintsRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `NoMemberAwaitReadyRule` | [template/NoMemberAwaitReadyRule.cpp](../../modules/cli/src/errors/template/NoMemberAwaitReadyRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `NoMemberAwaitResumeRule` | [template/NoMemberAwaitResumeRule.cpp](../../modules/cli/src/errors/template/NoMemberAwaitResumeRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `NoMemberAwaitSuspendRule` | [template/NoMemberAwaitSuspendRule.cpp](../../modules/cli/src/errors/template/NoMemberAwaitSuspendRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `NoTypeNamedRule` | [template/NoTypeNamedRule.cpp](../../modules/cli/src/errors/template/NoTypeNamedRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `NoViableConversionRule` | [template/NoViableConversionRule.cpp](../../modules/cli/src/errors/template/NoViableConversionRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `NonVirtualDestructorDeleteRule` | [template/NonVirtualDestructorDeleteRule.cpp](../../modules/cli/src/errors/template/NonVirtualDestructorDeleteRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `ObjectSlicingRule` | [template/ObjectSlicingRule.cpp](../../modules/cli/src/errors/template/ObjectSlicingRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `OperatorNotFoundRule` | [template/OperatorNotFoundRule.cpp](../../modules/cli/src/errors/template/OperatorNotFoundRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `PrivateConstructorRule` | [template/PrivateConstructorRule.cpp](../../modules/cli/src/errors/template/PrivateConstructorRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `RequiresExpressionFailureRule` | [template/RequiresExpressionFailureRule.cpp](../../modules/cli/src/errors/template/RequiresExpressionFailureRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `StaticAssertFailureRule` | [template/StaticAssertFailureRule.cpp](../../modules/cli/src/errors/template/StaticAssertFailureRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `SubstitutionFailureRule` | [template/SubstitutionFailureRule.cpp](../../modules/cli/src/errors/template/SubstitutionFailureRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `TemplateArgumentMismatchRule` | [template/TemplateArgumentMismatchRule.cpp](../../modules/cli/src/errors/template/TemplateArgumentMismatchRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `TupleVariantAccessRule` | [template/TupleVariantAccessRule.cpp](../../modules/cli/src/errors/template/TupleVariantAccessRule.cpp) | Compatibility-only interpretation; ordinary CLI uses catalog evidence and help |
| `AbortRule` | [runtime/AbortRule.cpp](../../modules/cli/src/errors/runtime/AbortRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `AddressAlreadyInUseRule` | [runtime/AddressAlreadyInUseRule.cpp](../../modules/cli/src/errors/runtime/AddressAlreadyInUseRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `BadVariantAccessRule` | [runtime/BadVariantAccessRule.cpp](../../modules/cli/src/errors/runtime/BadVariantAccessRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `BrokenPipeRule` | [runtime/BrokenPipeRule.cpp](../../modules/cli/src/errors/runtime/BrokenPipeRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `BufferOverflowRule` | [runtime/BufferOverflowRule.cpp](../../modules/cli/src/errors/runtime/BufferOverflowRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `ConditionVariableMisuseRule` | [runtime/ConditionVariableMisuseRule.cpp](../../modules/cli/src/errors/runtime/ConditionVariableMisuseRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `ConfigParseRuntimeRule` | [runtime/ConfigParseRuntimeRule.cpp](../../modules/cli/src/errors/runtime/ConfigParseRuntimeRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `DataRaceRule` | [runtime/DataRaceRule.cpp](../../modules/cli/src/errors/runtime/DataRaceRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `DeadlockRule` | [runtime/DeadlockRule.cpp](../../modules/cli/src/errors/runtime/DeadlockRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `DetachedThreadLifetimeRule` | [runtime/DetachedThreadLifetimeRule.cpp](../../modules/cli/src/errors/runtime/DetachedThreadLifetimeRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `DivisionByZeroRule` | [runtime/DivisionByZeroRule.cpp](../../modules/cli/src/errors/runtime/DivisionByZeroRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `DoubleFreeRule` | [runtime/DoubleFreeRule.cpp](../../modules/cli/src/errors/runtime/DoubleFreeRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `EmptyContainerFrontBackRule` | [runtime/EmptyContainerFrontBackRule.cpp](../../modules/cli/src/errors/runtime/EmptyContainerFrontBackRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `FilesystemRuntimeRule` | [runtime/FilesystemRuntimeRule.cpp](../../modules/cli/src/errors/runtime/FilesystemRuntimeRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `FuturePromiseRule` | [runtime/FuturePromiseRule.cpp](../../modules/cli/src/errors/runtime/FuturePromiseRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `IntegerOverflowRule` | [runtime/IntegerOverflowRule.cpp](../../modules/cli/src/errors/runtime/IntegerOverflowRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `InvalidCastRule` | [runtime/InvalidCastRule.cpp](../../modules/cli/src/errors/runtime/InvalidCastRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `InvalidFreeRule` | [runtime/InvalidFreeRule.cpp](../../modules/cli/src/errors/runtime/InvalidFreeRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `InvalidIteratorDereferenceRule` | [runtime/InvalidIteratorDereferenceRule.cpp](../../modules/cli/src/errors/runtime/InvalidIteratorDereferenceRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `IteratorInvalidationRule` | [runtime/IteratorInvalidationRule.cpp](../../modules/cli/src/errors/runtime/IteratorInvalidationRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `JsonParseRuntimeRule` | [runtime/JsonParseRuntimeRule.cpp](../../modules/cli/src/errors/runtime/JsonParseRuntimeRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `MemoryLeakRule` | [runtime/MemoryLeakRule.cpp](../../modules/cli/src/errors/runtime/MemoryLeakRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `MisalignedAccessRule` | [runtime/MisalignedAccessRule.cpp](../../modules/cli/src/errors/runtime/MisalignedAccessRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `MutexMisuseRule` | [runtime/MutexMisuseRule.cpp](../../modules/cli/src/errors/runtime/MutexMisuseRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `NullPointerRule` | [runtime/NullPointerRule.cpp](../../modules/cli/src/errors/runtime/NullPointerRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `OutOfRangeAccessRule` | [runtime/OutOfRangeAccessRule.cpp](../../modules/cli/src/errors/runtime/OutOfRangeAccessRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `PermissionDeniedRule` | [runtime/PermissionDeniedRule.cpp](../../modules/cli/src/errors/runtime/PermissionDeniedRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `PureVirtualCallRule` | [runtime/PureVirtualCallRule.cpp](../../modules/cli/src/errors/runtime/PureVirtualCallRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `ResourceNotFoundRule` | [runtime/ResourceNotFoundRule.cpp](../../modules/cli/src/errors/runtime/ResourceNotFoundRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `SegfaultRule` | [runtime/SegfaultRule.cpp](../../modules/cli/src/errors/runtime/SegfaultRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `SpanLifetimeRule` | [runtime/SpanLifetimeRule.cpp](../../modules/cli/src/errors/runtime/SpanLifetimeRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `StackOverflowRule` | [runtime/StackOverflowRule.cpp](../../modules/cli/src/errors/runtime/StackOverflowRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `StringViewDanglingRuntimeRule` | [runtime/StringViewDanglingRuntimeRule.cpp](../../modules/cli/src/errors/runtime/StringViewDanglingRuntimeRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `ThreadCreationFailureRule` | [runtime/ThreadCreationFailureRule.cpp](../../modules/cli/src/errors/runtime/ThreadCreationFailureRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `ThreadJoinableRule` | [runtime/ThreadJoinableRule.cpp](../../modules/cli/src/errors/runtime/ThreadJoinableRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `TimeoutRuntimeRule` | [runtime/TimeoutRuntimeRule.cpp](../../modules/cli/src/errors/runtime/TimeoutRuntimeRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `UncaughtExceptionRuntimeRule` | [runtime/UncaughtExceptionRuntimeRule.cpp](../../modules/cli/src/errors/runtime/UncaughtExceptionRuntimeRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `UninitializedMemoryRule` | [runtime/UninitializedMemoryRule.cpp](../../modules/cli/src/errors/runtime/UninitializedMemoryRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `UseAfterFreeRule` | [runtime/UseAfterFreeRule.cpp](../../modules/cli/src/errors/runtime/UseAfterFreeRule.cpp) | R0000 interpreted data; corroborated sanitizer adapter separate |
| `handle_unknown_ninja_target` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleCacheMismatch` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleCorruptedCache` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleMissingCMakeLists` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B1001 |
| `handleCompilerNotFound` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | T1001 |
| `handleMissingBuildTool` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleCompilerTestFailed` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleUnsupportedCxxStandard` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleCMakeVersion` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleCMakeSyntaxError` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleCMakePolicy` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleDependencyVersionMismatch` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handlePackageNotFound` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleBrokenImportedTarget` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleMissingSubmoduleSource` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleMissingSourceFile` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleMissingGeneratedFile` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleMissingLinkTarget` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleInstallExportMissingDependency` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleInstallPathError` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleFetchContentError` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleInvalidPreset` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handlePermissionDenied` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleGeneratorMismatch` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleInvalidCMakeConfiguration` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleMissingHeader` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | C1001 |
| `handleCppCompileError` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | C0000 |
| `handleBuildToolSharedLibraryMissing` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleMissingLinkedLibrary` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleMultipleDefinition` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | L2001 |
| `handleArchitectureMismatch` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleUndefinedSymbol` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | L1001 |
| `handleUnknownGenerator` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleMissingCMakeModule` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleDuplicateTarget` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handlePropertyOnNonexistentTarget` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleToolchainNotFound` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleMissingVixDepsCMake` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
| `handleGenericCMakeError` | [CMakeBuildErrors.cpp](../../modules/cli/src/errors/build/CMakeBuildErrors.cpp) | B0000 |
