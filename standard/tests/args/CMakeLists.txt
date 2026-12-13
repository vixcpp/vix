function(vix_standard_args_target name)
  add_executable(${name} ${ARGN})
  target_compile_features(${name} PRIVATE cxx_std_20)
  target_link_libraries(${name} PRIVATE vix::standard)
  if(MSVC)
    target_compile_options(${name} PRIVATE /W4 /WX /permissive-)
  else()
    target_compile_options(${name} PRIVATE -Wall -Wextra -Werror -pedantic)
  endif()
endfunction()

vix_standard_args_target(vix_standard_args_basic basic.cpp)
vix_standard_args_target(vix_standard_args_multi_tu multi_tu.cpp other_tu.cpp)
vix_standard_args_target(vix_standard_args_fault fault.cpp)
vix_standard_args_target(vix_standard_args_fault_ndebug fault.cpp)
target_compile_definitions(vix_standard_args_fault_ndebug PRIVATE NDEBUG)
add_test(NAME vix_standard_args_basic COMMAND vix_standard_args_basic)
add_test(NAME vix_standard_args_multi_tu COMMAND vix_standard_args_multi_tu)
foreach(case negative null_metadata null_program null_user null_iteration bounds
             end_dereference end_increment)
  add_test(NAME vix_standard_args_fault_${case}
    COMMAND vix_standard_args_fault ${case})
  set_tests_properties(vix_standard_args_fault_${case} PROPERTIES WILL_FAIL TRUE)
  add_test(NAME vix_standard_args_fault_ndebug_${case}
    COMMAND vix_standard_args_fault_ndebug ${case})
  set_tests_properties(vix_standard_args_fault_ndebug_${case}
    PROPERTIES WILL_FAIL TRUE)
endforeach()

add_library(vix_standard_args_noexcept OBJECT noexcept_usage.cpp)
target_link_libraries(vix_standard_args_noexcept PRIVATE vix::standard)
target_compile_features(vix_standard_args_noexcept PRIVATE cxx_std_20)
if(MSVC)
  target_compile_options(vix_standard_args_noexcept PRIVATE /W4 /WX /permissive- /EHs-c-)
else()
  target_compile_options(vix_standard_args_noexcept PRIVATE
    -Wall -Wextra -Werror -pedantic -fno-exceptions)
endif()

add_custom_target(vix_standard_args_check DEPENDS
  vix_standard_args_basic vix_standard_args_multi_tu
  vix_standard_args_fault vix_standard_args_fault_ndebug
  vix_standard_args_noexcept)
