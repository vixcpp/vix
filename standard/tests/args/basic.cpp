#include <vix/Args.hpp>

#include <concepts>
#include <cstddef>
#include <cstdlib>
#include <exception>
#include <iterator>
#include <ranges>
#include <string>
#include <string_view>
#include <type_traits>

static_assert(std::is_trivially_copyable_v<vix::Arguments>);
static_assert(std::forward_iterator<vix::Arguments::iterator>);
static_assert(std::ranges::forward_range<vix::Arguments>);
static_assert(std::same_as<decltype(*std::declval<vix::Arguments::iterator>()),
                           std::string_view>);
static_assert(std::same_as<decltype(std::declval<vix::Arguments>()[0]),
                           std::string_view>);

namespace
{
  std::size_t allocations = 0;
  void *(*volatile allocate_bytes)(std::size_t) = &std::malloc;
  void (*volatile release_bytes)(void *) = &std::free;
}

void *operator new(std::size_t n)
{
  ++allocations;
  if (void *p = allocate_bytes(n))
    return p;
  std::terminate();
}
void operator delete(void *p) noexcept { release_bytes(p); }
void operator delete(void *p, std::size_t) noexcept { release_bytes(p); }

int main()
{
  auto zero = vix::args(0, nullptr);
  if (!zero.empty() || zero.size() != 0 || !zero.program().empty() ||
      zero.begin() != zero.end())
    return 1;

  char program[] = "app";
  char empty[] = "";
  char spaced[] = "two words";
  std::string long_text(100000, 'x');
  char *raw[] = {program, empty, spaced, long_text.data(), nullptr};
  if (vix::args(0, raw).begin() != vix::args(0, raw).end())
    return 8;
  if (!vix::args(1, raw).empty())
    return 2;

  const auto before = allocations;
  auto a = vix::args(4, raw);
  if (a.size() != 3 || a.empty() || a.program() != "app" ||
      !a[0].empty() || a[1] != "two words" || a[2].size() != 100000)
    return 3;
  std::size_t seen = 0;
  for (std::string_view item : a)
  {
    if (item != a[seen++])
      return 4;
  }
  if (seen != 3 || std::ranges::distance(a) != 3 || allocations != before)
    return 5;
  auto cursor = a.begin();
  if (*cursor++ != "" || *cursor != "two words")
    return 9;

  spaced[0] = 'T';
  if (a[1] != "Two words")
    return 6;
  raw[2] = empty;
  if (!a[1].empty())
    return 7;
  return 0;
}
