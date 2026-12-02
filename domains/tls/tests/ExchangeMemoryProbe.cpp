#include <cstdio>
#include <malloc.h>
#include <sys/resource.h>
#include <unistd.h>

namespace
{
  void snapshot(const char *stage)
  {
    const auto heap = mallinfo2();
    long pages{};
    long resident{};
    FILE *statm = std::fopen("/proc/self/statm", "r");
    if (statm == nullptr)
      return;
    const bool read = std::fscanf(statm, "%ld %ld", &pages, &resident) == 2;
    std::fclose(statm);
    rusage usage{};
    if (!read || getrusage(RUSAGE_SELF, &usage) != 0)
      return;
    std::fprintf(stderr,
                 "EXCHANGE_MEMORY stage=%s pid=%ld live_alloc_bytes=%zu "
                 "arena_bytes=%zu current_rss_kib=%ld peak_rss_kib=%ld\n",
                 stage, static_cast<long>(getpid()),
                 static_cast<std::size_t>(heap.uordblks),
                 static_cast<std::size_t>(heap.arena),
                 resident * sysconf(_SC_PAGESIZE) / 1024,
                 usage.ru_maxrss);
  }
}

extern "C" __attribute__((constructor)) void exchange_memory_start()
{
  snapshot("start");
}

extern "C" __attribute__((destructor)) void exchange_memory_end()
{
  snapshot("end");
}
