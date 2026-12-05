#include <vix/Print.hpp>
#include <atomic>
#include <csignal>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>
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
