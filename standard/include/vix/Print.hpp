/**
 * @file Print.hpp
 * @brief Synchronous, buffered-acceptance convenience output.
 *
 * Vix Print is available on qualified native Linux, Windows, and macOS
 * targets. Android and WASI remain unavailable pending runtime and thread
 * qualification; direct inclusion reports this contract explicitly.
 */
#ifndef VIX_PRINT_HPP
#define VIX_PRINT_HPP

#if defined(__wasi__) || defined(__ANDROID__)
#error "vix::print is unavailable on Android and WASI until stdout and synchronization receive runtime qualification"
#endif

#include <array>
#include <charconv>
#include <cmath>
#include <concepts>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <deque>
#include <initializer_list>
#include <limits>
#include <list>
#include <memory>
#include <mutex>
#include <span>
#include <string>
#include <string_view>
#include <system_error>
#include <type_traits>
#include <vector>

namespace vix::print_detail
{
  inline constexpr std::size_t staging_bytes = 1024;
  inline constexpr std::size_t max_nesting = 16;

  inline std::mutex &stdout_mutex() noexcept
  {
    static std::mutex mutex;
    return mutex;
  }

  class Writer
  {
  public:
    explicit Writer(std::FILE *stream = stdout) noexcept : stream_(stream) {}

    bool append(std::string_view text) noexcept
    {
      if (!ok_) return false;
      while (!text.empty())
      {
        if (used_ == buffer_.size() && !flush_chunk())
          return false;
        const auto count = (text.size() < buffer_.size() - used_)
                               ? text.size()
                               : buffer_.size() - used_;
        std::memcpy(buffer_.data() + used_, text.data(), count);
        used_ += count;
        text.remove_prefix(count);
      }
      return true;
    }

    bool finish() noexcept
    {
      if (!ok_)
        return false;
      if (used_ != 0)
      {
        const auto requested = used_;
        const auto written = std::fwrite(buffer_.data(), 1, requested, stream_);
        used_ = 0;
        if (written != requested)
          ok_ = false;
      }
      return ok_ && std::ferror(stream_) == 0;
    }

    bool good() const noexcept { return ok_; }

  private:
    bool flush_chunk() noexcept
    {
      const auto requested = used_;
      const auto written = std::fwrite(buffer_.data(), 1, requested, stream_);
      used_ = 0;
      if (written != requested)
        ok_ = false;
      return ok_;
    }

    std::array<char, staging_bytes> buffer_{};
    std::FILE *stream_;
    std::size_t used_{};
    bool ok_{true};
  };

  template <typename T>
  inline constexpr bool is_string_like_v =
      std::same_as<std::remove_cvref_t<T>, std::string> ||
      std::same_as<std::remove_cvref_t<T>, std::string_view> ||
      (std::is_array_v<std::remove_reference_t<T>> &&
       std::same_as<std::remove_cv_t<std::remove_extent_t<std::remove_reference_t<T>>>, char>) ||
      std::same_as<std::remove_cvref_t<T>, const char *> ||
      std::same_as<std::remove_cvref_t<T>, char *>;

  template <typename T> inline constexpr bool supported_container_v = false;
  template <typename T>
  inline constexpr bool supported_container_v<std::vector<T, std::allocator<T>>> = true;
  template <typename T, std::size_t N>
  inline constexpr bool supported_container_v<std::array<T, N>> = true;
  template <typename T>
  inline constexpr bool supported_container_v<std::deque<T, std::allocator<T>>> = true;
  template <typename T>
  inline constexpr bool supported_container_v<std::list<T, std::allocator<T>>> = true;
  template <typename T, std::size_t N>
  inline constexpr bool supported_container_v<std::span<T, N>> = true;
  template <typename T>
  inline constexpr bool supported_container_v<std::initializer_list<T>> = true;

  template <typename T>
  concept FiniteContainer = supported_container_v<std::remove_cvref_t<T>>;

  inline bool write_escaped_string(Writer &writer, std::string_view value) noexcept
  {
    if (!writer.append("\"")) return false;
    for (const char raw : value)
    {
      const auto ch = static_cast<unsigned char>(raw);
      switch (ch)
      {
      case '"': if (!writer.append("\\\"")) return false; break;
      case '\\': if (!writer.append("\\\\")) return false; break;
      case '\b': if (!writer.append("\\b")) return false; break;
      case '\f': if (!writer.append("\\f")) return false; break;
      case '\n': if (!writer.append("\\n")) return false; break;
      case '\r': if (!writer.append("\\r")) return false; break;
      case '\t': if (!writer.append("\\t")) return false; break;
      default:
        if (ch < 0x20)
        {
          constexpr char hex[] = "0123456789abcdef";
          const char escaped[] = {'\\', 'u', '0', '0', hex[ch >> 4], hex[ch & 0xf]};
          if (!writer.append({escaped, sizeof escaped})) return false;
        }
        else
        {
          const char byte = static_cast<char>(ch);
          if (!writer.append({&byte, 1})) return false;
        }
      }
    }
    return writer.append("\"");
  }

