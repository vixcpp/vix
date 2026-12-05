# Assertions remain active in tests, including Release. Remove the Release
# definition in this test directory instead of passing a conflicting /U or -U
# option, which MSVC reports as D9025. Production targets retain NDEBUG.
if(MSVC)
  string(REPLACE "/DNDEBUG" "" CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE}")
elseif(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang|AppleClang")
  string(REPLACE "-DNDEBUG" "" CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE}")
endif()

find_package(Threads REQUIRED)
if(CMAKE_SYSTEM_NAME MATCHES "^(Linux|Darwin)$")
add_executable(vix_tls_i0b_private_driver_test
  private_driver_test.cpp
)
target_compile_features(vix_tls_i0b_private_driver_test PRIVATE cxx_std_20)
target_compile_definitions(vix_tls_i0b_private_driver_test PRIVATE
  VIX_TLS_TEST_HOOKS=1
  VIX_NETWORK_TEST_CAPTURE=1
)
target_include_directories(vix_tls_i0b_private_driver_test PRIVATE
  ../src
  ../../network/src
)
find_package(Threads REQUIRED)
target_link_libraries(vix_tls_i0b_private_driver_test PRIVATE
  vix::tls_experimental
  vix_network
  vix::standard
  OpenSSL::SSL
  OpenSSL::Crypto
  Threads::Threads
)
add_test(NAME vix_tls_i0b_private_driver_test COMMAND vix_tls_i0b_private_driver_test)
set_tests_properties(vix_tls_i0b_private_driver_test PROPERTIES TIMEOUT 60)
endif()

if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
  add_executable(vix_tls_i0b_memory_qualification memory_qualification.cpp)
  target_compile_features(vix_tls_i0b_memory_qualification PRIVATE cxx_std_20)
  target_compile_definitions(vix_tls_i0b_memory_qualification PRIVATE
    VIX_TLS_TEST_HOOKS=1 VIX_NETWORK_TEST_CAPTURE=1)
  target_include_directories(vix_tls_i0b_memory_qualification PRIVATE
    ../src ../../network/src)
  target_link_libraries(vix_tls_i0b_memory_qualification PRIVATE
    vix::tls_experimental vix_network vix::standard Threads::Threads)
  add_test(NAME vix_tls_i0b_memory_qualification COMMAND vix_tls_i0b_memory_qualification)
  set_tests_properties(vix_tls_i0b_memory_qualification PROPERTIES TIMEOUT 60)
  add_library(vix_tls_i0b_exchange_memory_probe SHARED ExchangeMemoryProbe.cpp)
  target_compile_features(vix_tls_i0b_exchange_memory_probe PRIVATE cxx_std_20)
endif()
