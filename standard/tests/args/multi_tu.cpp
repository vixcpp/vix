#include <vix/Args.hpp>
#include <vix/standard.hpp>

#include <string_view>

std::string_view other_translation_unit(int argc, char **argv);

int main()
{
  char program[] = "application";
  char text[] = "white space";
  char *raw[] = {program, text, nullptr};
  auto a = vix::args(2, raw);
  return a.program() == "application" && a[0] == "white space" &&
                 other_translation_unit(2, raw) == "white space"
             ? 0
             : 1;
}
