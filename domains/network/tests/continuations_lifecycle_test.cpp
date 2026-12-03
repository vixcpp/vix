#include "Engine.hpp"
#include <vix/network/Provider.hpp>
#include <atomic>
#include <chrono>
#include <cstdlib>
#include <future>
#include <string_view>
#include <thread>
#include <vector>

using vix::network::detail::Continuations;

namespace
{
  std::atomic<bool> exit_task_completed{};
  void verify_exit_drain()
  {
    if (!exit_task_completed.load(std::memory_order_acquire))
      std::abort();
  }
}

int main(int argc, char **argv)
{
  if (argc != 2)
    return 2;

  if (std::string_view(argv[1]) == "drain-on-process-exit")
  {
    // Register the verifier before the function-local pool is initialized.
    // Its exit callback must observe the pool destructor joining workers and
    // draining a continuation deliberately held until shutdown.
    if (std::atexit(verify_exit_drain) != 0 || !Continuations::ensure())
      return 7;
    Continuations::hold_for_test(true);
    Continuations::enqueue([] { exit_task_completed.store(true, std::memory_order_release); });
    return 0;
  }
  else if (std::string_view(argv[1]) == "partial-startup")
  {
    Continuations::fail_worker_creation_after_for_test(1);
    const auto failed = Continuations::ensure();
    if (failed)
      return 3;
    const auto recovered = Continuations::ensure();
    if (!recovered)
      return 4;
  }
  else if (std::string_view(argv[1]) == "concurrent-startup")
  {
    constexpr unsigned count = 16;
    std::atomic<bool> start{};
    std::atomic<unsigned> successes{};
    std::vector<std::thread> callers;
    callers.reserve(count);
    for (unsigned i = 0; i < count; ++i)
      callers.emplace_back([&]
                           {
                             while (!start.load(std::memory_order_acquire))
                               std::this_thread::yield();
                             if (Continuations::ensure())
                               ++successes;
                           });
    start.store(true, std::memory_order_release);
    for (auto &caller : callers)
      caller.join();
    if (successes != count)
      return 5;
  }
  else if (std::string_view(argv[1]) == "provider-retirement")
  {
    for (unsigned i = 0; i < 32; ++i)
    {
      auto created = vix::network::Provider::create();
      if (!created) return 8;
      auto provider = created.take();
      if (!provider.shutdown()) return 9;
    }
    constexpr unsigned count = 8;
    std::atomic<bool> start{};
    std::atomic<unsigned> completed{};
    std::vector<std::thread> callers;
    callers.reserve(count);
    for (unsigned i = 0; i < count; ++i)
      callers.emplace_back([&]
                           {
                             while (!start.load(std::memory_order_acquire))
                               std::this_thread::yield();
                             for (unsigned turn = 0; turn < 16; ++turn)
                             {
                               auto created = vix::network::Provider::create();
                               if (!created) return;
                               auto provider = created.take();
                               if (!provider.shutdown()) return;
                             }
                             ++completed;
                           });
    start.store(true, std::memory_order_release);
    for (auto &caller : callers)
      caller.join();
    return completed == count ? 0 : 10;
  }
  else if (std::string_view(argv[1]) == "worker-retirement")
  {
    if (!Continuations::ensure()) return 11;
    std::promise<void> released;
    auto completion = released.get_future();
    Continuations::enqueue([&released]
                           {
                             Continuations::release();
                             released.set_value();
                           });
    if (completion.wait_for(std::chrono::seconds(2)) != std::future_status::ready)
      return 12;
    if (!Continuations::ensure()) return 13;
    Continuations::release();
    return 0;
  }
  else if (std::string_view(argv[1]) == "worker-reacquire")
  {
    if (!Continuations::ensure()) return 14;
    std::promise<void> finished;
    auto completion = finished.get_future();
    Continuations::enqueue([&finished]
                           {
                             Continuations::release();
                             if (!Continuations::ensure())
                               std::abort();
                             Continuations::release();
                             finished.set_value();
                           });
    if (completion.wait_for(std::chrono::seconds(2)) != std::future_status::ready)
      return 15;
    if (!Continuations::ensure()) return 16;
    Continuations::release();
    return 0;
  }
  else
    return 2;

  std::promise<void> completed;
  auto result = completed.get_future();
  Continuations::enqueue([&completed] { completed.set_value(); });
  if (result.wait_for(std::chrono::seconds(2)) != std::future_status::ready)
    return 6;
  return 0;
}
