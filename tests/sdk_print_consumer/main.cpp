#include <vix/Print.hpp>
#include <vix/Input.hpp>
#include <vix/Args.hpp>
#include <vix/standard.hpp>
#include <array>
#include <type_traits>

int main()
{
  char program[] = "consumer";
  char value[] = "one two";
  char *raw[] = {program, value, nullptr};
  auto arguments = vix::args(2, raw);
  if (arguments.program() != "consumer" || arguments.size() != 1 ||
      arguments[0] != "one two")
    return 2;
  static_assert(std::is_same_v<decltype(vix::input()), vix::Result<std::string>>);
  static_assert(std::is_same_v<decltype(vix::input<int>()), vix::Result<int>>);
  vix::print("ordinary call");
  return vix::print("installed SDK", std::array<int, 2>{1, 2}) ? 0 : 1;
}
