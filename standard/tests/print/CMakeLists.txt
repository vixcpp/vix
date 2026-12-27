find_package(Python3 COMPONENTS Interpreter QUIET)

function(vix_standard_print_target name)
  add_executable(${name} ${ARGN})
  target_compile_features(${name} PRIVATE cxx_std_20)
  target_link_libraries(${name} PRIVATE vix::standard Threads::Threads)
  if(MSVC)
    target_compile_options(${name} PRIVATE /W4 /WX /permissive-)
  else()
    target_compile_options(${name} PRIVATE -Wall -Wextra -Werror -pedantic)
  endif()
endfunction()

vix_standard_print_target(vix_standard_print_internal print_test.cpp)
vix_standard_print_target(vix_standard_print_standalone standalone.cpp)
vix_standard_print_target(vix_standard_print_umbrella umbrella.cpp)
vix_standard_print_target(vix_standard_print_public public_test.cpp)
vix_standard_print_target(vix_standard_print_multi_tu multi_tu.cpp other_tu.cpp)
add_custom_target(vix_standard_print_check DEPENDS
  vix_standard_print_internal vix_standard_print_standalone
  vix_standard_print_umbrella vix_standard_print_public
  vix_standard_print_multi_tu)

add_test(NAME vix_standard_print_internal COMMAND vix_standard_print_internal)
add_test(NAME vix_standard_print_standalone COMMAND vix_standard_print_standalone)
add_test(NAME vix_standard_print_umbrella COMMAND vix_standard_print_umbrella)
if(Python3_Interpreter_FOUND)
  add_test(NAME vix_standard_print_public
    COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/run.py"
            "$<TARGET_FILE:vix_standard_print_public>"
            "$<TARGET_FILE:vix_standard_print_multi_tu>" --portable)
  if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    add_test(NAME vix_standard_print_failures
      COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/run.py"
              "$<TARGET_FILE:vix_standard_print_public>"
              "$<TARGET_FILE:vix_standard_print_multi_tu>")
  endif()
endif()

foreach(source unsupported.cpp unsupported_range.cpp unsupported_nested.cpp
    unsupported_function_pointer.cpp unsupported_member_pointer.cpp
    unsupported_wide.cpp unsupported_wide_scalar.cpp unsupported_utf16.cpp
    unsupported_utf16_string.cpp unsupported_utf32.cpp unsupported_utf32_view.cpp)
  set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)
  try_compile(rejected
    "${CMAKE_CURRENT_BINARY_DIR}/reject-${source}"
    SOURCES "${CMAKE_CURRENT_SOURCE_DIR}/${source}"
    CMAKE_FLAGS
      "-DCMAKE_CXX_STANDARD=20"
      "-DCMAKE_CXX_STANDARD_REQUIRED=ON"
      "-DINCLUDE_DIRECTORIES=${CMAKE_CURRENT_LIST_DIR}/../../include"
    OUTPUT_VARIABLE diagnostic)
  if(rejected)
    message(FATAL_ERROR "${source} unexpectedly compiled")
  endif()
  if(NOT diagnostic MATCHES "vix::print does not support this type")
    message(FATAL_ERROR "${source} failed for the wrong reason:\n${diagnostic}")
  endif()
endforeach()
