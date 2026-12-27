#include <vix/Print.hpp>
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <forward_list>
#include <list>
#include <limits>
#include <map>
#include <memory_resource>
#include <new>
#include <optional>
#include <set>
#include <span>
#include <string>
#include <string_view>
#include <tuple>
#include <type_traits>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <variant>
#include <vector>

static_assert(vix::print_detail::staging_bytes == 1024);
static_assert(sizeof(vix::print_detail::Writer) <= 2048);

template <std::size_t N> struct Nested {
  using type = std::array<typename Nested<N - 1>::type, 1>;
};
template <> struct Nested<0> { using type = int; };

#ifdef __cpp_exceptions
template <typename T> struct FailingAllocator {
  using value_type = T;
  using is_always_equal = std::false_type;
  FailingAllocator() noexcept = default;
  FailingAllocator(const FailingAllocator &) noexcept = default;
  template <typename U> FailingAllocator(const FailingAllocator<U> &) noexcept {}
  FailingAllocator(FailingAllocator &&) noexcept(false) {}
  T *allocate(std::size_t) { throw std::bad_alloc{}; }
  void deallocate(T *pointer, std::size_t) noexcept { ::operator delete(pointer); }
  template <typename U>
  bool operator==(const FailingAllocator<U> &) const noexcept { return true; }
};
#endif

template <typename F>
std::pair<bool, std::string> capture(F callback)
{
  std::FILE *file = nullptr;
#ifdef _MSC_VER
  const auto opened = ::tmpfile_s(&file);
  assert(opened == 0);
#else
  file = std::tmpfile();
#endif
  assert(file);
  vix::print_detail::Writer writer(file);
  const bool ok = callback(writer) && writer.finish();
  std::rewind(file);
  std::string result;
  for (int ch; (ch = std::fgetc(file)) != EOF;)
    result.push_back(static_cast<char>(ch));
  std::fclose(file);
  return {ok, result};
}

