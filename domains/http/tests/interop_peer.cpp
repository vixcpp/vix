// Private one-shot executable driven by interop_test.py. Never installed.
#include <vix/http/Https.hpp>
#include <vix/network/Address.hpp>
#include <vix/network/Provider.hpp>

#include <openssl/ssl.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#if defined(__GLIBC__)
#include <malloc.h>
#endif
#include <optional>
#include <string>
#include <vector>

namespace
{
  bool has_environment_variable(const char *name) noexcept
  {
#if defined(_WIN32)
    std::size_t required_size = 0;
    return ::getenv_s(&required_size, nullptr, 0, name) == 0 &&
           required_size != 0;
#else
    return std::getenv(name) != nullptr;
#endif
  }

  std::size_t live_allocator_bytes() noexcept
  {
#if defined(__GLIBC__)
    return mallinfo2().uordblks;
#else
    return 0;
#endif
  }

  template <class T>
  bool successful(const vix::Completion<T> &completion)
  {
    return completion.status() == vix::CompletionStatus::Success;
  }

  vix::tls::TlsVersion version(const std::string &value)
  {
    return value == "12" ? vix::tls::TlsVersion::tls_1_2 :
                           vix::tls::TlsVersion::tls_1_3;
  }
}

int main(int argc, char **argv)
{
  if (argc != 10)
  {
    std::cerr << "usage: interop_peer client|server http|https port method|status size "
                 "ca|cert identity-kind|key identity|unused tls-version\n";
    return 2;
  }
  const std::string role = argv[1];
  const bool https = std::string{argv[2]} == "https";
  const auto port = static_cast<unsigned short>(std::strtoul(argv[3], nullptr, 10));
  const auto body_size = static_cast<std::size_t>(std::strtoul(argv[5], nullptr, 10));
  if (port == 0 || body_size > 65536)
    return 3;
  if (https && has_environment_variable("VIX_INTEROP_TLS_EARLY_INIT"))
    if (OPENSSL_init_ssl(0, nullptr) != 1) return 27;
  const bool cooperative = has_environment_variable("VIX_INTEROP_COOPERATIVE");
  auto created = cooperative ? vix::network::Provider::create_cooperative() :
                               vix::network::Provider::create();
  if (!created) return 4;
  auto provider = created.take();
  auto address = vix::network::Address::parse("127.0.0.1");
  if (!address) return 5;
  auto endpoint = vix::network::Endpoint::create(address.take(), port);
  if (!endpoint) return 6;

  if (role == "client_batch")
  {
    std::optional<vix::tls::TlsClientConfig> config;
    if (https)
    {
      vix::tls::TlsClientOptions options;
      options.ca_file = argv[6];
      options.use_system_trust = false;
      options.expected_peer = {vix::tls::PeerIdentityKind::dns_name, "localhost"};
      options.minimum_version = version(argv[9]);
      options.maximum_version = version(argv[9]);
      auto created_config = vix::tls::TlsClientConfig::create(options);
      if (!created_config) return 28;
      config.emplace(created_config.take());
    }
    vix::http::Request request;
    request.target = "/interop";
    request.headers.push_back({"Host", "localhost"});
    const auto baseline = live_allocator_bytes();
    std::cout << "LIVE 0 " << baseline << '\n' << std::flush;
    std::vector<std::uint64_t> latencies;
    latencies.reserve(body_size);
    const auto batch_began = std::chrono::steady_clock::now();
    for (std::size_t i = 1; i <= body_size; ++i)
    {
      const auto began = std::chrono::steady_clock::now();
      auto operation = https
          ? vix::http::https_exchange(provider, endpoint.value(), request, *config)
          : vix::http::exchange(provider, endpoint.value(), request);
      if (!operation) return 29;
      auto observed = vix::network::run(provider, operation.take());
      if (!observed || !successful(observed.value())) return 30;
      auto response = observed.take().take();
      if (response.status_code != 200 || response.body.size() != 2) return 31;
      latencies.push_back(static_cast<std::uint64_t>(
          std::chrono::duration_cast<std::chrono::microseconds>(
              std::chrono::steady_clock::now() - began).count()));
      if (i == 1 || i == 10 || i == 100 || i == 1000 || i == 2000)
        std::cout << "LIVE " << i << ' ' << live_allocator_bytes() << '\n' << std::flush;
    }
    const auto batch_seconds = std::chrono::duration<double>(
        std::chrono::steady_clock::now() - batch_began).count();
    std::cout << "BATCH_SECONDS " << batch_seconds << '\n';
    std::sort(latencies.begin(), latencies.end());
    const auto percentile = [&](std::size_t parts_per_thousand)
    {
      const auto rank = (latencies.size() * parts_per_thousand + 999) / 1000;
      return latencies[std::max<std::size_t>(1, rank) - 1];
    };
    std::cout << "LATENCY_US " << percentile(500) << ' ' << percentile(950)
              << ' ' << percentile(990) << ' ' << percentile(999) << '\n';
    config.reset();
    std::cout << "LIVE after_config " << live_allocator_bytes() << '\n' << std::flush;
    (void)provider.shutdown();
    std::cout << "LIVE after_provider " << live_allocator_bytes() << '\n' << std::flush;
    return 0;
  }

  if (role == "client")
  {
    vix::http::Request request;
    request.method = argv[4];
    request.target = "/interop";
    request.headers.push_back({"Host", std::string{argv[8]}});
    request.body.assign(body_size, std::byte{'v'});
    if (https)
    {
      vix::tls::TlsClientOptions options;
      options.ca_file = argv[6];
      options.use_system_trust = false;
      options.expected_peer = {std::string{argv[7]} == "ip" ?
          vix::tls::PeerIdentityKind::ip_address : vix::tls::PeerIdentityKind::dns_name,
          argv[8]};
      options.minimum_version = version(argv[9]);
      options.maximum_version = version(argv[9]);
      auto config = vix::tls::TlsClientConfig::create(options);
      if (!config) return 7;
      auto operation = vix::http::https_exchange(provider, endpoint.value(), request,
                                                 config.value());
      if (!operation) return 8;
      auto observed = vix::network::run(provider, operation.take());
      if (!observed) return 9;
      auto completion = observed.take();
      if (successful(completion))
      {
        auto response = completion.take();
        std::cout << "OK " << response.status_code << ' ' << response.body.size() << '\n';
      }
      else if (completion.status() == vix::CompletionStatus::Failure)
        std::cout << "FAIL " << completion.error().identity().domain() << ' '
                  << completion.error().identity().code() << '\n';
      else
        std::cout << "CANCELLED\n";
    }
    else
    {
      auto operation = vix::http::exchange(provider, endpoint.value(), request);
      if (!operation) return 10;
      auto observed = vix::network::run(provider, operation.take());
      if (!observed) return 11;
      auto completion = observed.take();
      if (successful(completion))
      {
        auto response = completion.take();
        std::cout << "OK " << response.status_code << ' ' << response.body.size() << '\n';
      }
      else if (completion.status() == vix::CompletionStatus::Failure)
        std::cout << "FAIL " << completion.error().identity().domain() << ' '
                  << completion.error().identity().code() << '\n';
      else
        std::cout << "CANCELLED\n";
    }
    std::cout << std::flush;
    (void)provider.shutdown();
    return 0;
  }

  if (role != "server") return 12;
  auto listener_result = provider.listen(endpoint.value());
  if (!listener_result) return 13;
  auto listener = listener_result.take();
  const unsigned status = static_cast<unsigned>(std::strtoul(argv[4], nullptr, 10));
  vix::http::Response response;
  response.status_code = status;
  response.reason = status == 204 ? "No Content" : "OK";
  response.body.assign(body_size, std::byte{'v'});
  std::cout << "READY\n" << std::flush;
  if (https)
  {
    vix::tls::TlsServerOptions options;
    options.certificate_chain_file = argv[6];
    options.private_key_file = argv[7];
    options.minimum_version = version(argv[9]);
    options.maximum_version = version(argv[9]);
    auto config = vix::tls::TlsServerConfig::create(options);
    if (!config) return 14;
    auto accepted = vix::http::https_accept(provider, listener, config.value());
    if (!accepted) return 15;
    auto observed = vix::network::run(provider, accepted.take());
    if (!observed || !successful(observed.value())) return 16;
    auto session = observed.take().take();
    auto receive = session.receive_request();
    if (!receive) return 17;
    auto received = vix::network::run(provider, receive.take());
    if (!received || !successful(received.value())) return 18;
    auto request = received.take().take();
    std::cout << "REQUEST " << request.method << ' ' << request.body.size() << '\n' << std::flush;
    auto send = session.send_response(response);
    if (!send) return 19;
    auto sent = vix::network::run(provider, send.take());
    if (!sent) return 20;
    if (!successful(sent.value()))
    {
      if (sent.value().status() == vix::CompletionStatus::Failure)
        std::cerr << "SERVER_SEND_ERROR " << sent.value().error().identity().domain()
                  << ' ' << sent.value().error().identity().code() << '\n';
      else
        std::cerr << "SERVER_SEND_CANCELLED\n";
      return 20;
    }
  }
  else
  {
    auto accepted = vix::http::accept(provider, listener);
    if (!accepted) return 21;
    auto observed = vix::network::run(provider, accepted.take());
    if (!observed || !successful(observed.value())) return 22;
    auto session = observed.take().take();
    auto receive = session.receive_request();
    if (!receive) return 23;
    auto received = vix::network::run(provider, receive.take());
    if (!received || !successful(received.value())) return 24;
    auto request = received.take().take();
    std::cout << "REQUEST " << request.method << ' ' << request.body.size() << '\n' << std::flush;
    auto send = session.send_response(response);
    if (!send) return 25;
    auto sent = vix::network::run(provider, send.take());
    if (!sent || !successful(sent.value())) return 26;
  }
  (void)listener.close();
  (void)provider.shutdown();
  return 0;
}
