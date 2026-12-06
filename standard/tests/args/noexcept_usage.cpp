#include <vix/Args.hpp>

int use_args_without_exceptions(int argc, char **argv)
{
  auto a = vix::args(argc, argv);
  return static_cast<int>(a.size());
}