int main()
{
  const auto scalar = capture([](auto &w) {
    return vix::print_detail::write_value(w, true) && w.append(" ") &&
      vix::print_detail::write_value(w, std::int64_t{INT64_MIN}) && w.append(" ") &&
      vix::print_detail::write_value(w, std::uint64_t{UINT64_MAX}) && w.append(" ") &&
      vix::print_detail::write_value(w, -0.0) && w.append(" ") &&
      vix::print_detail::write_value(w, std::numeric_limits<double>::infinity()) && w.append(" ") &&
      vix::print_detail::write_value(w, std::numeric_limits<double>::quiet_NaN());
  });
  assert(scalar.first && scalar.second ==
    "true -9223372036854775808 18446744073709551615 -0 inf nan");
  const auto floating_types = capture([](auto &w) {
    return vix::print_detail::write_value(w, 1.25f) && w.append(" ") &&
      vix::print_detail::write_value(w, 1.25L);
  });
  assert(floating_types.first && floating_types.second == "1.25 1.25");
  const auto integer_types = capture([](auto &w) {
    return vix::print_detail::write_value(w, static_cast<signed char>(-3)) && w.append(" ") &&
      vix::print_detail::write_value(w, static_cast<unsigned char>(3)) && w.append(" ") &&
      vix::print_detail::write_value(w, static_cast<short>(-2)) && w.append(" ") &&
      vix::print_detail::write_value(w, static_cast<unsigned short>(2)) && w.append(" ") &&
      vix::print_detail::write_value(w, -4L) && w.append(" ") &&
      vix::print_detail::write_value(w, 4UL) && w.append(" ") &&
      vix::print_detail::write_value(w, -5LL) && w.append(" ") &&
      vix::print_detail::write_value(w, 5ULL);
  });
  assert(integer_types.first && integer_types.second == "-3 3 -2 2 -4 4 -5 5");
  const auto nested = capture([](auto &w) {
    return vix::print_detail::write_value(w, std::vector<std::vector<std::string>>{{"a\n", "x\"y"}, {"\\"}});
  });
  assert(nested.first && nested.second ==
    "[[\"a\\n\", \"x\\\"y\"], [\"\\\\\"]]");
  const auto empty = capture([](auto &w) {
    return vix::print_detail::write_value(w, std::vector<int>{});
  });
  assert(empty.first && empty.second == "[]");
  const auto chars = capture([](auto &w) {
    return vix::print_detail::write_value(w, 'x') && w.append(" ") &&
      vix::print_detail::write_value(w, std::vector<char>{'x', '\n'});
  });
  assert(chars.first && chars.second == "x [\"x\", \"\\n\"]");
  const auto null_strings = capture([](auto &w) {
    return vix::print_detail::write_value(w, static_cast<const char *>(nullptr)) &&
      w.append(" ") && vix::print_detail::write_value(w,
        std::vector<const char *>{nullptr, "x"});
  });
  assert(null_strings.first && null_strings.second == "<null> [\"<null>\", \"x\"]");
  for (const double number : {std::numeric_limits<double>::denorm_min(),
                              std::numeric_limits<double>::min(),
                              std::numeric_limits<double>::max()})
  {
    const auto encoded = capture([&](auto &w) {
      return vix::print_detail::write_value(w, number);
    });
    char *end = nullptr;
    const double decoded = std::strtod(encoded.second.c_str(), &end);
    assert(encoded.first && end == encoded.second.c_str() + encoded.second.size() &&
           decoded == number);
  }
  const std::string oversized(2 * 1024 * 1024 + 17, 'x');
  const auto large = capture([&](auto &w) { return w.append(oversized); });
  assert(large.first && large.second == oversized);
  const auto large_c_string = capture([&](auto &w) {
    return vix::print_detail::write_value(w, oversized.c_str());
  });
  assert(large_c_string.first && large_c_string.second == oversized);
  const auto containers = capture([](auto &w) {
    const int values[] = {1, 2};
    return vix::print_detail::write_value(w, std::deque<int>{1, 2}) && w.append(" ") &&
      vix::print_detail::write_value(w, std::list<int>{1, 2}) && w.append(" ") &&
      vix::print_detail::write_value(w, std::span<const int>(values)) && w.append(" ") &&
      vix::print_detail::write_value(w, std::vector<bool>{true, false}) && w.append(" ") &&
      vix::print_detail::write_value(w, std::initializer_list<int>{1, 2});
  });
  assert(containers.first && containers.second ==
    "[1, 2] [1, 2] [1, 2] [true, false] [1, 2]");
  const auto arrays = capture([](auto &w) {
    int values[] = {1, 2, 3};
    const int constant[] = {4, 5};
    const int matrix[2][2] = {{1, 2}, {3, 4}};
    const char bounded[] = {'a', 'b'};
    return vix::print_detail::write_value(w, values) && w.append(" ") &&
      vix::print_detail::write_value(w, constant) && w.append(" ") &&
      vix::print_detail::write_value(w, matrix) && w.append(" ") &&
      vix::print_detail::write_value(w, bounded);
  });
  assert(arrays.first && arrays.second == "[1, 2, 3] [4, 5] [[1, 2], [3, 4]] ab");
  const auto allocated = capture([](auto &w) {
    std::pmr::vector<int> numbers{1, 2, 3};
    std::pmr::vector<bool> bits{true, false};
    std::pmr::list<int> linked{4, 5};
    return vix::print_detail::write_value(w, std::forward_list<int>{1, 2, 3}) &&
      w.append(" ") && vix::print_detail::write_value(w, numbers) &&
      w.append(" ") && vix::print_detail::write_value(w, bits) &&
      w.append(" ") && vix::print_detail::write_value(w, linked);
  });
  assert(allocated.first && allocated.second ==
    "[1, 2, 3] [1, 2, 3] [true, false] [4, 5]");
  const auto allocated_associative = capture([](auto &w) {
    std::pmr::set<int> ordered{3, 1, 2};
    std::pmr::map<std::string, int> keyed{{"x", 10}};
    return vix::print_detail::write_value(w, ordered) && w.append(" ") &&
      vix::print_detail::write_value(w, keyed);
  });
  assert(allocated_associative.first && allocated_associative.second ==
    "[1, 2, 3] {\"x\": 10}");
  const auto associative = capture([](auto &w) {
    return vix::print_detail::write_value(w, std::set<int>{3, 1, 2}) && w.append(" ") &&
      vix::print_detail::write_value(w, std::multiset<int>{2, 1, 2}) && w.append(" ") &&
      vix::print_detail::write_value(w, std::map<std::string, int>{{"x", 10}, {"y", 20}}) &&
      w.append(" ") && vix::print_detail::write_value(w,
        std::multimap<std::string, int>{{"x", 1}, {"x", 2}}) && w.append(" ") &&
      vix::print_detail::write_value(w, std::map<int, int>{});
  });
  assert(associative.first && associative.second ==
    "[1, 2, 3] [1, 2, 2] {\"x\": 10, \"y\": 20} {\"x\": 1, \"x\": 2} {}");
  const std::unordered_set<int> unordered_values{1, 2, 3};
  std::string unordered_expected = "[";
  for (const auto element : unordered_values)
  {
    if (unordered_expected.size() > 1) unordered_expected += ", ";
    unordered_expected += std::to_string(element);
  }
  unordered_expected += ']';
  const auto unordered_output = capture([&](auto &w) {
    return vix::print_detail::write_value(w, unordered_values);
  });
  assert(unordered_output.first && unordered_output.second == unordered_expected);
  const std::unordered_multiset<int> unordered_duplicates{1, 1, 2};
  std::string duplicates_expected = "[";
  for (const auto element : unordered_duplicates)
  {
    if (duplicates_expected.size() > 1) duplicates_expected += ", ";
    duplicates_expected += std::to_string(element);
  }
  duplicates_expected += ']';
  const auto duplicates_output = capture([&](auto &w) {
    return vix::print_detail::write_value(w, unordered_duplicates);
  });
  assert(duplicates_output.first && duplicates_output.second == duplicates_expected);
  const std::unordered_map<std::string, int> unordered_map_entries{{"x", 1}, {"y", 2}};
  std::string map_expected = "{";
  for (const auto &[key, mapped] : unordered_map_entries)
  {
    if (map_expected.size() > 1) map_expected += ", ";
    map_expected += '"' + key + "\": " + std::to_string(mapped);
  }
  map_expected += '}';
  const auto map_output = capture([&](auto &w) {
    return vix::print_detail::write_value(w, unordered_map_entries);
  });
  assert(map_output.first && map_output.second == map_expected);
  const std::unordered_multimap<std::string, int> unordered_entries{{"x", 1}, {"x", 2}};
  std::string entries_expected = "{";
  for (const auto &[key, mapped] : unordered_entries)
  {
    if (entries_expected.size() > 1) entries_expected += ", ";
    entries_expected += '"' + key + "\": " + std::to_string(mapped);
  }
  entries_expected += '}';
  const auto entries_output = capture([&](auto &w) {
    return vix::print_detail::write_value(w, unordered_entries);
  });
  assert(entries_output.first && entries_output.second == entries_expected);
  const auto compounds = capture([](auto &w) {
    return vix::print_detail::write_value(w, std::pair{10, 20}) && w.append(" ") &&
      vix::print_detail::write_value(w, std::tuple{42, true, "Vix"}) && w.append(" ") &&
      vix::print_detail::write_value(w, std::tuple<>{}) && w.append(" ") &&
      vix::print_detail::write_value(w,
        std::vector<std::pair<int, int>>{{1, 2}, {3, 4}}) && w.append(" ") &&
      vix::print_detail::write_value(w, std::optional<int>{42}) && w.append(" ") &&
      vix::print_detail::write_value(w, std::optional<int>{}) && w.append(" ") &&
      vix::print_detail::write_value(w, std::variant<int, std::string>{42});
  });
  assert(compounds.first && compounds.second ==
    "(10, 20) (42, true, \"Vix\") () [(1, 2), (3, 4)] optional(42) nullopt variant[0](42)");
  const auto nested_compounds = capture([](auto &w) {
    return vix::print_detail::write_value(w,
      std::map<std::string, std::vector<int>>{{"values", {1, 2}}}) && w.append(" ") &&
      vix::print_detail::write_value(w,
        std::optional<std::variant<std::string, int>>{
          std::variant<std::string, int>{std::in_place_index<0>, "x\n"}});
  });
  assert(nested_compounds.first && nested_compounds.second ==
    "{\"values\": [1, 2]} optional(variant[0](\"x\\n\"))");
  enum class Scoped : int { negative = -3 };
  enum Plain { positive = 7 };
  int pointed = 42;
  const auto scalar_extensions = capture([&](auto &w) {
    return vix::print_detail::write_value(w, Scoped::negative) && w.append(" ") &&
      vix::print_detail::write_value(w, positive) && w.append(" ") &&
      vix::print_detail::write_value(w, std::byte{42}) && w.append(" ") &&
      vix::print_detail::write_value(w, nullptr) && w.append(" ") &&
      vix::print_detail::write_value(w, static_cast<int *>(nullptr)) && w.append(" ") &&
      vix::print_detail::write_value(w, &pointed);
  });
  assert(scalar_extensions.first &&
    scalar_extensions.second.starts_with("-3 7 42 <null> <null> 0x"));
  const auto unicode = capture([](auto &w) {
    const char8_t bounded[] = {u8'a', u8'b'};
    const std::u8string embedded{u8"a\0b", 3};
    return vix::print_detail::write_value(w, u8"\u00e9") && w.append(" ") &&
      vix::print_detail::write_value(w, std::u8string_view{u8"\u00e9"}) &&
      w.append(" ") && vix::print_detail::write_value(w, bounded) && w.append(" ") &&
      vix::print_detail::write_value(w, char8_t{0xc3}) && w.append(" ") &&
      vix::print_detail::write_value(w, embedded) && w.append(" ") &&
      vix::print_detail::write_value(w, std::vector<std::u8string>{u8"\u00e9"});
  });
  constexpr char unicode_expected[] = "\xc3\xa9 \xc3\xa9 ab 195 a\0b [\"\xc3\xa9\"]";
  assert(unicode.first && unicode.second ==
    std::string(unicode_expected, sizeof(unicode_expected) - 1));
  const auto invalid_utf8 = capture([](auto &w) {
    const std::u8string invalid{char8_t{0xc3}, u8'x'};
    return vix::print_detail::write_value(w, invalid) && w.append(" ") &&
      vix::print_detail::write_value(w, std::vector<std::u8string>{invalid});
  });
  assert(invalid_utf8.first && invalid_utf8.second ==
    std::string("\xc3x [\"\xc3x\"]"));
#ifdef __cpp_exceptions
  using FailingDeque = std::deque<int, FailingAllocator<int>>;
  std::variant<int, FailingDeque> valueless{42};
  bool allocation_failed = false;
  try { valueless.emplace<FailingDeque>(std::size_t{1}); }
  catch (const std::bad_alloc &) { allocation_failed = true; }
  const auto valueless_output = capture([&](auto &w) {
    return vix::print_detail::write_value(w, valueless);
  });
  assert(allocation_failed && valueless_output.first);
  assert(valueless_output.second ==
    (valueless.valueless_by_exception() ? "<valueless>" : "42"));
#endif
  const auto deep = capture([](auto &w) {
    return vix::print_detail::write_value(w, std::vector<int>{1}, 16);
  });
  assert(!deep.first && deep.second.empty());
  const auto at_depth = capture([](auto &w) {
    return vix::print_detail::write_value(w, typename Nested<16>::type{});
  });
  assert(at_depth.first && at_depth.second ==
    std::string(16, '[') + "0" + std::string(16, ']'));
  const auto beyond_depth = capture([](auto &w) {
    return vix::print_detail::write_value(w, typename Nested<17>::type{});
  });
  assert(!beyond_depth.first && beyond_depth.second.empty());
  if (false) { vix::print("Hello"); vix::print("Age:", 25); vix::print(); }
}
