#define main vix_private_driver_test_main_for_memory
#include "private_driver_test.cpp"
#undef main

#include <malloc.h>
#include <sys/resource.h>
#include <vector>

namespace
{
  void measure(const char *stage, std::size_t channels)
  {
    const auto allocator = mallinfo2();
    long pages{};
    long resident{};
    FILE *statm = std::fopen("/proc/self/statm", "r");
    assert(statm != nullptr);
    assert(std::fscanf(statm, "%ld %ld", &pages, &resident) == 2);
    std::fclose(statm);
    rusage usage{};
    assert(getrusage(RUSAGE_SELF, &usage) == 0);
    std::printf("MEMORY stage=%s channels=%zu live_alloc_bytes=%zu "
                "allocator_arena_bytes=%zu current_rss_kib=%ld peak_rss_kib=%ld\n",
                stage, channels, static_cast<std::size_t>(allocator.uordblks),
                static_cast<std::size_t>(allocator.arena),
                resident * sysconf(_SC_PAGESIZE) / 1024, usage.ru_maxrss);
    std::fflush(stdout);
  }
}

int main()
{
  measure("baseline", 0);
  Contexts contexts;
  measure("shared_context", 0);
  for (const std::size_t count : {std::size_t{1}, std::size_t{10}, std::size_t{100}})
  {
    std::vector<std::shared_ptr<PrivateChannel>> channels;
    channels.reserve(count);
    for (std::size_t i = 0; i < count; ++i)
    {
      auto driver = OpenSslDriver::create(contexts.client, false);
      assert(driver);
      auto channel = PrivateChannel::prepare(driver.take());
      assert(channel);
      channels.push_back(channel.take());
    }
    measure("created_unattached", count);
    channels.clear();
    measure("destroyed_retained", 0);
    malloc_trim(0);
    measure("destroyed_trimmed", 0);
  }
  for (std::size_t i = 0; i < 1000; ++i)
  {
    auto driver = OpenSslDriver::create(contexts.client, false);
    assert(driver);
    auto channel = PrivateChannel::prepare(driver.take());
    assert(channel);
  }
  measure("churn_1000", 0);
  malloc_trim(0);
  measure("churn_1000_trimmed", 0);
}
