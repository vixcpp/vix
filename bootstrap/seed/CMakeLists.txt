cmake_minimum_required(VERSION 3.20)
project(vix_seed LANGUAGES CXX)

# Transitional construction only. Seed itself loads projects through Engine;
# it never invokes CMake, fetches dependencies, or finds an installed Vix SDK.
if (NOT TARGET vix::engine)
  get_filename_component(VIX_SEED_SOURCE_ROOT "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
  find_package(nlohmann_json 3.11 CONFIG REQUIRED)
  if (NOT TARGET nlohmann_json::nlohmann_json)
    message(FATAL_ERROR "Seed requires a local nlohmann_json CMake target.")
  endif()
  set(VIX_UMBRELLA_BUILD ON)
  set(VIX_ENGINE_FETCH_JSON OFF CACHE BOOL "" FORCE)
  set(VIX_ENGINE_BUILD_TESTS OFF CACHE BOOL "" FORCE)
  set(VIX_JSON_FORCE_BUNDLED OFF CACHE BOOL "" FORCE)
  foreach(component error path env json)
    string(TOUPPER "${component}" component_upper)
    set(VIX_${component_upper}_BUILD_TESTS OFF CACHE BOOL "" FORCE)
    add_subdirectory("${VIX_SEED_SOURCE_ROOT}/modules/${component}" "foundations/${component}")
  endforeach()
  add_subdirectory("${VIX_SEED_SOURCE_ROOT}/modules/engine" engine)
endif()

add_executable(vix_seed main.cpp)
set_target_properties(vix_seed PROPERTIES OUTPUT_NAME vix-seed CXX_EXTENSIONS OFF)
target_compile_features(vix_seed PRIVATE cxx_std_20)
get_filename_component(VIX_BOOTSTRAP_FRONTEND_INCLUDE "${CMAKE_CURRENT_SOURCE_DIR}/../include" ABSOLUTE)
target_include_directories(vix_seed PRIVATE "${VIX_BOOTSTRAP_FRONTEND_INCLUDE}")
target_link_libraries(vix_seed PRIVATE vix::engine)
if (MSVC)
  target_compile_options(vix_seed PRIVATE /W4 /WX /permissive-)
else()
  target_compile_options(vix_seed PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wsign-conversion -Wshadow -Werror)
endif()
if (MINGW)
  target_link_options(vix_seed PRIVATE -municode)
endif()

option(VIX_SEED_BUILD_TESTS "Build targeted Seed frontend tests" OFF)
if (VIX_SEED_BUILD_TESTS)
  enable_testing()
  find_package(Python3 3.11 REQUIRED COMPONENTS Interpreter)
  add_test(NAME vix_bootstrap_source_preparation
    COMMAND "${Python3_EXECUTABLE}" -B
      "${CMAKE_CURRENT_SOURCE_DIR}/../../tests/bootstrap_source_preparation.py")
  set_tests_properties(vix_bootstrap_source_preparation PROPERTIES TIMEOUT 30 RUN_SERIAL TRUE)
  add_test(NAME vix_seed_frontend
    COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/frontend.py"
      --seed "$<TARGET_FILE:vix_seed>" --compiler "${CMAKE_CXX_COMPILER}")
  set_tests_properties(vix_seed_frontend PROPERTIES TIMEOUT 120 RUN_SERIAL TRUE)
  add_subdirectory("${CMAKE_CURRENT_SOURCE_DIR}/../launcher" bootstrap-launcher)
  add_test(NAME vix_seed_bootstrap
    COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/bootstrap.py"
      --seed "$<TARGET_FILE:vix_seed>" --launcher "$<TARGET_FILE:vix_bootstrap>" --compiler "${CMAKE_CXX_COMPILER}")
  set_tests_properties(vix_seed_bootstrap PROPERTIES TIMEOUT 120 RUN_SERIAL TRUE)
  # Real recipe fixture for the installed Linux /usr tool/SDK profile. Other
  # layouts and host platforms require their own qualified recipe variants.
  if (CMAKE_SYSTEM_NAME STREQUAL "Linux" AND CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang"
      AND CMAKE_CXX_COMPILER MATCHES "^/usr/" AND NOT CMAKE_CROSSCOMPILING)
    get_filename_component(_seed_compiler_directory "${CMAKE_CXX_COMPILER}" DIRECTORY)
    if (CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
      find_program(VIX_SEED_RECIPE_TEST_CC NAMES gcc cc HINTS "${_seed_compiler_directory}" REQUIRED)
    else()
      find_program(VIX_SEED_RECIPE_TEST_CC NAMES clang cc HINTS "${_seed_compiler_directory}" REQUIRED)
    endif()
    add_test(NAME vix_seed_bootstrap_recipe
      COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/recipe.py"
        --seed "$<TARGET_FILE:vix_seed>" --launcher "$<TARGET_FILE:vix_bootstrap>"
        --compiler "${CMAKE_CXX_COMPILER}" --c-compiler "${VIX_SEED_RECIPE_TEST_CC}" --tool-root /usr Recipe)
    set_tests_properties(vix_seed_bootstrap_recipe PROPERTIES TIMEOUT 120 RUN_SERIAL TRUE)
    add_test(NAME vix_seed_actual_compiler_dependencies
      COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/recipe.py"
        --seed "$<TARGET_FILE:vix_seed>" --launcher "$<TARGET_FILE:vix_bootstrap>"
        --compiler "${CMAKE_CXX_COMPILER}" --c-compiler "${VIX_SEED_RECIPE_TEST_CC}" --tool-root /usr ActualCompilerDependencies)
    set_tests_properties(vix_seed_actual_compiler_dependencies PROPERTIES TIMEOUT 120 RUN_SERIAL TRUE)
  endif()
  add_executable(vix_seed_engine_bootstrap_contract "${CMAKE_CURRENT_SOURCE_DIR}/../../modules/engine/tests/NativeBootstrapPlanTests.cpp")
  target_compile_definitions(vix_seed_engine_bootstrap_contract PRIVATE VIX_ENGINE_TEST_COMPILER="${CMAKE_CXX_COMPILER}")
  target_link_libraries(vix_seed_engine_bootstrap_contract PRIVATE vix::engine vix::env)
  add_test(NAME vix_seed_engine_bootstrap_contract COMMAND vix_seed_engine_bootstrap_contract)
  set_tests_properties(vix_seed_engine_bootstrap_contract PROPERTIES TIMEOUT 60 RUN_SERIAL TRUE)
  add_executable(vix_seed_msvc_recipe_contract "${CMAKE_CURRENT_SOURCE_DIR}/../../modules/engine/tests/BootstrapMsvcRecipeTests.cpp")
  target_link_libraries(vix_seed_msvc_recipe_contract PRIVATE vix::engine vix::env nlohmann_json::nlohmann_json)
  add_test(NAME vix_seed_msvc_recipe_contract COMMAND vix_seed_msvc_recipe_contract)
  set_tests_properties(vix_seed_msvc_recipe_contract PROPERTIES TIMEOUT 30 RUN_SERIAL TRUE)
endif()
