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
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <deque>
#include <forward_list>
#include <initializer_list>
#include <limits>
#include <list>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <set>
#include <span>
#include <string>
#include <string_view>
#include <system_error>
#include <type_traits>
#include <tuple>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <variant>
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

  template <typename T> inline constexpr bool supported_text_v = false;
  template <typename Char, typename Traits, typename Allocator>
  inline constexpr bool supported_text_v<std::basic_string<Char, Traits, Allocator>> =
      std::same_as<Char, char> || std::same_as<Char, char8_t>;
  template <typename Char, typename Traits>
  inline constexpr bool supported_text_v<std::basic_string_view<Char, Traits>> =
      std::same_as<Char, char> || std::same_as<Char, char8_t>;

  template <typename T>
  inline constexpr bool is_string_like_v =
      supported_text_v<std::remove_cvref_t<T>> ||
      (std::is_array_v<std::remove_reference_t<T>> &&
       (std::same_as<std::remove_cv_t<std::remove_extent_t<std::remove_reference_t<T>>>, char> ||
        std::same_as<std::remove_cv_t<std::remove_extent_t<std::remove_reference_t<T>>>, char8_t>)) ||
      std::same_as<std::remove_cvref_t<T>, const char *> ||
      std::same_as<std::remove_cvref_t<T>, char *> ||
      std::same_as<std::remove_cvref_t<T>, const char8_t *> ||
      std::same_as<std::remove_cvref_t<T>, char8_t *>;

  template <typename T> inline constexpr bool supported_container_v = false;
  template <typename T, typename Allocator>
  inline constexpr bool supported_container_v<std::vector<T, Allocator>> = true;
  template <typename T, std::size_t N>
  inline constexpr bool supported_container_v<std::array<T, N>> = true;
  template <typename T, typename Allocator>
  inline constexpr bool supported_container_v<std::deque<T, Allocator>> = true;
  template <typename T, typename Allocator>
  inline constexpr bool supported_container_v<std::list<T, Allocator>> = true;
  template <typename T, typename Allocator>
  inline constexpr bool supported_container_v<std::forward_list<T, Allocator>> = true;
  template <typename Key, typename Compare, typename Allocator>
  inline constexpr bool supported_container_v<std::set<Key, Compare, Allocator>> = true;
  template <typename Key, typename Compare, typename Allocator>
  inline constexpr bool supported_container_v<std::multiset<Key, Compare, Allocator>> = true;
  template <typename Key, typename Hash, typename Equal, typename Allocator>
  inline constexpr bool supported_container_v<std::unordered_set<Key, Hash, Equal, Allocator>> = true;
  template <typename Key, typename Hash, typename Equal, typename Allocator>
  inline constexpr bool supported_container_v<std::unordered_multiset<Key, Hash, Equal, Allocator>> = true;
  template <typename T, std::size_t N>
  inline constexpr bool supported_container_v<std::span<T, N>> = true;
  template <typename T>
  inline constexpr bool supported_container_v<std::initializer_list<T>> = true;

  template <typename T> inline constexpr bool supported_map_v = false;
  template <typename Key, typename Value, typename Compare, typename Allocator>
  inline constexpr bool supported_map_v<std::map<Key, Value, Compare, Allocator>> = true;
  template <typename Key, typename Value, typename Compare, typename Allocator>
  inline constexpr bool supported_map_v<std::multimap<Key, Value, Compare, Allocator>> = true;
  template <typename Key, typename Value, typename Hash, typename Equal, typename Allocator>
  inline constexpr bool supported_map_v<std::unordered_map<Key, Value, Hash, Equal, Allocator>> = true;
  template <typename Key, typename Value, typename Hash, typename Equal, typename Allocator>
  inline constexpr bool supported_map_v<std::unordered_multimap<Key, Value, Hash, Equal, Allocator>> = true;

  template <typename T> inline constexpr bool supported_pair_v = false;
  template <typename First, typename Second>
  inline constexpr bool supported_pair_v<std::pair<First, Second>> = true;
  template <typename T> inline constexpr bool supported_tuple_v = false;
  template <typename... Values>
  inline constexpr bool supported_tuple_v<std::tuple<Values...>> = true;
  template <typename T> inline constexpr bool supported_optional_v = false;
  template <typename Value>
  inline constexpr bool supported_optional_v<std::optional<Value>> = true;
  template <typename T> inline constexpr bool supported_variant_v = false;
  template <typename... Values>
  inline constexpr bool supported_variant_v<std::variant<Values...>> = true;
  template <typename T> inline constexpr bool supported_vector_bool_v = false;
  template <typename Allocator>
  inline constexpr bool supported_vector_bool_v<std::vector<bool, Allocator>> = true;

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
  bool write_value(Writer &writer, const T &value, std::size_t depth = 0) noexcept;

  template <typename T>
  std::string_view text_bytes(const T &value) noexcept
  {
    using U = std::remove_cvref_t<T>;
    if constexpr (supported_text_v<U>)
      return {reinterpret_cast<const char *>(value.data()), value.size()};
    else if constexpr (std::is_array_v<std::remove_reference_t<T>>)
    {
      constexpr auto extent = std::extent_v<std::remove_reference_t<T>>;
      const auto length = extent != 0 && value[extent - 1] == 0 ? extent - 1 : extent;
      return {reinterpret_cast<const char *>(value), length};
    }
    else
    {
      if (value == nullptr) return "<null>";
      if constexpr (std::same_as<std::remove_cv_t<std::remove_pointer_t<U>>, char8_t>)
        return {reinterpret_cast<const char *>(value), std::char_traits<char8_t>::length(value)};
      else
        return value;
    }
  }

  template <typename T>
  bool write_nested_value(Writer &writer, const T &value, std::size_t depth) noexcept
  {
    if constexpr (is_string_like_v<T>)
      return write_escaped_string(writer, text_bytes(value));
    else
      return write_value(writer, value, depth);
  }

  template <typename T>
  bool write_value(Writer &writer, const T &value, std::size_t depth) noexcept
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
    else if constexpr (std::same_as<U, char8_t>)
    {
      return write_value(writer, static_cast<unsigned int>(value), depth);
    }
    else if constexpr (is_string_like_v<T>)
    {
      return writer.append(text_bytes(value));
    }
    else if constexpr (std::same_as<U, std::nullptr_t>)
    {
      return writer.append("<null>");
    }
    else if constexpr (std::same_as<U, std::byte>)
    {
      return write_value(writer, std::to_integer<unsigned int>(value), depth);
    }
    else if constexpr (std::is_enum_v<U>)
    {
      return write_value(writer, static_cast<std::underlying_type_t<U>>(value), depth);
    }
    else if constexpr (std::is_pointer_v<U> &&
                       (std::is_object_v<std::remove_pointer_t<U>> ||
                        std::is_void_v<std::remove_pointer_t<U>>))
    {
      if (value == nullptr) return writer.append("<null>");
      char bytes[2 * sizeof(void *) + 1]{};
      const auto address = reinterpret_cast<std::uintptr_t>(value);
      const auto encoded = std::to_chars(bytes, bytes + sizeof bytes, address, 16);
      return encoded.ec == std::errc{} && writer.append("0x") &&
             writer.append({bytes, encoded.ptr});
    }
    else if constexpr (std::is_array_v<std::remove_reference_t<T>>)
    {
      if (depth >= max_nesting || !writer.append("[")) return false;
      bool first = true;
      for (const auto &element : value)
      {
        if (!first && !writer.append(", ")) return false;
        first = false;
        if (!write_nested_value(writer, element, depth + 1)) return false;
      }
      return writer.append("]");
    }
    else if constexpr (supported_map_v<U>)
    {
      if (depth >= max_nesting || !writer.append("{")) return false;
      bool first = true;
      for (const auto &[key, mapped] : value)
      {
        if (!first && !writer.append(", ")) return false;
        first = false;
        if (!write_nested_value(writer, key, depth + 1) ||
            !writer.append(": ") ||
            !write_nested_value(writer, mapped, depth + 1)) return false;
      }
      return writer.append("}");
    }
    else if constexpr (supported_pair_v<U>)
    {
      return depth < max_nesting && writer.append("(") &&
             write_nested_value(writer, value.first, depth + 1) &&
             writer.append(", ") &&
             write_nested_value(writer, value.second, depth + 1) &&
             writer.append(")");
    }
    else if constexpr (supported_tuple_v<U>)
    {
      if (depth >= max_nesting || !writer.append("(")) return false;
      bool ok = true;
      if constexpr (std::tuple_size_v<U> != 0)
      {
        bool first = true;
        std::apply([&](const auto &...elements)
        {
          const auto emit = [&](const auto &element)
          {
            if (!ok) return;
            if (!first) ok = writer.append(", ");
            first = false;
            ok = ok && write_nested_value(writer, element, depth + 1);
          };
          (emit(elements), ...);
        }, value);
      }
      return ok && writer.append(")");
    }
    else if constexpr (supported_optional_v<U>)
    {
      if (depth >= max_nesting) return false;
      if (!value) return writer.append("nullopt");
      return writer.append("optional(") &&
             write_nested_value(writer, *value, depth + 1) && writer.append(")");
    }
    else if constexpr (supported_variant_v<U>)
    {
      if (depth >= max_nesting) return false;
      if (value.valueless_by_exception()) return writer.append("<valueless>");
      char index[std::numeric_limits<std::size_t>::digits10 + 3]{};
      const auto encoded = std::to_chars(index, index + sizeof index, value.index());
      return encoded.ec == std::errc{} && writer.append("variant[") &&
             writer.append({index, encoded.ptr}) && writer.append("](") &&
             std::visit([&](const auto &active)
             { return write_nested_value(writer, active, depth + 1); }, value) &&
             writer.append(")");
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
        if constexpr (supported_vector_bool_v<U>)
        {
          if (!write_value(writer, static_cast<bool>(element), depth + 1)) return false;
        }
        else if (!write_nested_value(writer, element, depth + 1)) return false;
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
   * External stdout writers are not coordinated. Bounded native arrays,
   * array, vector, deque, list, forward_list, span, initializer_list, and
   * ordered or unordered sets use brackets. Ordered or unordered maps use
   * braces; all associative containers keep their iteration order and
   * duplicate entries. Pairs and tuples use parentheses, optionals use
   * optional(...) or nullopt, and variants use variant[index](...) or
   * <valueless>. Nested text is quoted and escaped. Supported allocator-aware
   * containers accept non-default allocators.
   * Enums and std::byte use decimal values. Object pointers use addresses or
   * <null>; pointed-to objects are never read. Narrow and char8_t text is
   * emitted as bytes, including invalid UTF-8 and embedded NULs in bounded
   * inputs; no transcoding or validation is performed. A standalone char8_t
   * is one numeric code unit. Non-null C-string pointers must be valid and
   * terminated, while bounded character arrays need no terminator. Wide,
   * UTF-16, UTF-32, function pointers and arbitrary ranges are unsupported.
   * Compound values nest at most 16 levels; a depth or write error returns
   * false, potentially after a prefix has already been written.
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
