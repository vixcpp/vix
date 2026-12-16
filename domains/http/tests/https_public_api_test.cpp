#include <vix/http/Https.hpp>
#include <vix/network/Address.hpp>
#include <vix/network/Endpoint.hpp>
#include <vix/network/Errors.hpp>
#include <vix/network/Provider.hpp>
#include <vix/network/TcpListener.hpp>
#include <vix/Deadline.hpp>
#include <vix/Duration.hpp>
#include <vix/MonotonicClock.hpp>
#include <vix/tls/Errors.hpp>
#include <vix/tls/TlsChannel.hpp>

#include "../../../tests/support/TemporaryFile.hpp"

#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/rsa.h>
#include <openssl/x509.h>
#include <openssl/x509v3.h>

#include <atomic>
#include <array>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <mutex>
#include <iostream>
#include <source_location>
#include <string>
#include <string_view>
#include <thread>

namespace
{
  void require(bool condition,
               std::source_location where = std::source_location::current())
  {
    if (!condition)
    {
      std::fprintf(stderr, "HTTPS API assertion failed at %s:%u\n",
                   where.file_name(), where.line());
      std::fflush(stderr);
      std::_Exit(EXIT_FAILURE);
    }
  }

  std::vector<std::byte> bytes(std::string_view text)
  {
    std::vector<std::byte> result;
    for (const char ch : text)
      result.push_back(static_cast<std::byte>(static_cast<unsigned char>(ch)));
    return result;
  }

  std::string string_of(const std::vector<std::byte> &value)
  {
    std::string result;
    for (const auto byte : value)
      result.push_back(static_cast<char>(std::to_integer<unsigned char>(byte)));
    return result;
  }

  struct Credentials
  {
    std::string certificate_path;
    std::string key_path;
    TemporaryFile certificate_file{"vix-https-cert"};
    TemporaryFile key_file{"vix-https-key"};

    Credentials()
    {
      EVP_PKEY_CTX *key_context = EVP_PKEY_CTX_new_id(EVP_PKEY_RSA, nullptr);
      require(key_context != nullptr);
      require(EVP_PKEY_keygen_init(key_context) == 1);
      require(EVP_PKEY_CTX_set_rsa_keygen_bits(key_context, 2048) == 1);
      EVP_PKEY *key{};
      require(EVP_PKEY_keygen(key_context, &key) == 1);
      EVP_PKEY_CTX_free(key_context);

      X509 *certificate = X509_new();
      require(certificate != nullptr);
      require(X509_set_version(certificate, 2) == 1);
      require(ASN1_INTEGER_set(X509_get_serialNumber(certificate), 91) == 1);
      require(X509_gmtime_adj(X509_getm_notBefore(certificate), -60) != nullptr);
      require(X509_gmtime_adj(X509_getm_notAfter(certificate), 3600) != nullptr);
      require(X509_set_pubkey(certificate, key) == 1);
      X509_NAME *name = X509_get_subject_name(certificate);
      constexpr unsigned char common_name[] = "localhost";
      require(X509_NAME_add_entry_by_txt(name, "CN", MBSTRING_ASC, common_name,
                                         -1, -1, 0) == 1);
      require(X509_set_issuer_name(certificate, name) == 1);
      X509V3_CTX extension_context{};
      X509V3_set_ctx(&extension_context, certificate, certificate, nullptr, nullptr, 0);
      char constraints[] = "critical,CA:TRUE";
      X509_EXTENSION *basic_constraints = X509V3_EXT_conf_nid(
          nullptr, &extension_context, NID_basic_constraints, constraints);
      require(basic_constraints != nullptr);
      require(X509_add_ext(certificate, basic_constraints, -1) == 1);
      X509_EXTENSION_free(basic_constraints);
      char subject_alt_name[] = "DNS:localhost";
      X509_EXTENSION *san = X509V3_EXT_conf_nid(
          nullptr, &extension_context, NID_subject_alt_name, subject_alt_name);
      require(san != nullptr);
      require(X509_add_ext(certificate, san, -1) == 1);
      X509_EXTENSION_free(san);
      require(X509_sign(certificate, key, EVP_sha256()) > 0);

      require(static_cast<bool>(certificate_file) && static_cast<bool>(key_file));
      certificate_path = certificate_file.path();
      key_path = key_file.path();
      require(PEM_write_X509(certificate_file.file(), certificate) == 1);
      require(certificate_file.close());
      require(PEM_write_PrivateKey(key_file.file(), key, nullptr, nullptr, 0,
                                   nullptr, nullptr) == 1);
      require(key_file.close());
      X509_free(certificate);
      EVP_PKEY_free(key);
    }

  };

