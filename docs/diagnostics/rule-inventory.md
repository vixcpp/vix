# Interpreter-to-catalog inventory

Reviewed inventory: **129** components: 12 compiler rules, 39 template rules, 39 runtime rules and 39 CMake classifiers. These are not 129 independent diagnostic identities. Predicate order and specialized suggestions remain in their existing source files. No number is derived from file order or registration order.

Compiler/template suggestions supplement the primary compiler finding. `ErrorHandler.cpp::compiler_identity` selects a small set of C codes from the parsed backend message, independently of the matched suggestion rule. The retained direct compatibility presenter uses C0000. A suggestion match is not enough to create a more precise code.

The 39 runtime interpreters produce interpreted R0000 data; they do not authenticate a sanitizer or own presentation. Actual child sanitizer routes require corroborated invocation evidence and use `SanitizerDiagnostic.cpp` to select supported R1xxx–R3xxx identities or R0000. Process wait status separately supports R4001 and R4002. Ordinary program output never becomes corroborated by matching a rule.

CMake classifiers preserve first-match priority. Wrapper configuration failures may therefore have B0000 even when a nested compiler log contains a compiler error. This existing context-sensitive behavior is documented, not disguised as universal backend parity.

| Component | Source / predicate authority | Code policy |
|---|---|---|
| `CoutNotDeclaredRule` | [rules/CoutNotDeclaredRule.cpp](../../modules/cli/src/errors/rules/CoutNotDeclaredRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `DanglingStringViewRule` | [rules/DanglingStringViewRule.cpp](../../modules/cli/src/errors/rules/DanglingStringViewRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `DeleteMismatchRule` | [rules/DeleteMismatchRule.cpp](../../modules/cli/src/errors/rules/DeleteMismatchRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `HeaderNotFoundRule` | [rules/HeaderNotFoundRule.cpp](../../modules/cli/src/errors/rules/HeaderNotFoundRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `MissingSemicolonRule` | [rules/MissingSemicolonRule.cpp](../../modules/cli/src/errors/rules/MissingSemicolonRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `ProcessNullptrAmbiguityRule` | [rules/ProcessNullptrAmbiguityRule.cpp](../../modules/cli/src/errors/rules/ProcessNullptrAmbiguityRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `ReturnLocalRefRule` | [rules/ReturnLocalRefRule.cpp](../../modules/cli/src/errors/rules/ReturnLocalRefRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `SharedPtrRawPtrMisuseRule` | [rules/SharedPtrRawPtrMisuseRule.cpp](../../modules/cli/src/errors/rules/SharedPtrRawPtrMisuseRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `UniquePtrCopyRule` | [rules/UniquePtrCopyRule.cpp](../../modules/cli/src/errors/rules/UniquePtrCopyRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `UseAfterMoveRule` | [rules/UseAfterMoveRule.cpp](../../modules/cli/src/errors/rules/UseAfterMoveRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `UseOfUninitializedRule` | [rules/UseOfUninitializedRule.cpp](../../modules/cli/src/errors/rules/UseOfUninitializedRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `VectorOstreamRule` | [rules/VectorOstreamRule.cpp](../../modules/cli/src/errors/rules/VectorOstreamRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `AllocatorValueTypeMismatchRule` | [template/AllocatorValueTypeMismatchRule.cpp](../../modules/cli/src/errors/template/AllocatorValueTypeMismatchRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `AmbiguousOverloadRule` | [template/AmbiguousOverloadRule.cpp](../../modules/cli/src/errors/template/AmbiguousOverloadRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `BadOverrideRule` | [template/BadOverrideRule.cpp](../../modules/cli/src/errors/template/BadOverrideRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `ConceptConstraintFailureRule` | [template/ConceptConstraintFailureRule.cpp](../../modules/cli/src/errors/template/ConceptConstraintFailureRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `ConstQualifierRule` | [template/ConstQualifierRule.cpp](../../modules/cli/src/errors/template/ConstQualifierRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `ConstexprEvaluationFailureRule` | [template/ConstexprEvaluationFailureRule.cpp](../../modules/cli/src/errors/template/ConstexprEvaluationFailureRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `CoroutineReturnTypeRule` | [template/CoroutineReturnTypeRule.cpp](../../modules/cli/src/errors/template/CoroutineReturnTypeRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `CtadFailureRule` | [template/CtadFailureRule.cpp](../../modules/cli/src/errors/template/CtadFailureRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `DeletedFunctionRule` | [template/DeletedFunctionRule.cpp](../../modules/cli/src/errors/template/DeletedFunctionRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `DependentTypenameRule` | [template/DependentTypenameRule.cpp](../../modules/cli/src/errors/template/DependentTypenameRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `InaccessibleMemberRule` | [template/InaccessibleMemberRule.cpp](../../modules/cli/src/errors/template/InaccessibleMemberRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `IncompleteTypeRule` | [template/IncompleteTypeRule.cpp](../../modules/cli/src/errors/template/IncompleteTypeRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `InvalidAwaitableRule` | [template/InvalidAwaitableRule.cpp](../../modules/cli/src/errors/template/InvalidAwaitableRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `InvalidDowncastRule` | [template/InvalidDowncastRule.cpp](../../modules/cli/src/errors/template/InvalidDowncastRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `InvalidInitializerListRule` | [template/InvalidInitializerListRule.cpp](../../modules/cli/src/errors/template/InvalidInitializerListRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `InvalidPromiseTypeRule` | [template/InvalidPromiseTypeRule.cpp](../../modules/cli/src/errors/template/InvalidPromiseTypeRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `InvalidReferenceBindingRule` | [template/InvalidReferenceBindingRule.cpp](../../modules/cli/src/errors/template/InvalidReferenceBindingRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `InvalidTemplateTemplateArgumentRule` | [template/InvalidTemplateTemplateArgumentRule.cpp](../../modules/cli/src/errors/template/InvalidTemplateTemplateArgumentRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `InvalidUseOfVoidRule` | [template/InvalidUseOfVoidRule.cpp](../../modules/cli/src/errors/template/InvalidUseOfVoidRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `LambdaCaptureLifetimeRule` | [template/LambdaCaptureLifetimeRule.cpp](../../modules/cli/src/errors/template/LambdaCaptureLifetimeRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `MissingBeginEndRule` | [template/MissingBeginEndRule.cpp](../../modules/cli/src/errors/template/MissingBeginEndRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `MissingCoReturnRule` | [template/MissingCoReturnRule.cpp](../../modules/cli/src/errors/template/MissingCoReturnRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `MoveOnlyCopyRule` | [template/MoveOnlyCopyRule.cpp](../../modules/cli/src/errors/template/MoveOnlyCopyRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `NarrowingConversionRule` | [template/NarrowingConversionRule.cpp](../../modules/cli/src/errors/template/NarrowingConversionRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `NoMatchingOverloadWithConstraintsRule` | [template/NoMatchingOverloadWithConstraintsRule.cpp](../../modules/cli/src/errors/template/NoMatchingOverloadWithConstraintsRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `NoMemberAwaitReadyRule` | [template/NoMemberAwaitReadyRule.cpp](../../modules/cli/src/errors/template/NoMemberAwaitReadyRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `NoMemberAwaitResumeRule` | [template/NoMemberAwaitResumeRule.cpp](../../modules/cli/src/errors/template/NoMemberAwaitResumeRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `NoMemberAwaitSuspendRule` | [template/NoMemberAwaitSuspendRule.cpp](../../modules/cli/src/errors/template/NoMemberAwaitSuspendRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `NoTypeNamedRule` | [template/NoTypeNamedRule.cpp](../../modules/cli/src/errors/template/NoTypeNamedRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `NoViableConversionRule` | [template/NoViableConversionRule.cpp](../../modules/cli/src/errors/template/NoViableConversionRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `NonVirtualDestructorDeleteRule` | [template/NonVirtualDestructorDeleteRule.cpp](../../modules/cli/src/errors/template/NonVirtualDestructorDeleteRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `ObjectSlicingRule` | [template/ObjectSlicingRule.cpp](../../modules/cli/src/errors/template/ObjectSlicingRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `OperatorNotFoundRule` | [template/OperatorNotFoundRule.cpp](../../modules/cli/src/errors/template/OperatorNotFoundRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `PrivateConstructorRule` | [template/PrivateConstructorRule.cpp](../../modules/cli/src/errors/template/PrivateConstructorRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `RequiresExpressionFailureRule` | [template/RequiresExpressionFailureRule.cpp](../../modules/cli/src/errors/template/RequiresExpressionFailureRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `StaticAssertFailureRule` | [template/StaticAssertFailureRule.cpp](../../modules/cli/src/errors/template/StaticAssertFailureRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `SubstitutionFailureRule` | [template/SubstitutionFailureRule.cpp](../../modules/cli/src/errors/template/SubstitutionFailureRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `TemplateArgumentMismatchRule` | [template/TemplateArgumentMismatchRule.cpp](../../modules/cli/src/errors/template/TemplateArgumentMismatchRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
| `TupleVariantAccessRule` | [template/TupleVariantAccessRule.cpp](../../modules/cli/src/errors/template/TupleVariantAccessRule.cpp) | Primary code selected from compiler evidence; compatibility C0000 |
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
