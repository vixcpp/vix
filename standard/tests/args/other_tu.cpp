#include <vix/Args.hpp>

#include <string_view>

std::string_view other_translation_unit(int argc, char **argv)
{
  auto a = vix::args(argc, argv);
  return *a.begin();
}