  vix::tls::TlsServerConfig server_config(const Credentials &credentials)
  {
    vix::tls::TlsServerOptions options;
    options.certificate_chain_file = credentials.certificate_path;
    options.private_key_file = credentials.key_path;
    auto config = vix::tls::TlsServerConfig::create(std::move(options));
    require(static_cast<bool>(config));
    return config.take();
  }

  vix::tls::TlsClientConfig client_config(const Credentials &credentials,
                                         std::string expected_identity)
  {
    vix::tls::TlsClientOptions options;
    options.expected_peer = {vix::tls::PeerIdentityKind::dns_name,
                             std::move(expected_identity)};
    options.ca_file = credentials.certificate_path;
    options.use_system_trust = false;
    auto config = vix::tls::TlsClientConfig::create(std::move(options));
    require(static_cast<bool>(config));
    return config.take();
  }

  vix::tls::TlsClientConfig system_trust_client_config()
  {
    vix::tls::TlsClientOptions options;
    options.expected_peer = {vix::tls::PeerIdentityKind::dns_name, "localhost"};
    auto config = vix::tls::TlsClientConfig::create(std::move(options));
    require(static_cast<bool>(config));
    return config.take();
  }

  void authenticated_exchange_and_identity_failure()
  {
    Credentials credentials;
    auto tls_server = server_config(credentials);
    auto tls_client = client_config(credentials, "localhost");
    auto provider_result = vix::network::Provider::create();
    require(static_cast<bool>(provider_result));
    auto provider = provider_result.take();
    auto address = vix::network::Address::parse("127.0.0.1");
    require(static_cast<bool>(address));
    auto endpoint = vix::network::Endpoint::create(address.take(), 0);
    require(static_cast<bool>(endpoint));
    auto listener_result = provider.listen(endpoint.value());
    require(static_cast<bool>(listener_result));
    auto listener = listener_result.take();
    auto local = listener.local_endpoint();
    require(static_cast<bool>(local));
    const auto peer = local.take();
    const std::string large_body(65536, 's');

    std::atomic<bool> server_exchange_ok{false};
    std::atomic<int> server_saw_no_http_after_auth_failure{0};
    std::thread server([&]
    {
      auto accept_op = vix::http::https_accept(provider, listener, tls_server);
      if (!accept_op) return;
      auto accepted = vix::network::run(provider, accept_op.take());
      if (!accepted || accepted.value().status() != vix::CompletionStatus::Success) return;
      auto session = accepted.take().take();
      const auto premature_response = session.send_response(vix::http::Response{});
      if (premature_response ||
          premature_response.error().identity() != vix::http::invalid_session_state)
        return;
      auto request_op = session.receive_request();
      if (!request_op) return;
      auto request_result = vix::network::run(provider, request_op.take());
      if (!request_result || request_result.value().status() != vix::CompletionStatus::Success)
        return;
      auto request = request_result.take().take();
      if (request.method != "POST" || request.target != "/secure" ||
          string_of(request.body) != large_body)
        return;
      vix::http::Response response;
      response.status_code = 200;
      response.reason = "OK";
      response.headers.push_back({"Content-Type", "text/plain"});
      response.body = bytes(large_body);
      auto response_op = session.send_response(response);
      if (!response_op) return;
      response.body = bytes("mutated after operation start");
      auto sent = vix::network::run(provider, response_op.take());
      std::cerr << "https API: authenticated server response returned result="
                << static_cast<bool>(sent);
      if (sent)
      {
        std::cerr << " status=" << static_cast<int>(sent.value().status());
        if (sent.value().status() == vix::CompletionStatus::Failure)
          std::cerr << " error=" << sent.value().error().identity().domain()
                    << ':' << sent.value().error().identity().code()
                    << ' ' << sent.value().error().message();
      }
      std::cerr << "\n";
      server_exchange_ok.store(
          sent && sent.value().status() == vix::CompletionStatus::Success,
          std::memory_order_release);

      for (int failure_case = 0; failure_case < 2; ++failure_case)
      {
        std::cerr << "https API: authenticated server waiting for rejected peer "
                  << failure_case << "\n";
        auto bad_accept_op = vix::http::https_accept(provider, listener, tls_server);
        if (!bad_accept_op) return;
        auto bad_accepted = vix::network::run(provider, bad_accept_op.take());
        std::cerr << "https API: authenticated server rejected-peer accept returned "
                  << failure_case << " result=" << static_cast<bool>(bad_accepted);
        if (bad_accepted)
          std::cerr << " status=" << static_cast<int>(bad_accepted.value().status());
        std::cerr << "\n";
        if (!bad_accepted || bad_accepted.value().status() != vix::CompletionStatus::Success)
        {
          server_saw_no_http_after_auth_failure.fetch_add(1, std::memory_order_release);
          continue;
        }
        auto bad_session = bad_accepted.take().take();
        auto bad_request_op = bad_session.receive_request();
        if (!bad_request_op) return;
        auto bad_request = vix::network::run(provider, bad_request_op.take());
        if (!bad_request || bad_request.value().status() != vix::CompletionStatus::Success)
          server_saw_no_http_after_auth_failure.fetch_add(1, std::memory_order_release);
      }
    });

    vix::http::Request request;
    request.method = "POST";
    request.target = "/secure";
    request.headers.push_back({"Host", "localhost"});
    request.body = bytes(large_body);
    auto operation = vix::http::https_exchange(provider, peer, request, tls_client);
    require(static_cast<bool>(operation));
    request.body = bytes("mutated after operation creation");
    auto observed = vix::network::run(provider, operation.take());
    std::cerr << "https API: authenticated primary exchange returned result="
              << static_cast<bool>(observed);
    if (observed)
    {
      std::cerr << " status=" << static_cast<int>(observed.value().status());
      if (observed.value().status() == vix::CompletionStatus::Failure)
        std::cerr << " error=" << observed.value().error().identity().domain()
                  << ':' << observed.value().error().identity().code()
                  << ' ' << observed.value().error().message();
    }
    std::cerr << "\n";
    require(observed && observed.value().status() == vix::CompletionStatus::Success);
    const auto response = observed.take().take();
    std::cerr << "https API: authenticated client checking primary response\n";
    require(response.status_code == 200);
    require(string_of(response.body) == large_body);
    require(response.headers.size() >= 2);
    std::cerr << "https API: authenticated client creating wrong-identity config\n";

    auto wrong_identity = client_config(credentials, "wrong.example");
    std::cerr << "https API: authenticated client created wrong-identity config\n";
    std::cerr << "https API: wrong-identity client starting\n";
    auto failed_operation = vix::http::https_exchange(provider, peer, request, wrong_identity);
    require(static_cast<bool>(failed_operation));
    auto failed = vix::network::run(provider, failed_operation.take());
    std::cerr << "https API: wrong-identity exchange returned\n";
    require(failed && failed.value().status() == vix::CompletionStatus::Failure);
    require(failed.value().error().identity() == vix::tls::peer_identity_mismatch);

    auto untrusted_config = system_trust_client_config();
    auto untrusted_operation = vix::http::https_exchange(
        provider, peer, request, untrusted_config);
    require(static_cast<bool>(untrusted_operation));
    auto untrusted = vix::network::run(provider, untrusted_operation.take());
    std::cerr << "https API: untrusted exchange returned\n";
    require(untrusted && untrusted.value().status() == vix::CompletionStatus::Failure);
    require(untrusted.value().error().identity() == vix::tls::authentication_failed);

    vix::CancellationSource cancellation;
    require(cancellation.request_cancel());
    vix::http::ExchangeOptions cancelled_options;
    cancelled_options.operation.cancellation = cancellation.token();
    auto cancelled_operation = vix::http::https_exchange(
        provider, peer, request, tls_client, cancelled_options);
    require(static_cast<bool>(cancelled_operation));
    auto cancelled = vix::network::run(provider, cancelled_operation.take());
    require(cancelled && cancelled.value().status() == vix::CompletionStatus::Cancelled);

    vix::http::ExchangeOptions expired_options;
    expired_options.operation.deadline = vix::Deadline::at(vix::MonotonicClock::now());
    auto expired_operation = vix::http::https_exchange(
        provider, peer, request, tls_client, expired_options);
    require(static_cast<bool>(expired_operation));
    auto expired = vix::network::run(provider, expired_operation.take());
    std::cerr << "https API: expired exchange returned\n";
    require(expired && expired.value().status() == vix::CompletionStatus::Failure);
    require(expired.value().error().identity() == vix::network::timed_out);
    server.join();
    std::cerr << "https API: authenticated server joined\n";
    require(server_exchange_ok.load(std::memory_order_acquire));
    require(server_saw_no_http_after_auth_failure.load(std::memory_order_acquire) == 2);
    require(static_cast<bool>(listener.close()));
    require(static_cast<bool>(provider.shutdown()));
  }

