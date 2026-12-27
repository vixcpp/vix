#include <vix/Print.hpp>
#include <array>
#include <atomic>
#include <csignal>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <deque>
#include <forward_list>
#include <initializer_list>
#include <list>
#include <map>
#include <memory_resource>
#include <optional>
#include <set>
#include <span>
#include <string>
#include <thread>
#include <tuple>
#include <unordered_map>
#include <unordered_set>
#include <variant>
#include <vector>

int main(int argc, char **argv)
{
  const std::string mode = argc > 1 ? argv[1] : "basic";
  if (mode == "basic")
  {
    if (!vix::print("Hello, world!") || !vix::print("%d literal") || !vix::print("Age:", 25) ||
        !vix::print(true, false, 3.14) ||
        !vix::print(std::vector<int>{1, 2, 3}) || !vix::print())
      return 1;
    return 0;
  }
  if (mode == "extended")
  {
    const int native[] = {1, 2, 3};
    const int matrix[][2] = {{1, 2}, {3, 4}};
    std::pmr::vector<int> allocated{1, 2, 3};
    return vix::print(native) && vix::print(matrix) &&
      vix::print(std::forward_list<int>{1, 2, 3}) && vix::print(allocated) &&
      vix::print(std::set<int>{3, 1, 2}) &&
      vix::print(std::map<std::string, int>{{"x", 10}, {"y", 20}}) &&
      vix::print(std::pair{10, 20}) &&
      vix::print(std::tuple{42, true, "Vix"}) &&
      vix::print(std::optional<int>{42}, std::optional<int>{}) &&
      vix::print(std::variant<int, std::string>{42}) &&
      vix::print(nullptr) && vix::print(u8"\u00e9") &&
      vix::print(std::vector<std::u8string>{u8"\u00e9"}) ? 0 : 1;
  }
  if (mode == "audit")
  {
    enum Plain { first = 1 };
    enum class Scoped { second = 2 };
    int values[] = {1, 2, 3};
    const int constant[] = {1, 2, 3};
    const int matrix[][2] = {{1, 2}, {3, 4}};
    int pointed = 42;
    std::pmr::vector<int> allocated{1, 2, 3};
    bool ok = true;
    ok &= vix::print(42);
    ok &= vix::print(1.25);
    ok &= vix::print(true);
    ok &= vix::print('x');
    ok &= vix::print("narrow");
    ok &= vix::print(std::string{"text"});
    ok &= vix::print(u8"\u00e9");
    ok &= vix::print(values);
    ok &= vix::print(constant);
    ok &= vix::print(matrix);
    ok &= vix::print(std::array{1, 2, 3});
    ok &= vix::print(std::vector{1, 2, 3});
    ok &= vix::print(std::vector<bool>{true, false});
    ok &= vix::print(std::deque{1, 2, 3});
    ok &= vix::print(std::list{1, 2, 3});
    ok &= vix::print(std::span{values});
    ok &= vix::print(std::initializer_list<int>{1, 2, 3});
    ok &= vix::print(std::forward_list<int>{1, 2, 3});
    ok &= vix::print(allocated);
    ok &= vix::print(std::set<int>{3, 1, 2});
    ok &= vix::print(std::unordered_set<int>{1, 2, 3});
    ok &= vix::print(std::map<std::string, int>{{"x", 10}});
    ok &= vix::print(std::unordered_map<std::string, int>{{"x", 10}});
    ok &= vix::print(std::pair{10, 20});
    ok &= vix::print(std::tuple{42, true, "Vix"});
    ok &= vix::print(std::optional<int>{42});
    ok &= vix::print(std::optional<int>{});
    ok &= vix::print(std::variant<int, std::string>{42});
    ok &= vix::print(first);
    ok &= vix::print(Scoped::second);
    ok &= vix::print(std::byte{42});
    ok &= vix::print(static_cast<const char *>(nullptr));
    ok &= vix::print(&pointed);
    ok &= vix::print(nullptr);
    ok &= vix::print(std::vector<std::vector<int>>{{1, 2}});
    ok &= vix::print(std::vector<std::string>{"x"});
    ok &= vix::print(std::vector<int>{});
    ok &= vix::print();
    ok &= vix::print(std::vector<std::pair<int, int>>{{1, 2}});
    return ok ? 0 : 1;
  }
  if (mode == "large")
    return vix::print(std::string(2 * 1024 * 1024 + 17, 'L')) ? 0 : 2;
  if (mode == "concurrent")
  {
    std::atomic<bool> ok{true};
    std::vector<std::thread> threads;
    for (int t = 0; t < 4; ++t)
      threads.emplace_back([&, t] {
        for (int n = 0; n < 40; ++n)
          if (!vix::print(t, std::string(n % 2 ? 30000 : 4, static_cast<char>('a' + t))))
            ok = false;
      });
    for (auto &thread : threads) thread.join();
    return ok ? 0 : 3;
  }
  if (mode == "deferred")
  {
    const bool accepted = vix::print("small");
    const int flushed = std::fflush(stdout);
    std::fprintf(stderr, "%d %d\n", accepted, flushed == 0);
    return 0;
  }
  #ifndef _WIN32
  if (mode == "broken-pipe-default")
    return vix::print(std::string(200000, 'x')) ? 0 : 4;
  if (mode == "broken-pipe")
  {
    std::signal(SIGPIPE, SIG_IGN); // Test process policy only; library does not change signals.
    const bool accepted = vix::print(std::string(200000, 'x'));
    std::fprintf(stderr, "%d\n", accepted);
    return accepted ? 4 : 0;
  }
  #endif
  return 5;
}
