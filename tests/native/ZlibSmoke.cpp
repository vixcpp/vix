#include <zlib.h>

#include <array>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <iostream>
#include <memory>
#include <stdexcept>

namespace fs = std::filesystem;
namespace
{
  struct Root
  {
    fs::path path;
    Root()
    {
      for (unsigned attempt = 0; attempt < 100; ++attempt)
      {
        const auto candidate = fs::temp_directory_path() / ("vix native zlib " +
            std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()) + "-" + std::to_string(attempt));
        if (fs::create_directory(candidate)) { path = candidate; return; }
      }
      throw std::runtime_error("cannot claim zlib fixture directory");
    }
    ~Root() { std::error_code ignored; fs::remove_all(path, ignored); }
  };
  using Gzip = std::unique_ptr<gzFile_s, decltype(&gzclose)>;
  Gzip open(const fs::path &path, const char *mode)
  {
#ifdef _WIN32
    return Gzip{gzopen_w(path.c_str(), mode), &gzclose};
#else
    return Gzip{gzopen(path.c_str(), mode), &gzclose};
#endif
  }
}
int main()
{
  std::array<std::uint8_t, 4096> input{}, restored{};
  input.fill(41);
  std::array<std::uint8_t, 8192> compressed{};
  auto size = static_cast<uLongf>(compressed.size());
  if (std::strcmp(zlibVersion(), ZLIB_VERSION) != 0 ||
      compressBound(static_cast<uLong>(input.size())) > compressed.size() ||
      compress2(compressed.data(), &size, input.data(), static_cast<uLong>(input.size()), 6) != Z_OK)
    return 1;
  auto restoredSize = static_cast<uLongf>(restored.size());
  if (uncompress(restored.data(), &restoredSize, compressed.data(), size) != Z_OK ||
      restoredSize != input.size() || restored != input)
    return 2;
  Root root;
  const auto path = root.path / "payload.gz";
  auto output = open(path, "wb");
  if (!output || gzwrite(output.get(), input.data(), static_cast<unsigned>(input.size())) != static_cast<int>(input.size())) return 3;
  if (gzclose(output.release()) != Z_OK) return 4;
  auto file = open(path, "rb");
  if (!file || gzread(file.get(), restored.data(), static_cast<unsigned>(restored.size())) != static_cast<int>(restored.size()) || restored != input)
    return 5;
  std::uint8_t extra = 0;
  if (gzread(file.get(), &extra, 1) != 0 || !gzeof(file.get())) return 6;
  if (gzclose(file.release()) != Z_OK) return 7;
  std::cout << "Native zlib: PASS\n";
}