  void cooperative_https_exchange()
  {
    Credentials credentials;
    auto tls_server = server_config(credentials);
    auto tls_client = client_config(credentials, "localhost");
    std::mutex mutex;
    std::condition_variable ready;
    bool listener_ready = false;
    bool server_ok = false;
    std::uint16_t port{};

    std::thread server([&]
    {
      auto provider_result = vix::network::Provider::create_cooperative();
      require(static_cast<bool>(provider_result));
      auto provider = provider_result.take();
      auto address = vix::network::Address::parse("127.0.0.1");
      require(static_cast<bool>(address));
      auto endpoint = vix::network::Endpoint::create(address.take(), 0);
      require(static_cast<bool>(endpoint));
      auto listener_result = provider.listen(endpoint.value());
      require(static_cast<bool>(listener_result));
      auto listener = listener_result.take();
      auto local = listener.local_endpoint();
      require(static_cast<bool>(local));
      {
        std::lock_guard lock(mutex);
        port = local.value().port();
        listener_ready = true;
      }
      ready.notify_one();

      auto accept_op = vix::http::https_accept(provider, listener, tls_server);
      if (accept_op)
      {
        auto accepted = vix::network::run(provider, accept_op.take());
        if (accepted && accepted.value().status() == vix::CompletionStatus::Success)
        {
          auto session = accepted.take().take();
          auto request_op = session.receive_request();
          if (request_op)
          {
            auto received = vix::network::run(provider, request_op.take());
            if (received && received.value().status() == vix::CompletionStatus::Success)
            {
              auto request = received.take().take();
              vix::http::Response response;
              response.body = bytes("cooperative TLS");
              auto response_op = session.send_response(response);
              if (request.target == "/cooperative" && response_op)
              {
                auto sent = vix::network::run(provider, response_op.take());
                server_ok = sent &&
                            sent.value().status() == vix::CompletionStatus::Success;
              }
            }
          }
        }
      }
      (void)listener.close();
      require(static_cast<bool>(provider.shutdown()));
    });

    std::uint16_t bound_port{};
    {
      std::unique_lock lock(mutex);
      require(ready.wait_for(lock, std::chrono::seconds(10), [&] { return listener_ready; }));
      bound_port = port;
    }
    auto provider_result = vix::network::Provider::create_cooperative();
    require(static_cast<bool>(provider_result));
    auto provider = provider_result.take();
    auto address = vix::network::Address::parse("127.0.0.1");
    require(static_cast<bool>(address));
    auto endpoint = vix::network::Endpoint::create(address.take(), bound_port);
    require(static_cast<bool>(endpoint));
    vix::http::Request request;
    request.target = "/cooperative";
    request.headers.push_back({"Host", "localhost"});
    auto operation = vix::http::https_exchange(provider, endpoint.value(), request, tls_client);
    require(static_cast<bool>(operation));
    auto result = vix::network::run(provider, operation.take());
    std::cerr << "https API: cooperative client exchange returned\n";
    require(result && result.value().status() == vix::CompletionStatus::Success);
    require(string_of(result.take().take().body) == "cooperative TLS");
    server.join();
    std::cerr << "https API: cooperative server joined\n";
    require(server_ok);
    require(static_cast<bool>(provider.shutdown()));
  }

