include("${CMAKE_CURRENT_LIST_DIR}/VixTestExecutable.cmake")
include("${CMAKE_CURRENT_LIST_DIR}/VixManagedOpenSslTestFixture.cmake")
if (NOT DEFINED VIX_BINARY_DIR OR NOT DEFINED VIX_SOURCE_DIR)
  message(FATAL_ERROR "VIX_BINARY_DIR and VIX_SOURCE_DIR are required")
endif()
if (NOT DEFINED VIX_CONFIGURATION OR VIX_CONFIGURATION STREQUAL "")
  set(VIX_CONFIGURATION Debug)
endif()

string(RANDOM LENGTH 10 ALPHABET 0123456789abcdef _run_id)
set(_root "${VIX_BINARY_DIR}/http-pkg1-${_run_id}")
set(_prefix "${_root}/prefix")
set(_relocated "${_root}/relocated")
vix_test_stage_managed_openssl("${_prefix}")
set(_consumer_flags "-DCMAKE_BUILD_TYPE=${VIX_CONFIGURATION}")
if (DEFINED VIX_SANITIZER_LINK_FLAGS AND NOT VIX_SANITIZER_LINK_FLAGS STREQUAL "")
  # Only the test consumers need the runtime for instrumented static archives.
  list(APPEND _consumer_flags
    "-DCMAKE_CXX_FLAGS=${VIX_SANITIZER_LINK_FLAGS}"
    "-DCMAKE_EXE_LINKER_FLAGS=${VIX_SANITIZER_LINK_FLAGS}")
endif()
if (EXISTS "${_prefix}/lib64/libssl.so.3" AND
    EXISTS "${_prefix}/lib64/libcrypto.so.3")
  # Qualify the managed payload after relocating the SDK, rather than
  # resolving the original CI provisioning prefix again.
  list(APPEND _consumer_flags "-DOPENSSL_ROOT_DIR=${_relocated}")
  set(_managed_runtime_lib "${_relocated}/lib64")
elseif (DEFINED VIX_OPENSSL_ROOT_DIR AND NOT VIX_OPENSSL_ROOT_DIR STREQUAL "")
  list(APPEND _consumer_flags "-DOPENSSL_ROOT_DIR=${VIX_OPENSSL_ROOT_DIR}")
endif()

execute_process(
  COMMAND "${CMAKE_COMMAND}" --install "${VIX_BINARY_DIR}" --prefix "${_prefix}"
    --config "${VIX_CONFIGURATION}"
  RESULT_VARIABLE _install_result)
if (NOT _install_result EQUAL 0)
  message(FATAL_ERROR "HTTP SDK installation failed")
endif()
file(RENAME "${_prefix}" "${_relocated}")

execute_process(
  COMMAND "${CMAKE_COMMAND}" -S "${VIX_SOURCE_DIR}/tests/sdk_http_consumer"
    -B "${_root}/http-build" "-DCMAKE_PREFIX_PATH=${_relocated}"
    -DCMAKE_DISABLE_FIND_PACKAGE_OpenSSL=TRUE ${_consumer_flags}
  RESULT_VARIABLE _http_configure)
if (NOT _http_configure EQUAL 0)
  message(FATAL_ERROR "Relocated HTTP-only consumer configuration failed")
endif()
execute_process(
  COMMAND "${CMAKE_COMMAND}" --build "${_root}/http-build"
    --config "${VIX_CONFIGURATION}" --parallel 2
  RESULT_VARIABLE _http_build)
if (NOT _http_build EQUAL 0)
  message(FATAL_ERROR "Relocated HTTP-only consumer build failed")
endif()
vix_test_executable(_http_consumer_executable "${_root}/http-build" vix_http_installed_consumer)
execute_process(
  COMMAND "${_http_consumer_executable}"
  RESULT_VARIABLE _http_run)
if (NOT _http_run EQUAL 0)
  message(FATAL_ERROR "Relocated HTTP-only consumer runtime failed")
endif()

if (VIX_EXPECT_HTTPS)
  execute_process(
    COMMAND "${CMAKE_COMMAND}" -S "${VIX_SOURCE_DIR}/tests/sdk_http_tls_consumer"
      -B "${_root}/https-build" "-DCMAKE_PREFIX_PATH=${_relocated}"
      ${_consumer_flags}
    RESULT_VARIABLE _https_configure)
  if (NOT _https_configure EQUAL 0)
    message(FATAL_ERROR "Relocated HTTPS consumer configuration failed")
  endif()
  execute_process(
    COMMAND "${CMAKE_COMMAND}" --build "${_root}/https-build"
      --config "${VIX_CONFIGURATION}" --parallel 2
    RESULT_VARIABLE _https_build)
  if (NOT _https_build EQUAL 0)
    message(FATAL_ERROR "Relocated HTTPS consumer build failed")
  endif()
  vix_test_executable(_https_consumer_executable "${_root}/https-build" vix_https_installed_consumer)
  set(_https_run_command "${_https_consumer_executable}")
  if (DEFINED _managed_runtime_lib)
    set(_runtime_library_path "${_managed_runtime_lib}")
    if (DEFINED ENV{LD_LIBRARY_PATH} AND NOT "$ENV{LD_LIBRARY_PATH}" STREQUAL "")
      string(APPEND _runtime_library_path ":$ENV{LD_LIBRARY_PATH}")
    endif()
    set(_https_run_command "${CMAKE_COMMAND}" -E env
      "LD_LIBRARY_PATH=${_runtime_library_path}" "${_https_consumer_executable}")
  endif()
  execute_process(
    COMMAND ${_https_run_command}
    RESULT_VARIABLE _https_run
    OUTPUT_VARIABLE _https_output
    ERROR_VARIABLE _https_error
    ECHO_ERROR_VARIABLE)
  if (NOT _https_run EQUAL 0)
    message(FATAL_ERROR "Relocated HTTPS consumer runtime failed (${_https_run})\n${_https_output}${_https_error}")
  endif()
endif()

file(REMOVE_RECURSE "${_root}")
