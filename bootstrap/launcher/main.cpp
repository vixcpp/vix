#include <vix/engine/BootstrapLauncher.hpp>
#include <vix/bootstrap/FrontendText.hpp>
#include <exception>
#include <iostream>
#include <string>
#include <string_view>
#include <vector>

namespace
{
  namespace b = vix::engine::bootstrap;
  using vix::bootstrap::frontend::text;
  int launcher_main(int argc, char **argv)
  {
    if (argc == 2 && std::string_view{argv[1]} == "--help")
    {
      std::cout << "Usage: vix-bootstrap PLAN SOURCE-DIRECTORY STATE-DIRECTORY\n"
                   "Execute an Engine-generated, host-specific bootstrap plan.\n"
                   "Requires its declared local toolchain and verified sources.\n";
      return 0;
    }
    if (argc != 4) { std::cerr << "vix-bootstrap: expected a plan, source directory and state directory\n"; return 2; }
    try
    {
      const auto read = b::read(b::path_from_utf8(argv[1]));
      if (!read.plan) { text(std::cerr, read.issue); std::cerr << '\n'; return 2; }
      b::LaunchOptions options; options.forwardInterrupts = true;
      const auto result = b::launch(*read.plan, b::path_from_utf8(argv[2]), b::path_from_utf8(argv[3]), options);
      if (!result.succeeded)
      {
        text(std::cerr, result.issue); std::cerr << '\n';
        return result.cancelled ? 130 : 1;
      }
      for (const auto &artifact : result.artifacts)
      { std::cout << "Artifact: "; text(std::cout, b::path_to_utf8(artifact)); std::cout << '\n'; }
      return 0;
    }
    catch (const std::exception &error) { text(std::cerr, error.what()); std::cerr << '\n'; return 1; }
  }
}
#ifdef _WIN32
int wmain(int argc, wchar_t **argv)
{
  try
  {
    std::vector<std::string> owned;
    for (int index = 0; index < argc; ++index) owned.push_back(b::path_to_utf8(std::filesystem::path{argv[index]}));
    std::vector<char *> arguments;
    for (auto &argument : owned) arguments.push_back(argument.data());
    arguments.push_back(nullptr);
    return launcher_main(argc, arguments.data());
  }
  catch (const std::exception &error) { text(std::cerr, error.what()); std::cerr << '\n'; return 1; }
}
#else
int main(int argc, char **argv) { return launcher_main(argc, argv); }
#endif
