#ifndef VIX_BOOTSTRAP_FRONTEND_TEXT_HPP
#define VIX_BOOTSTRAP_FRONTEND_TEXT_HPP
#include <cstddef>
#include <cstdint>
#include <ostream>
#include <string_view>

namespace vix::bootstrap::frontend
{
  // One-line, bounded-memory presentation. Preserve valid Unicode text while
  // escaping terminal controls and invalid UTF-8 bytes supplied by evidence.
  inline void text(std::ostream &stream, std::string_view value)
  {
    constexpr char digits[] = "0123456789abcdef";
    for (std::size_t offset = 0; offset < value.size();)
    {
      const auto byte = static_cast<unsigned char>(value[offset]);
      if (byte < 0x80)
      {
        if (byte < 32 || byte == 127) stream << "\\x" << digits[byte >> 4] << digits[byte & 15];
        else stream.put(value[offset]);
        ++offset; continue;
      }
      const std::size_t count = byte >= 0xc2 && byte <= 0xdf ? 2 : byte >= 0xe0 && byte <= 0xef ? 3 : byte >= 0xf0 && byte <= 0xf4 ? 4 : 0;
      bool valid = count != 0 && count <= value.size() - offset;
      std::uint32_t point = count == 2 ? byte & 0x1fu : count == 3 ? byte & 0x0fu : byte & 0x07u;
      if (valid)
        for (std::size_t index = 1; index < count; ++index)
        {
          const auto next = static_cast<unsigned char>(value[offset + index]);
          if (next < 0x80 || next > 0xbf) { valid = false; break; }
          point = (point << 6) | (next & 0x3fu);
        }
      if (valid && ((count == 3 && point < 0x800) || (count == 4 && point < 0x10000) ||
                    point > 0x10ffff || (point >= 0xd800 && point <= 0xdfff))) valid = false;
      if (!valid)
      {
        stream << "\\x" << digits[byte >> 4] << digits[byte & 15];
        ++offset; continue;
      }
      if (point >= 0x80 && point <= 0x9f)
        stream << "\\u00" << digits[point >> 4] << digits[point & 15];
      else
        stream.write(value.data() + offset, static_cast<std::streamsize>(count));
      offset += count;
    }
  }
}
#endif
