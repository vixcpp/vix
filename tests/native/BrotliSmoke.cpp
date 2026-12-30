#include <brotli/encode.h>

#include <array>
#include <cstdint>
#include <cstring>
#include <iostream>

int main()
{
  std::array<std::uint8_t, 4096> input{};
  input.fill(41);
  std::array<std::uint8_t, 8192> first{}, second{};
  auto firstSize = first.size(), secondSize = second.size();
  const auto encode = [&](auto &output, std::size_t &size) {
    return BrotliEncoderCompress(5, BROTLI_DEFAULT_WINDOW, BROTLI_MODE_GENERIC,
                                input.size(), input.data(), &size, output.data());
  };
  if (!encode(first, firstSize) || !encode(second, secondSize) ||
      firstSize == 0 || firstSize >= input.size() || firstSize != secondSize ||
      std::memcmp(first.data(), second.data(), firstSize) != 0)
    return 1;
  if (BrotliEncoderVersion() == 0) return 2;
  std::cout << "Native Brotli encoder: PASS\n";
}
