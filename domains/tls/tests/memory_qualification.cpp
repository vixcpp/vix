#define main vix_private_driver_test_main_for_memory
#include "private_driver_test.cpp"
#undef main

#include <malloc.h>
#include <sys/resource.h>
#include <vector>

namespace
{
  void measure(const char *stage, std::size_t channels, std::size_t peers = 0)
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
    std::printf("MEMORY stage=%s channels=%zu peers=%zu live_alloc_bytes=%zu "
                "allocator_arena_bytes=%zu current_rss_kib=%ld peak_rss_kib=%ld\n",
                stage, channels, peers, static_cast<std::size_t>(allocator.uordblks),
                static_cast<std::size_t>(allocator.arena),
                resident * sysconf(_SC_PAGESIZE) / 1024, usage.ru_maxrss);
    std::fflush(stdout);
  }

  struct AuthenticatedPair
  {
    std::shared_ptr<PrivateChannel> client;
    std::shared_ptr<PrivateChannel> server;
    std::shared_ptr<Observation> client_handshake;
    std::shared_ptr<Observation> server_handshake;
    TcpConnection client_monitor;
    TcpConnection server_monitor;
    struct Active
    {
      std::array<std::byte, 16384> client_output{};
      std::array<std::byte, 16384> server_output{};
      std::array<std::byte, 16384> client_input{};
      std::array<std::byte, 16384> server_input{};
      std::shared_ptr<Observation> client_write{std::make_shared<Observation>()};
      std::shared_ptr<Observation> server_write{std::make_shared<Observation>()};
      std::shared_ptr<ReadObservation> client_read{std::make_shared<ReadObservation>()};
      std::shared_ptr<ReadObservation> server_read{std::make_shared<ReadObservation>()};
    };
    std::unique_ptr<Active> active;
  };

  void authenticated_population(Contexts &contexts, std::size_t count,
                                bool record = true, bool exercise_active = true)
  {
    auto made = Provider::create_cooperative();
    assert(made);
    auto provider = made.take();
    auto core = NetworkAccess::core_for_test(provider);
    std::vector<AuthenticatedPair> pairs;
    pairs.reserve(count);
    for (std::size_t i = 0; i < count; ++i)
    {
      int sockets[2]{-1, -1};
      assert(::socketpair(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC,
                          0, sockets) == 0);
      auto client_tcp = NetworkAccess::adopt_tcp_for_test(provider, sockets[0]);
      auto server_tcp = NetworkAccess::adopt_tcp_for_test(provider, sockets[1]);
      auto client_monitor = NetworkAccess::alias_tcp_for_test(client_tcp);
      auto server_monitor = NetworkAccess::alias_tcp_for_test(server_tcp);
      auto client_lease = NetworkAccess::claim_tcp_for_tls(std::move(client_tcp));
      auto server_lease = NetworkAccess::claim_tcp_for_tls(std::move(server_tcp));
      assert(client_lease && server_lease);
      auto client = PrivateChannel::create(client_lease.take(), contexts.client, false);
      auto server = PrivateChannel::create(server_lease.take(), contexts.server, true);
      assert(client && server);
      AuthenticatedPair pair{client.take(), server.take(),
                             std::make_shared<Observation>(),
                             std::make_shared<Observation>(),
                             std::move(client_monitor), std::move(server_monitor), {}};
      (void)observe(pair.client->handshake(), pair.client_handshake);
      (void)observe(pair.server->handshake(), pair.server_handshake);
      pairs.push_back(std::move(pair));
    }
    if (record)
      measure("handshaking", count, count);
    bool all_done = false;
    for (unsigned turn = 0; turn < 100000 && !all_done; ++turn)
    {
      assert(provider.poll());
      all_done = true;
      for (auto &pair : pairs)
        all_done = all_done && pair.client_handshake->done() &&
                   pair.server_handshake->done();
    }
    assert(all_done);
    for (auto &pair : pairs)
    {
      assert(pair.client_handshake->status() == vix::CompletionStatus::Success);
      assert(pair.server_handshake->status() == vix::CompletionStatus::Success);
    }
    if (record)
      measure("authenticated_idle", count, count);
    if (exercise_active)
    {
      for (auto &pair : pairs)
      {
        NetworkAccess::hold_transport_progression_for_test(pair.client_monitor, true);
        NetworkAccess::hold_transport_progression_for_test(pair.server_monitor, true);
        pair.active = std::make_unique<AuthenticatedPair::Active>();
        (void)observe_read(pair.client->read(pair.active->client_input),
                           pair.active->client_read);
        (void)observe_read(pair.server->read(pair.active->server_input),
                           pair.active->server_read);
        (void)observe(pair.client->write(pair.active->client_output),
                      pair.active->client_write);
        (void)observe(pair.server->write(pair.active->server_output),
                      pair.active->server_write);
      }
      for (unsigned turn = 0; turn < 8; ++turn)
        assert(provider.poll());
      if (record)
        measure("full_duplex_backpressured", count, count);
      for (auto &pair : pairs)
      {
        NetworkAccess::hold_transport_progression_for_test(pair.client_monitor, false);
        NetworkAccess::hold_transport_progression_for_test(pair.server_monitor, false);
      }
      bool completed = false;
      for (unsigned turn = 0; turn < 100000 && !completed; ++turn)
      {
        assert(provider.poll());
        completed = true;
        for (auto &pair : pairs)
          completed = completed && pair.active->client_write->done() &&
                      pair.active->server_write->done() &&
                      pair.active->client_read->done() &&
                      pair.active->server_read->done();
      }
      assert(completed);
      for (auto &pair : pairs)
      {
        assert(pair.active->client_write->status() == vix::CompletionStatus::Success);
        assert(pair.active->server_write->status() == vix::CompletionStatus::Success);
        {
          std::lock_guard lock(pair.active->client_read->mutex);
          assert(pair.active->client_read->completion->status() == vix::CompletionStatus::Success);
          assert(pair.active->client_read->completion->value() == 16384);
        }
        {
          std::lock_guard lock(pair.active->server_read->mutex);
          assert(pair.active->server_read->completion->status() == vix::CompletionStatus::Success);
          assert(pair.active->server_read->completion->value() == 16384);
        }
        pair.active.reset();
      }
      if (record)
        measure("authenticated_after_full_duplex", count, count);
    }
    for (auto &pair : pairs)
    {
      pair.client->close();
      pair.server->close();
    }
    pairs.clear();
    for (unsigned turn = 0; turn < 100000 &&
         core->active_resources_for_test() != 0; ++turn)
      assert(provider.poll());
    assert(core->active_resources_for_test() == 0);
    if (record)
      measure("authenticated_destroyed", 0);
    assert(provider.shutdown());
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
  for (const std::size_t count : {std::size_t{1}, std::size_t{10}, std::size_t{100}})
    authenticated_population(contexts, count);
  for (std::size_t i = 0; i < 1000; ++i)
    authenticated_population(contexts, 1, false, false);
  measure("authenticated_churn_1000", 0);
}
