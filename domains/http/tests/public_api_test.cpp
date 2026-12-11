#include <vix/http/Http.hpp>

#include <vix/network/Address.hpp>
#include <vix/network/Endpoint.hpp>
#include <vix/network/Provider.hpp>
#include <vix/network/TcpListener.hpp>
#include <vix/Deadline.hpp>
#include <vix/Duration.hpp>
#include <vix/MonotonicClock.hpp>

#include <atomic>
#include <array>
#include <cstdlib>
#include <iostream>
#include <string>
#include <thread>
#include <type_traits>

namespace
{
  static_assert(std::is_copy_constructible_v<vix::http::Request>);
  static_assert(std::is_copy_constructible_v<vix::http::Response>);
  static_assert(!std::is_copy_constructible_v<vix::http::ServerSession>);

  void require(bool condition, const char *message)
  {
    if (!condition)
    {
      std::cerr << "HTTP public API test failed: " << message << '\n';
      std::abort();
    }
  }

  std::vector<std::byte> bytes(std::string_view value)
  {
    std::vector<std::byte> result;
    for (const char ch : value)
      result.push_back(static_cast<std::byte>(static_cast<unsigned char>(ch)));
    return result;
  }

  std::string string_of(const std::vector<std::byte> &value)
  {
    std::string result;
    for (const auto c : value)
      result.push_back(static_cast<char>(std::to_integer<unsigned char>(c)));
    return result;
  }

  void client_server_exchange()
  {
    auto provider_result = vix::network::Provider::create();
    require(static_cast<bool>(provider_result), "create provider");
    auto provider = provider_result.take();
    auto address_result = vix::network::Address::parse("127.0.0.1");
    require(static_cast<bool>(address_result), "parse loopback address");
    auto endpoint_result = vix::network::Endpoint::create(address_result.take(), 0);
    require(static_cast<bool>(endpoint_result), "create listener endpoint");
    auto listener_result = provider.listen(endpoint_result.value());
    if (!listener_result)
    {
      std::cerr << "HTTP listen failed: " << listener_result.error().message() << '\n';
      std::abort();
    }
    auto listener = listener_result.take();
    auto local_result = listener.local_endpoint();
    require(static_cast<bool>(local_result), "read bound endpoint");
    const auto endpoint = local_result.take();
    const std::string large_body(65536, 'x');

    std::atomic<bool> server_ok{false};
    std::thread server([&]
    {
      bool all_ok = true;
      for (int index = 0; index < 2 && all_ok; ++index)
      {
        auto accept_operation = vix::http::accept(provider, listener);
        if (!accept_operation)
          return;
        auto accepted = vix::network::run(provider, accept_operation.take());
        if (!accepted || accepted.value().status() != vix::CompletionStatus::Success)
          return;
        auto session = accepted.take().take();
        const auto premature_response = session.send_response(vix::http::Response{});
        if (premature_response ||
            premature_response.error().identity() != vix::http::invalid_session_state)
          return;
        auto request_operation = session.receive_request();
        if (!request_operation)
          return;
        auto request = vix::network::run(provider, request_operation.take());
        if (!request || request.value().status() != vix::CompletionStatus::Success)
          return;
        auto received = request.take().take();
        vix::http::Response response;
        response.status_code = 200;
        response.reason = "OK";
        if (index == 0)
        {
          if (received.method != "POST" || received.target != "/snapshot" ||
              string_of(received.body) != large_body)
            return;
          response.body = bytes(large_body);
        }
        else
        {
          if (received.method != "HEAD" || received.target != "/head")
            return;
          // This is the selected representation; HTTP must not transmit it for HEAD.
          response.body = bytes("hidden-representation");
        }
        auto response_operation = session.send_response(response);
        if (!response_operation)
          return;
        if (index == 0)
        {
          // Sending owns a serialized snapshot, not a borrow from response.
          response.body = bytes("changed-after-start");
        }
        auto sent = vix::network::run(provider, response_operation.take());
        all_ok = sent && sent.value().status() == vix::CompletionStatus::Success;
      }
      server_ok.store(all_ok, std::memory_order_release);
    });

    vix::http::Request outgoing;
    outgoing.method = "POST";
    outgoing.target = "/snapshot";
    outgoing.headers.push_back({"Host", "localhost"});
    outgoing.body = bytes(large_body);
    auto exchange_operation = vix::http::exchange(provider, endpoint, outgoing);
    require(static_cast<bool>(exchange_operation), "prepare HTTP exchange");
    outgoing.target = "/changed";
    outgoing.body = bytes("changed-after-start");
    auto response = vix::network::run(provider, exchange_operation.take());
    require(static_cast<bool>(response), "runner admission");
    require(response.value().status() == vix::CompletionStatus::Success,
            "HTTP exchange terminal success");
    auto received = response.take().take();
    require(received.status_code == 200, "response status");
    require(string_of(received.body) == large_body, "64 KiB response body");

    vix::http::Request head_request;
    head_request.method = "HEAD";
    head_request.target = "/head";
    head_request.headers.push_back({"Host", "localhost"});
    auto head_operation = vix::http::exchange(provider, endpoint, head_request);
    require(static_cast<bool>(head_operation), "prepare HEAD exchange");
    auto head_result = vix::network::run(provider, head_operation.take());
    require(head_result && head_result.value().status() == vix::CompletionStatus::Success,
            "HEAD exchange terminal success");
    const auto head_response = head_result.take().take();
    require(head_response.status_code == 200, "HEAD response status");
    require(head_response.body.empty(), "HEAD response representation is not transmitted");
    server.join();
    require(server_ok.load(std::memory_order_acquire), "server exchange completed");
    require(static_cast<bool>(listener.close()), "close listener");
    auto shutdown = provider.shutdown();
    if (!shutdown)
      std::cerr << "HTTP provider shutdown error: " << shutdown.error().message() << '\n';
    require(static_cast<bool>(shutdown), "shutdown provider");
  }

