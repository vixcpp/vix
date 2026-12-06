#include <vix/Args.hpp>

#include <cstdlib>
#include <cstring>
#include <exception>

namespace
{
  [[noreturn]] void expected_termination() noexcept { std::_Exit(42); }
}

int main(int argc, char **argv)
{
  std::set_terminate(expected_termination);
  if (argc != 2)
    return 1;
  const char *mode = argv[1];
  char program[] = "app";
  char *only_program[] = {program, nullptr};
  char *null_program[] = {nullptr, nullptr};
  char *null_user[] = {program, nullptr, nullptr};

  if (std::strcmp(mode, "negative") == 0)
    (void)vix::args(-1, nullptr);
  else if (std::strcmp(mode, "null_metadata") == 0)
    (void)vix::args(2, nullptr);
  else if (std::strcmp(mode, "null_program") == 0)
    (void)vix::args(1, null_program).program();
  else if (std::strcmp(mode, "null_user") == 0)
    (void)vix::args(2, null_user)[0];
  else if (std::strcmp(mode, "null_iteration") == 0)
    (void)*vix::args(2, null_user).begin();
  else if (std::strcmp(mode, "bounds") == 0)
    (void)vix::args(1, only_program)[0];
  else if (std::strcmp(mode, "end_dereference") == 0)
    (void)*vix::args(1, only_program).end();
  else if (std::strcmp(mode, "end_increment") == 0)
  {
    auto it = vix::args(1, only_program).end();
    ++it;
  }
  return 1;
}
