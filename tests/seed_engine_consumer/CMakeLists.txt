cmake_minimum_required(VERSION 3.23)
project(vix_seed_package_consumer LANGUAGES C CXX)

# External Engine package consumption only. This fixture prepares reference
# data on a new host; neither the source bootstrap nor internal Vix builds
# invoke it. The frontend source is shared with the native Seed target.
set(VIX_SOURCE_ROOT "" CACHE PATH "Exact authorized Vix source checkout")
if(NOT IS_ABSOLUTE "${VIX_SOURCE_ROOT}" OR
   NOT EXISTS "${VIX_SOURCE_ROOT}/bootstrap/seed/main.cpp" OR
   NOT EXISTS "${VIX_SOURCE_ROOT}/bootstrap/include/vix/bootstrap/FrontendText.hpp")
  message(FATAL_ERROR "The Seed consumer requires its explicit verified source checkout")
endif()
find_package(vix_engine 0.1.0 EXACT CONFIG REQUIRED)
add_executable(seed_consumer "${VIX_SOURCE_ROOT}/bootstrap/seed/main.cpp")
target_include_directories(seed_consumer PRIVATE "${VIX_SOURCE_ROOT}/bootstrap/include")
target_compile_features(seed_consumer PRIVATE cxx_std_20)
target_link_libraries(seed_consumer PRIVATE vix::engine)
if(MSVC)
  target_compile_options(seed_consumer PRIVATE /W4 /WX /permissive-)
elseif(MINGW)
  target_compile_options(seed_consumer PRIVATE -Wall -Wextra -Werror -pedantic)
  target_link_options(seed_consumer PRIVATE -municode)
else()
  target_compile_options(seed_consumer PRIVATE -Wall -Wextra -Werror -pedantic)
endif()
