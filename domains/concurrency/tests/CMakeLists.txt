# Assertions remain active in tests, including Release. Remove the Release
# definition in this test directory instead of passing a conflicting /U or -U
# option, which MSVC reports as D9025. Production targets retain NDEBUG.
if(MSVC)
  string(REPLACE "/DNDEBUG" "" CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE}")
elseif(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang|AppleClang")
  string(REPLACE "-DNDEBUG" "" CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE}")
endif()

if (CMAKE_SYSTEM_NAME STREQUAL "WASI")
  if (NOT VIX_WASMTIME_EXECUTABLE OR NOT EXISTS "${VIX_WASMTIME_EXECUTABLE}")
    message(FATAL_ERROR "WASI Concurrency capability test requires VIX_WASMTIME_EXECUTABLE.")
  endif()
  add_executable(vix_concurrency_wasi_unsupported_test wasi_unsupported_test.cpp)
  target_compile_features(vix_concurrency_wasi_unsupported_test PRIVATE cxx_std_20)
  target_link_libraries(vix_concurrency_wasi_unsupported_test PRIVATE vix_concurrency)
  add_test(NAME vix_concurrency_wasi_execution_unsupported
    COMMAND "${VIX_WASMTIME_EXECUTABLE}" run "$<TARGET_FILE:vix_concurrency_wasi_unsupported_test>")
else()
  add_executable(vix_concurrency_execution_resource_test execution_resource_test.cpp)
  target_compile_features(vix_concurrency_execution_resource_test PRIVATE cxx_std_20)
  target_link_libraries(vix_concurrency_execution_resource_test PRIVATE vix_concurrency Threads::Threads)
  add_test(NAME vix_concurrency_execution_resource_test
    COMMAND vix_concurrency_execution_resource_test)

endif()

if (CMAKE_CXX_COMPILER_ID MATCHES "^(GNU|Clang|AppleClang)$")
  add_library(vix_concurrency_no_exceptions_compile OBJECT exception_disabled_compile.cpp)
  target_compile_features(vix_concurrency_no_exceptions_compile PRIVATE cxx_std_20)
  target_link_libraries(vix_concurrency_no_exceptions_compile PRIVATE vix_concurrency)
  target_compile_options(vix_concurrency_no_exceptions_compile PRIVATE -fno-exceptions)
endif()
