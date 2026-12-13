#include <vix/Print.hpp>
#include <vix/files/Files.hpp>

#include <cstddef>

int main(int argc, char **argv)
{
  if (argc != 2) return 2;
  auto path = vix::files::Path::from_utf8(argv[1]);
  if (!path) return 3;
  std::size_t total = 0;
  for (int attempt = 0; attempt < 64; ++attempt)
  {
    auto content = vix::files::read_utf8(path.value(), vix::files::ReadLimit{1048576});
    if (!content) return 4;
    total += content.value().size();
  }
  vix::print(total);
}
