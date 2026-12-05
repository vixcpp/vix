cmake_minimum_required(VERSION 3.23)
project(vix_print_candidate LANGUAGES CXX)
enable_testing()
# Keep assertions active in Release test binaries without conflicting /U flags.
if(MSVC)
  string(REPLACE "/DNDEBUG" "" CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE}")
else()
  string(REPLACE "-DNDEBUG" "" CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE}")
endif()
find_package(Threads REQUIRED)
find_package(Python3 COMPONENTS Interpreter REQUIRED)

function(vix_print_candidate_target name)
  add_executable(${name} ${ARGN})
  target_compile_features(${name} PRIVATE cxx_std_20)
  target_include_directories(${name} PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/include")
  target_link_libraries(${name} PRIVATE Threads::Threads)
  if(MSVC)
    target_compile_options(${name} PRIVATE /W4 /WX /permissive-)
  else()
    target_compile_options(${name} PRIVATE -Wall -Wextra -Werror -pedantic)
  endif()
endfunction()

vix_print_candidate_target(vix_print_candidate_internal tests/print_test.cpp)
vix_print_candidate_target(vix_print_candidate_standalone tests/standalone.cpp)
vix_print_candidate_target(vix_print_candidate_public tests/public_test.cpp)
vix_print_candidate_target(vix_print_candidate_multi_tu
  tests/multi_tu.cpp tests/other_tu.cpp)
add_test(NAME vix_print_candidate_internal COMMAND vix_print_candidate_internal)
add_test(NAME vix_print_candidate_standalone COMMAND vix_print_candidate_standalone)
add_test(NAME vix_print_candidate_public
  COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/run.py"
          "$<TARGET_FILE:vix_print_candidate_public>"
          "$<TARGET_FILE:vix_print_candidate_multi_tu>" --portable)

foreach(source unsupported.cpp unsupported_range.cpp)
  set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)
  try_compile(rejected
    "${CMAKE_CURRENT_BINARY_DIR}/reject-${source}"
    SOURCES "${CMAKE_CURRENT_SOURCE_DIR}/tests/${source}"
    CMAKE_FLAGS
      "-DCMAKE_CXX_STANDARD=20"
      "-DCMAKE_CXX_STANDARD_REQUIRED=ON"
      "-DINCLUDE_DIRECTORIES=${CMAKE_CURRENT_SOURCE_DIR}/include"
    OUTPUT_VARIABLE diagnostic)
  if(rejected)
    message(FATAL_ERROR "${source} unexpectedly compiled")
  endif()
  if(NOT diagnostic MATCHES "vix::print does not support this type")
    message(FATAL_ERROR "${source} failed for the wrong reason:\n${diagnostic}")
  endif()
endforeach()
