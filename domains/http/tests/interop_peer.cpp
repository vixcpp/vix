// Private one-shot executable driven by interop_test.py. Never installed.
#include <vix/http/Https.hpp>
#include <vix/network/Address.hpp>
#include <vix/network/Provider.hpp>

#include <cstdlib>
#include <iostream>
#include <string>

namespace
{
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
  const bool cooperative = std::getenv("VIX_INTEROP_COOPERATIVE") != nullptr;
  auto created = cooperative ? vix::network::Provider::create_cooperative() :
                               vix::network::Provider::create();
  if (!created) return 4;
  auto provider = created.take();
  auto address = vix::network::Address::parse("127.0.0.1");
  if (!address) return 5;
  auto endpoint = vix::network::Endpoint::create(address.take(), port);
  if (!endpoint) return 6;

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
    if (!sent || !successful(sent.value())) return 20;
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