  void independent_server_handshakes()
  {
    Credentials credentials;
    auto tls_server = server_config(credentials);
    auto tls_client = client_config(credentials, "localhost");
    auto created = vix::network::Provider::create();
    require(static_cast<bool>(created));
    auto provider = created.take();
    auto address = vix::network::Address::parse("127.0.0.1");
    require(static_cast<bool>(address));
    auto endpoint = vix::network::Endpoint::create(address.take(), 0);
    require(static_cast<bool>(endpoint));
    auto listening = provider.listen(endpoint.value());
    require(static_cast<bool>(listening));
    auto listener = listening.take();
    auto local = listener.local_endpoint();
    require(static_cast<bool>(local));
    auto peer = local.take();

    auto stalled_connect = vix::network::run(provider, provider.connect(peer));
    require(stalled_connect &&
            stalled_connect.value().status() == vix::CompletionStatus::Success);
    auto stalled_client = stalled_connect.take().take();
    auto first_accept = vix::network::run(provider, listener.accept());
    require(first_accept && first_accept.value().status() == vix::CompletionStatus::Success);
    auto first_connection = first_accept.take().take();
    vix::CancellationSource stop_stalled;
    vix::http::ServerOptions first_options;
    first_options.operation.cancellation = stop_stalled.token();
    auto first_handshake = vix::http::https_handshake(
        provider, std::move(first_connection), tls_server, first_options);
    require(static_cast<bool>(first_handshake));
    auto invalid_reuse = vix::http::https_handshake(
        provider, std::move(first_connection), tls_server);
    require(!invalid_reuse &&
            invalid_reuse.error().identity() == vix::network::peer_closed);
    std::atomic<bool> stalled_done{false};
    std::atomic<bool> stalled_cancelled{false};
    std::thread stalled([&, operation = first_handshake.take()]() mutable
    {
      auto result = vix::network::run(provider, std::move(operation));
      stalled_cancelled.store(result &&
          result.value().status() == vix::CompletionStatus::Cancelled);
      stalled_done.store(true, std::memory_order_release);
    });

    std::atomic<bool> client_ok{false};
    std::thread responsive([&]
    {
      vix::http::Request request;
      request.target = "/independent";
      request.headers.push_back({"Host", "localhost"});
      auto operation = vix::http::https_exchange(provider, peer, request, tls_client);
      if (!operation) return;
      auto observed = vix::network::run(provider, operation.take());
      client_ok.store(observed &&
          observed.value().status() == vix::CompletionStatus::Success &&
          string_of(observed.value().value().body) == "independent");
    });
    const auto begin = std::chrono::steady_clock::now();
    auto second_accept = vix::network::run(provider, listener.accept());
    require(second_accept && second_accept.value().status() == vix::CompletionStatus::Success);
    auto second_handshake = vix::http::https_handshake(
        provider, second_accept.take().take(), tls_server);
    require(static_cast<bool>(second_handshake));
    auto negotiated = vix::network::run(provider, second_handshake.take());
    require(negotiated && negotiated.value().status() == vix::CompletionStatus::Success);
    auto session = negotiated.take().take();
    auto request_operation = session.receive_request();
    require(static_cast<bool>(request_operation));
    auto received = vix::network::run(provider, request_operation.take());
    require(received && received.value().status() == vix::CompletionStatus::Success);
    require(received.value().value().target == "/independent");
    vix::http::Response response;
    response.body = bytes("independent");
    auto send = session.send_response(response);
    require(static_cast<bool>(send));
    auto sent = vix::network::run(provider, send.take());
    require(sent && sent.value().status() == vix::CompletionStatus::Success);
    std::cerr << "https API: independent responsive response sent\n";
    session.close();
    responsive.join();
    std::cerr << "https API: independent responsive client joined\n";
    require(client_ok.load());
    require(!stalled_done.load(std::memory_order_acquire));
    const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - begin).count();
    std::cout << "independent responsive exchange: " << elapsed << " ms\n";
    auto premature_shutdown = provider.shutdown();
    require(!premature_shutdown &&
            premature_shutdown.error().identity() == vix::network::provider_in_use);
    require(stop_stalled.request_cancel());
    stalled.join();
    std::cerr << "https API: independent stalled handshake cancelled\n";
    require(stalled_cancelled.load());
    require(static_cast<bool>(stalled_client.close()));