  void cooperative_client_exchange()
  {
    auto server_provider_result = vix::network::Provider::create();
    require(static_cast<bool>(server_provider_result), "create background peer provider");
    auto server_provider = server_provider_result.take();
    auto bind_address = vix::network::Address::parse("127.0.0.1");
    require(static_cast<bool>(bind_address), "parse peer bind address");
    auto bind_endpoint = vix::network::Endpoint::create(bind_address.take(), 0);
    require(static_cast<bool>(bind_endpoint), "create peer listener endpoint");
    auto listener_result = server_provider.listen(bind_endpoint.value());
    require(static_cast<bool>(listener_result), "listen for cooperative peer");
    auto listener = listener_result.take();
    auto peer_endpoint = listener.local_endpoint();
    require(static_cast<bool>(peer_endpoint), "read cooperative peer endpoint");

    std::atomic<bool> peer_ok{false};
    std::thread peer([&]
    {
      auto accept_operation = vix::http::accept(server_provider, listener);
      if (!accept_operation)
        return;
      auto accepted = vix::network::run(server_provider, accept_operation.take());
      if (!accepted || accepted.value().status() != vix::CompletionStatus::Success)
        return;
      auto session = accepted.take().take();
      auto request_operation = session.receive_request();
      if (!request_operation)
        return;
      auto request = vix::network::run(server_provider, request_operation.take());
      if (!request || request.value().status() != vix::CompletionStatus::Success)
        return;
      const auto received = request.take().take();
      if (received.method != "GET" || received.target != "/" ||
          string_of(received.body) != "")
        return;
      vix::http::Response response;
      response.status_code = 200;
      response.reason = "OK";
      response.body = bytes("OK");
      auto response_operation = session.send_response(response);
      if (!response_operation)
        return;
      auto sent = vix::network::run(server_provider, response_operation.take());
      peer_ok.store(sent && sent.value().status() == vix::CompletionStatus::Success,
                    std::memory_order_release);
    });

    auto provider_result = vix::network::Provider::create_cooperative();
    require(static_cast<bool>(provider_result), "create cooperative provider");
    auto provider = provider_result.take();
    vix::http::Request request;
    request.headers.push_back({"Host", "localhost"});
    auto operation = vix::http::exchange(provider, peer_endpoint.value(), request);
    require(static_cast<bool>(operation), "prepare cooperative HTTP client");
    auto outcome = vix::network::run(provider, operation.take());
    require(outcome && outcome.value().status() == vix::CompletionStatus::Success,
            "cooperative HTTP client completes through runner polling");
    require(outcome.take().take().status_code == 200, "cooperative HTTP response parsed");
    peer.join();
    require(peer_ok.load(std::memory_order_acquire), "background HTTP peer completed");
    require(static_cast<bool>(provider.shutdown()), "shutdown cooperative provider");
    require(static_cast<bool>(listener.close()), "close peer listener");
    require(static_cast<bool>(server_provider.shutdown()), "shutdown peer provider");
  }

