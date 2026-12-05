#include <vix/Print.hpp>
#include <array>
#include <cassert>
#include <charconv>
#include <cstdint>
#include <cstdio>
#include <deque>
#include <list>
#include <limits>
#include <span>
#include <string>
#include <vector>

static_assert(vix::print_detail::staging_bytes == 1024);
static_assert(sizeof(vix::print_detail::Writer) <= 2048);

template <std::size_t N> struct Nested {
  using type = std::array<typename Nested<N - 1>::type, 1>;
};
template <> struct Nested<0> { using type = int; };

template <typename F>
std::pair<bool, std::string> capture(F callback)
{
  std::FILE *file = std::tmpfile();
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
  for (const double number : {std::numeric_limits<double>::denorm_min(),
                              std::numeric_limits<double>::min(),
                              std::numeric_limits<double>::max()})
  {
    const auto encoded = capture([&](auto &w) {
      return vix::print_detail::write_value(w, number);
    });
    double decoded = 0;
    const auto parsed = std::from_chars(encoded.second.data(),
                                        encoded.second.data() + encoded.second.size(), decoded);
    assert(encoded.first && parsed.ec == std::errc{} &&
           parsed.ptr == encoded.second.data() + encoded.second.size() && decoded == number);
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