    // An incomplete peer has a finite handshake lifetime and cannot retain
    // a connection after its deadline. The listener remains usable afterward.
    auto timed_connect = vix::network::run(provider, provider.connect(peer));
    require(timed_connect && timed_connect.value().status() == vix::CompletionStatus::Success);
    auto timed_client = timed_connect.take().take();
    auto timed_accept = vix::network::run(provider, listener.accept());
    require(timed_accept && timed_accept.value().status() == vix::CompletionStatus::Success);
    vix::http::ServerOptions timed_options;
    timed_options.operation.deadline = vix::Deadline::try_after(
        vix::MonotonicClock::now(), vix::Duration::milliseconds(100));
    auto timed_handshake = vix::http::https_handshake(
        provider, timed_accept.take().take(), tls_server, timed_options);
    require(static_cast<bool>(timed_handshake));
    auto expired = vix::network::run(provider, timed_handshake.take());
    std::cerr << "https API: independent handshake deadline returned\n";
    require(expired && expired.value().status() == vix::CompletionStatus::Failure);
    require(static_cast<bool>(timed_client.close()));

    for (int index = 0; index != 6; ++index)
    {
      auto connecting = vix::network::run(provider, provider.connect(peer));
      require(connecting && connecting.value().status() == vix::CompletionStatus::Success);
      auto client = connecting.take().take();
      auto accepting = vix::network::run(provider, listener.accept());
      require(accepting && accepting.value().status() == vix::CompletionStatus::Success);
      auto accepted_connection = accepting.take().take();
      vix::http::ServerOptions options;
      options.operation.deadline = vix::Deadline::try_after(
          vix::MonotonicClock::now(), vix::Duration::milliseconds(500));
      auto prepared = vix::http::https_handshake(
          provider, std::move(accepted_connection), tls_server, options);
      require(static_cast<bool>(prepared));
      if (index % 2 == 0)
      {
        auto malformed = bytes("not a TLS client hello");
        auto sending = vix::network::run(provider, client.send(malformed));
        require(sending && sending.value().status() == vix::CompletionStatus::Success);
        require(static_cast<bool>(client.shutdown_write()));
      }
      else
        require(static_cast<bool>(client.close()));
      auto failed = vix::network::run(provider, prepared.take());
      require(failed && failed.value().status() == vix::CompletionStatus::Failure);
      std::cerr << "https API: independent failed handshake " << index << " retired\n";
      if (index % 2 == 0) require(static_cast<bool>(client.close()));
    }