  void preparation_rejects_invalid_request()
  {
    auto provider_result = vix::network::Provider::create();
    require(static_cast<bool>(provider_result), "create provider for validation");
    auto provider = provider_result.take();
    auto address = vix::network::Address::parse("127.0.0.1");
    require(static_cast<bool>(address), "parse address for validation");
    auto endpoint = vix::network::Endpoint::create(address.take(), 1);
    require(static_cast<bool>(endpoint), "endpoint for validation");
    vix::http::Request request;
    auto result = vix::http::exchange(provider, endpoint.value(), request);
    require(!result && result.error().identity() == vix::http::invalid_message,
            "missing HTTP/1.1 Host rejected before connection start");
    require(static_cast<bool>(provider.shutdown()), "shutdown validation provider");
  }

  void persistent_pipelined_http()
  {
    auto created = vix::network::Provider::create();
    require(static_cast<bool>(created), "create persistent provider");
    auto provider = created.take();
    auto address = vix::network::Address::parse("127.0.0.1");
    require(static_cast<bool>(address), "parse persistent address");
    auto endpoint = vix::network::Endpoint::create(address.take(), 0);
    require(static_cast<bool>(endpoint), "create persistent endpoint");
    auto opened = provider.listen(endpoint.value());
    require(static_cast<bool>(opened), "listen for persistent HTTP");
    auto listener = opened.take();
    auto local = listener.local_endpoint();
    require(static_cast<bool>(local), "persistent local endpoint");
    const auto peer = local.take();

    std::atomic<bool> server_ok{false};
    std::thread server([&]
    {
      auto prepared = vix::http::accept_persistent(provider, listener);
      if (!prepared) return;
      auto accepted = vix::network::run(provider, prepared.take());
      if (!accepted || accepted.value().status() != vix::CompletionStatus::Success) return;
      auto session = accepted.take().take();
      for (int index = 0; index < 2; ++index)
      {
        auto receiving = session.receive_request();
        if (!receiving) return;
        auto received = vix::network::run(provider, receiving.take());
        if (!received || received.value().status() != vix::CompletionStatus::Success) return;
        auto request = received.take().take();
        if (request.target != (index == 0 ? "/one" : "/two")) return;
        vix::http::Response response;
        response.body = bytes(index == 0 ? "one" : "two");
        auto sending = session.send_response(response, {}, index == 1);
        if (!sending) return;
        auto sent = vix::network::run(provider, sending.take());
        if (!sent || sent.value().status() != vix::CompletionStatus::Success) return;
        if (session.ready_for_request() != (index == 0)) return;
      }
      server_ok.store(true, std::memory_order_release);
    });

    auto connected = vix::network::run(provider, provider.connect(peer));
    require(connected && connected.value().status() == vix::CompletionStatus::Success,
            "connect persistent client");
    auto client = connected.take().take();
    auto pipelined = bytes("GET /one HTTP/1.1\r\nHost: localhost\r\n\r\n"
                           "GET /two HTTP/1.1\r\nHost: localhost\r\n"
                           "Connection: close\r\n\r\n");
    auto sent = vix::network::run(provider, client.send(pipelined));
    require(sent && sent.value().status() == vix::CompletionStatus::Success,
            "send pipelined requests");
    std::string responses;
    for (int step = 0; step < 20 && responses.find("two") == std::string::npos; ++step)
    {
      std::array<std::byte, 4096> input{};
      vix::network::OperationOptions options;
      options.deadline = vix::Deadline::try_after(
          vix::MonotonicClock::now(), vix::Duration::seconds(2));
      auto received = vix::network::run(provider, client.receive(input, options));
      require(received && received.value().status() == vix::CompletionStatus::Success,
              "receive persistent responses");
      const auto count = received.take().take();
      for (std::size_t index = 0; index < count; ++index)
        responses.push_back(static_cast<char>(std::to_integer<unsigned char>(input[index])));
    }
    server.join();
    require(server_ok.load(std::memory_order_acquire), "persistent server completed");
    require(responses.find("oneHTTP/1.1 200 OK") != std::string::npos,
            "first response precedes second");
    require(responses.find("two") != std::string::npos,
            "second response received");
    require(static_cast<bool>(client.close()), "close persistent client");
    require(static_cast<bool>(listener.close()), "close persistent listener");
    require(static_cast<bool>(provider.shutdown()), "shutdown persistent provider");
  }
}

int main()
{
  client_server_exchange();
  cooperative_client_exchange();
  preparation_rejects_invalid_request();
  persistent_pipelined_http();
}
