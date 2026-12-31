cmake_minimum_required(VERSION 3.20)
project(vix_bootstrap LANGUAGES CXX)

# Transitional convenience build. This exact launcher closure also compiles
# directly with a system C++20 toolchain and the verified local JSON headers.
# It shares Engine's native tool observations, without linking the full Engine,
# manifest parser, planner, scheduler, CLI or installed Vix SDK.
get_filename_component(VIX_BOOTSTRAP_ENGINE "${CMAKE_CURRENT_LIST_DIR}/../../modules/engine" ABSOLUTE)
get_filename_component(VIX_BOOTSTRAP_MODULES "${VIX_BOOTSTRAP_ENGINE}/.." ABSOLUTE)
find_package(Threads REQUIRED)
add_executable(vix_bootstrap main.cpp
  "${VIX_BOOTSTRAP_ENGINE}/src/BootstrapPlan.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/BootstrapRecipe.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/BootstrapRecipeResolution.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/BootstrapLauncher.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/ContentHash.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/DependencyFile.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/CompilerDependencyFile.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/ExecutableLookup.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/NativePlatform.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/NativeArtifactInfo.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/MsvcArgumentFile.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/Process.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/ProcessPosix.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/ProcessWindows.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/NativeLtoTools.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/NativeDriverLinkInputs.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/ToolIdentity.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/ObjectCache.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/BuildTask.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/NativeToolchain.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/NativeBuildState.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/NativeToolchainEnvironment.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/MsvcCompilerProbe.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/MsvcCompilerFacts.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/MsvcDependencyFile.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/MsvcNativeLinkInputs.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/NativeLinkOptions.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/AppleTextStub.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/AppleJsonTextStub.cpp"
  "${VIX_BOOTSTRAP_ENGINE}/src/CompileCommands.cpp"
  "${VIX_BOOTSTRAP_MODULES}/path/src/IsAbsolute.cpp"
  "${VIX_BOOTSTRAP_MODULES}/env/src/GetNative.cpp"
  "${VIX_BOOTSTRAP_MODULES}/env/src/Raw.cpp")
set_target_properties(vix_bootstrap PROPERTIES OUTPUT_NAME vix-bootstrap CXX_EXTENSIONS OFF)
target_compile_features(vix_bootstrap PRIVATE cxx_std_20)
get_filename_component(VIX_BOOTSTRAP_FRONTEND_INCLUDE "${CMAKE_CURRENT_SOURCE_DIR}/../include" ABSOLUTE)
target_include_directories(vix_bootstrap PRIVATE "${VIX_BOOTSTRAP_ENGINE}/include"
  "${VIX_BOOTSTRAP_MODULES}/env/include" "${VIX_BOOTSTRAP_MODULES}/path/include"
  "${VIX_BOOTSTRAP_MODULES}/error/include" "${VIX_BOOTSTRAP_ENGINE}/../../third_party/nlohmann-json/include"
  "${VIX_BOOTSTRAP_FRONTEND_INCLUDE}")
target_link_libraries(vix_bootstrap PRIVATE Threads::Threads)
if (WIN32)
  target_link_libraries(vix_bootstrap PRIVATE advapi32)
endif()
if (MSVC)
  target_compile_options(vix_bootstrap PRIVATE /W4 /WX /permissive-)
else()
  target_compile_options(vix_bootstrap PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wsign-conversion -Wshadow -Werror)
endif()
if (MINGW)
  target_link_options(vix_bootstrap PRIVATE -municode)
endif()