    auto other_created = vix::network::Provider::create();
    require(static_cast<bool>(other_created));
    auto other_provider = other_created.take();
    auto wrong_connect = vix::network::run(provider, provider.connect(peer));
    require(wrong_connect && wrong_connect.value().status() == vix::CompletionStatus::Success);
    auto wrong_client = wrong_connect.take().take();
    auto wrong_accept = vix::network::run(provider, listener.accept());
    require(wrong_accept && wrong_accept.value().status() == vix::CompletionStatus::Success);
    auto wrong_connection = wrong_accept.take().take();
    auto rejected = vix::http::https_handshake(
        other_provider, std::move(wrong_connection), tls_server);
    require(!rejected && rejected.error().identity() == vix::http::invalid_transport_provider);
    require(static_cast<bool>(wrong_connection.close()));
    require(static_cast<bool>(wrong_client.close()));
    require(static_cast<bool>(other_provider.shutdown()));
    require(static_cast<bool>(listener.close()));
    require(static_cast<bool>(provider.shutdown()));
  }

  void persistent_pipelined_https()
  {
    Credentials credentials;
    auto tls_server = server_config(credentials);
    auto tls_client = client_config(credentials, "localhost");
    auto created = vix::network::Provider::create();
    require(static_cast<bool>(created));
    auto provider = created.take();
    auto address = vix::network::Address::parse("127.0.0.1");
    require(static_cast<bool>(address));
    auto endpoint = vix::network::Endpoint::create(address.take(), 0);
    require(static_cast<bool>(endpoint));
    auto opened = provider.listen(endpoint.value());
    require(static_cast<bool>(opened));
    auto listener = opened.take();
    auto local = listener.local_endpoint();
    require(static_cast<bool>(local));
    const auto peer = local.take();

    std::atomic<bool> server_ok{false};
    std::thread server([&]
    {
      auto accepting = vix::network::run(provider, listener.accept());
      if (!accepting || accepting.value().status() != vix::CompletionStatus::Success) return;
      auto connection = accepting.take().take();
      auto prepared = vix::http::https_handshake_persistent(
          provider, std::move(connection), tls_server);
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
      std::cerr << "https API: pipeline server finished\n";
      server_ok.store(true, std::memory_order_release);
    });

    auto connected = vix::network::run(provider, provider.connect(peer));
    require(connected && connected.value().status() == vix::CompletionStatus::Success);
    auto channel_result = vix::tls::TlsChannel::create_client(
        connected.take().take(), tls_client);
    require(static_cast<bool>(channel_result));
    auto channel = channel_result.take();
    auto handshake = vix::network::run(provider, channel.handshake());
    require(handshake && handshake.value().status() == vix::CompletionStatus::Success);
    auto pipelined = bytes("GET /one HTTP/1.1\r\nHost: localhost\r\n\r\n"
                           "GET /two HTTP/1.1\r\nHost: localhost\r\n"
                           "Connection: close\r\n\r\n");
    auto sent = vix::network::run(provider, channel.send(pipelined));
    require(sent && sent.value().status() == vix::CompletionStatus::Success);
    std::string responses;
    for (int step = 0; step < 20 && responses.find("two") == std::string::npos; ++step)
    {
      std::array<std::byte, 4096> input{};
      vix::network::OperationOptions options;
      options.deadline = vix::Deadline::try_after(
          vix::MonotonicClock::now(), vix::Duration::seconds(2));
      auto received = vix::network::run(provider, channel.receive(input, options));
      require(received && received.value().status() == vix::CompletionStatus::Success);
      const auto count = received.take().take();
      for (std::size_t index = 0; index < count; ++index)
        responses.push_back(static_cast<char>(std::to_integer<unsigned char>(input[index])));
    }
    std::cerr << "https API: pipeline client received responses\n";
    server.join();
    std::cerr << "https API: pipeline server joined\n";
    require(server_ok.load(std::memory_order_acquire));
    require(responses.find("oneHTTP/1.1 200 OK") != std::string::npos);
    require(responses.find("two") != std::string::npos);
    channel.close();
    require(static_cast<bool>(listener.close()));
    bool retired = false;
    for (int attempt = 0; attempt < 100; ++attempt)
    {
      auto closed = provider.shutdown();
      if (closed) { retired = true; break; }
      require(closed.error().identity() == vix::network::provider_in_use);
      std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    require(retired);
  }

  void streaming_idle_authenticated_close()
  {
    Credentials credentials;
    auto tls_server = server_config(credentials);
    auto tls_client = client_config(credentials, "localhost");
    auto created = vix::network::Provider::create();
    require(static_cast<bool>(created));
    auto provider = created.take();
    auto address = vix::network::Address::parse("127.0.0.1");
    require(static_cast<bool>(address));
    auto endpoint = vix::network::Endpoint::create(address.take(), 0);
    require(static_cast<bool>(endpoint));
    auto opened = provider.listen(endpoint.value());
    require(static_cast<bool>(opened));
    auto listener = opened.take();
    auto local = listener.local_endpoint();
    require(static_cast<bool>(local));
    const auto peer = local.take();

    std::atomic<bool> server_ok{false};
    std::thread server([&]
    {
      auto accepting = vix::network::run(provider, listener.accept());
      if (!accepting || accepting.value().status() != vix::CompletionStatus::Success) return;
      std::cerr << "https API: idle-close server accepted\n";
      auto prepared = vix::http::https_handshake_persistent(
          provider, accepting.take().take(), tls_server);
      if (!prepared) return;
      auto accepted = vix::network::run(provider, prepared.take());
      if (!accepted || accepted.value().status() != vix::CompletionStatus::Success) return;
      std::cerr << "https API: idle-close server authenticated\n";
      auto session = accepted.take().take();
      for (unsigned exchange = 0; exchange < 2; ++exchange)
      {
        auto request_op = session.receive_request();
        if (!request_op) return;
        auto request = vix::network::run(provider, request_op.take());
        if (!request || request.value().status() != vix::CompletionStatus::Success) return;
        std::cerr << "https API: idle-close server received request\n";
        vix::http::Response response;
        response.body = bytes("ok");
        auto sending = session.send_response(response);
        if (!sending) return;
        auto sent = vix::network::run(provider, sending.take());
        if (!sent || sent.value().status() != vix::CompletionStatus::Success) return;
        std::cerr << "https API: idle-close server sent response\n";
      }
      auto next_op = session.receive_request_head();
      if (!next_op) return;
      auto next = vix::network::run(provider, next_op.take());
      std::cerr << "https API: idle-close server observed next result\n";
      server_ok.store(next && next.value().status() == vix::CompletionStatus::Failure &&
          next.value().error().identity() == vix::network::peer_closed,
          std::memory_order_release);
    });

    auto connected = vix::network::run(provider, provider.connect(peer));
    require(connected && connected.value().status() == vix::CompletionStatus::Success);
    auto channel_result = vix::tls::TlsChannel::create_client(connected.take().take(), tls_client);
    require(static_cast<bool>(channel_result));
    auto channel = channel_result.take();
    auto handshake = vix::network::run(provider, channel.handshake());
    require(handshake && handshake.value().status() == vix::CompletionStatus::Success);
    std::cerr << "https API: idle-close client authenticated\n";
    std::array<std::byte, 4096> input{};
    for (unsigned exchange = 0; exchange < 2; ++exchange)
    {
      auto sent = vix::network::run(provider, channel.send(bytes(
          "GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")));
      require(sent && sent.value().status() == vix::CompletionStatus::Success);
      auto received = vix::network::run(provider, channel.receive(input));
      require(received && received.value().status() == vix::CompletionStatus::Success);
      require(received.value().value() > 0);
      std::cerr << "https API: idle-close client received response\n";
    }
    auto closing = vix::network::run(provider, channel.shutdown());
    std::cerr << "https API: idle-close client shutdown returned\n";
    require(closing && closing.value().status() == vix::CompletionStatus::Success);
    server.join();
    std::cerr << "https API: idle-close server joined\n";
    if (!server_ok.load(std::memory_order_acquire))
      std::cerr << "streaming_idle_authenticated_close: server did not observe normal close\n";
    require(server_ok.load(std::memory_order_acquire));
    require(static_cast<bool>(listener.close()));
    const auto retired_by = std::chrono::steady_clock::now() + std::chrono::seconds(2);
    bool stopped = false;
    do
    {
      auto attempt = provider.shutdown();
      if (attempt)
      {
        stopped = true;
        break;
      }
      require(attempt.error().identity() == vix::network::provider_in_use);
      // Closing a persistent session from the server thread posts transport
      // retirement to the provider; completion can precede that queue turn.
      std::this_thread::sleep_for(std::chrono::milliseconds(1));
    } while (std::chrono::steady_clock::now() < retired_by);
    require(stopped);
  }
}

int main()
{
  std::cerr << "https API: authenticated exchange\n";
  authenticated_exchange_and_identity_failure();
  std::cerr << "https API: cooperative exchange\n";
  cooperative_https_exchange();
  std::cerr << "https API: independent handshakes\n";
  independent_server_handshakes();
  std::cerr << "https API: persistent pipeline\n";
  persistent_pipelined_https();
  std::cerr << "https API: authenticated idle close\n";
  streaming_idle_authenticated_close();
  std::cerr << "https API: complete\n";
}
