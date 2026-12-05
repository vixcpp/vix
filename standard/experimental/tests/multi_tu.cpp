#include <vix/Print.hpp>
#include <atomic>
#include <string>
#include <thread>
extern bool other_tu();
int main()
{
  std::atomic<bool> ok{true};
  std::thread other([&] {
    for (int n = 0; n < 20; ++n)
      if (!other_tu()) ok = false;
  });
  for (int n = 0; n < 20; ++n)
    if (!vix::print("A", std::string(30000, 'a'))) ok = false;
  other.join();
  return ok ? 0 : 1;
}
