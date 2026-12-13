# Installed full-SDK tests need the same managed OpenSSL payload as a staged
# distribution before native usage metadata is generated at install time.
function(vix_test_stage_managed_openssl prefix)
  if(NOT DEFINED VIX_OPENSSL_ROOT_DIR OR VIX_OPENSSL_ROOT_DIR STREQUAL "")
    return()
  endif()
  set(_source "${VIX_OPENSSL_ROOT_DIR}")
  if(NOT EXISTS "${_source}/include/openssl/ssl.h" OR
     NOT EXISTS "${_source}/lib64/libssl.so.3" OR
     NOT EXISTS "${_source}/lib64/libcrypto.so.3")
    return()
  endif()
  file(MAKE_DIRECTORY "${prefix}/include" "${prefix}/lib64")
  file(COPY "${_source}/include/openssl" DESTINATION "${prefix}/include")
  file(COPY "${_source}/lib64/libssl.so.3"
       "${_source}/lib64/libcrypto.so.3" DESTINATION "${prefix}/lib64")
  file(CREATE_LINK libssl.so.3 "${prefix}/lib64/libssl.so" SYMBOLIC)
  file(CREATE_LINK libcrypto.so.3 "${prefix}/lib64/libcrypto.so" SYMBOLIC)
endfunction()