  template <typename T>
  bool write_value(Writer &writer, const T &value, std::size_t depth = 0) noexcept
  {
    using U = std::remove_cvref_t<T>;
    if constexpr (std::same_as<U, bool>)
    {
      return writer.append(value ? "true" : "false");
    }
    else if constexpr (std::same_as<U, char>)
    {
      const char byte = value;
      return depth == 0 ? writer.append({&byte, 1})
                        : write_escaped_string(writer, {&byte, 1});
    }
    else if constexpr (std::is_integral_v<U> && !std::same_as<U, wchar_t> &&
                       !std::same_as<U, char8_t> && !std::same_as<U, char16_t> &&
                       !std::same_as<U, char32_t>)
    {
      char bytes[std::numeric_limits<U>::digits10 + 4]{};
      const auto result = std::to_chars(bytes, bytes + sizeof bytes, value);
      return result.ec == std::errc{} && writer.append({bytes, result.ptr});
    }
    else if constexpr (std::is_floating_point_v<U>)
    {
      if (std::isnan(value)) return writer.append("nan");
      if (std::isinf(value)) return writer.append(std::signbit(value) ? "-inf" : "inf");
      char bytes[128]{};
      const auto result = std::to_chars(bytes, bytes + sizeof bytes, value,
                                        std::chars_format::general);
      return result.ec == std::errc{} && writer.append({bytes, result.ptr});
    }
    else if constexpr (std::same_as<U, std::string> || std::same_as<U, std::string_view>)
    {
      return writer.append(value);
    }
    else if constexpr (std::is_array_v<std::remove_reference_t<T>> &&
                       std::same_as<std::remove_cv_t<std::remove_extent_t<std::remove_reference_t<T>>>, char>)
    {
      constexpr auto extent = std::extent_v<std::remove_reference_t<T>>;
      const auto length = extent != 0 && value[extent - 1] == '\0' ? extent - 1 : extent;
      return writer.append({value, length});
    }
    else if constexpr (std::same_as<U, const char *> || std::same_as<U, char *>)
    {
      return value == nullptr ? writer.append("<null>") : writer.append(value);
    }
    else if constexpr (FiniteContainer<T>)
    {
      if (depth >= max_nesting) return false;
      if (!writer.append("[")) return false;
      bool first = true;
      for (const auto &element : value)
      {
        if (!first && !writer.append(", ")) return false;
        first = false;
        if constexpr (is_string_like_v<decltype(element)>)
        {
          std::string_view view;
          if constexpr (std::same_as<std::remove_cvref_t<decltype(element)>, std::string> ||
                        std::same_as<std::remove_cvref_t<decltype(element)>, std::string_view>)
            view = element;
          else if constexpr (std::is_array_v<std::remove_reference_t<decltype(element)>>)
          {
            constexpr auto extent = std::extent_v<std::remove_reference_t<decltype(element)>>;
            view = {element, extent != 0 && element[extent - 1] == '\0' ? extent - 1 : extent};
          }
          else
          {
            if (element == nullptr) view = "<null>";
            else view = element;
          }
          if (!write_escaped_string(writer, view)) return false;
        }
        else if constexpr (std::same_as<U, std::vector<bool>>)
        {
          if (!write_value(writer, static_cast<bool>(element), depth + 1)) return false;
        }
        else if (!write_value(writer, element, depth + 1)) return false;
      }
      return writer.append("]");
    }
    else
    {
      static_assert(!sizeof(U),
                    "vix::print does not support this type; use a supported scalar or finite standard container");
      return false;
    }
  }
} // namespace vix::print_detail

namespace vix
{
  /**
   * Write space-separated values and a newline to stdout.
   *
   * A true result means the call accepted all bytes into stdout's C stream
   * without detecting an error during this call. It does not imply fflush,
   * durable storage, or downstream consumption. Later stream failures may
   * occur after a true result. For POSIX broken pipes, the process's SIGPIPE
   * disposition applies; this function does not change it.
   *
   * Each call is serialized with other vix::print calls in this process.
   * External stdout writers are not coordinated. Containers nest at most 16
   * levels; a depth or write error returns false, potentially after a prefix
   * has already been written. A non-null C string must be valid and terminated.
   */
  template <typename... Values>
  bool print(const Values &...values) noexcept
  {
    std::lock_guard lock(print_detail::stdout_mutex());
    print_detail::Writer writer(stdout);
    bool ok = true;
    bool first = true;
    if constexpr (sizeof...(Values) != 0)
    {
      const auto emit_one = [&](const auto &value) {
        if (!first) ok = ok && writer.append(" ");
        first = false;
        ok = ok && print_detail::write_value(writer, value);
      };
      (emit_one(values), ...);
    }
    ok = ok && writer.append("\n");
    return ok && writer.finish();
  }
} // namespace vix

#endif // VIX_PRINT_HPP
