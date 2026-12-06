#include <vix/Input.hpp>
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <atomic>
#include <cstdio>
#include <thread>
vix::Result<int> read_other(FILE *);
int main()
{
  FILE *file = nullptr;
#ifdef _WIN32
  assert(tmpfile_s(&file) == 0);
#else
  file = std::tmpfile();
#endif
  assert(file);
  for (int i = 0; i < 10000; ++i)
    assert(std::fputs("1 ", file) >= 0);
  std::rewind(file);
  std::atomic<int> count{0};
  std::atomic<int> failures{0};
  auto consume = [&](bool other) {
    for (;;)
    {
      auto result = other ? read_other(file) : vix::input_detail::Reader(file).integer<int>();
      if (!result)
      {
        if (result.error().identity() != vix::input_error::end_of_input)
          ++failures;
        break;
      }
      if (result.value() != 1)
        ++failures;
      ++count;
    }
  };
  std::thread first(consume, true);
  std::thread second(consume, false);
  first.join();
  second.join();
  std::fclose(file);
  assert(count == 10000 && failures == 0);
}
