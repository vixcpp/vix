#include <vix/Result.hpp>
#include <vix/env/GetNative.hpp>
#include <vix/error/ErrorCode.hpp>
#include <vix/path/Join.hpp>

#include <iostream>

int main()
{
  const auto joined = vix::path::join("native", "foundations");
  if (!joined || joined.value().find("foundations") == std::string::npos)
    return 1;
  // Missing is a valid observation; the key is never installed in the process.
  const auto value = vix::env::get_native("VIX_NATIVE_FOUNDATIONS_SMOKE_OPTIONAL");
  if (!value && value.error().code() != vix::error::ErrorCode::NotFound)
    return 2;
  std::cout << "Native foundations: PASS\n";
  return 0;
}
