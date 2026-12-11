#pragma once

#include <vix/http/Http.hpp>
#include <vix/tls/TlsConfig.hpp>
#include <vix/tls/Errors.hpp>

namespace vix::http
{
  namespace detail { class HttpsSessionState; struct HttpsSessionAccess; }

  // HTTPS operations compose the HTTP and TLS Domains. These declarations are
  // installed with the legacy-named HTTPSTLSExperimental package component.
  class HttpsServerSession final
  {
  public:
    HttpsServerSession(HttpsServerSession &&) noexcept;
    HttpsServerSession &operator=(HttpsServerSession &&) noexcept;
    HttpsServerSession(const HttpsServerSession &) = delete;
    HttpsServerSession &operator=(const HttpsServerSession &) = delete;
    ~HttpsServerSession();

    [[nodiscard]] vix::Result<vix::network::Operation<Request>> receive_request(
        vix::network::OperationOptions = {});
    [[nodiscard]] vix::Result<vix::network::Operation<void>> send_response(
        const Response &, vix::network::OperationOptions = {});
    void close() noexcept;

  private:
    explicit HttpsServerSession(std::shared_ptr<detail::HttpsSessionState>) noexcept;
    std::shared_ptr<detail::HttpsSessionState> state_;
    friend struct detail::HttpsSessionAccess;
    friend vix::Result<vix::network::Operation<HttpsServerSession>> https_accept(
        vix::network::Provider &, vix::network::TcpListener &,
        const vix::tls::TlsServerConfig &, ServerOptions);
  };

  // The client config is mandatory: failure to authenticate is terminal and
  // never falls back to plaintext HTTP.
  [[nodiscard]] vix::Result<vix::network::Operation<Response>> https_exchange(
      vix::network::Provider &, const vix::network::Endpoint &, const Request &,
      const vix::tls::TlsClientConfig &, ExchangeOptions = {});

  // Takes ownership of an already accepted TCP connection and negotiates TLS
  // independently of the listener. The connection must belong to provider.
  // Ownership transfers when an operation is returned successfully. On a
  // preparation error the caller retains the connection. Once transferred,
  // the moved-from connection must not be reused. Failure, cancellation, and
  // deadline expiry retire the transport. The returned session is authenticated
  // and supports one request and one response. The earlier of the caller's
  // deadline and 30 seconds bounds negotiation and subsequent session I/O.
  [[nodiscard]] vix::Result<vix::network::Operation<HttpsServerSession>> https_handshake(
      vix::network::Provider &, vix::network::TcpConnection &&,
      const vix::tls::TlsServerConfig &, ServerOptions = {});

  // Accepts one TCP connection, then uses the same handshake operation to
  // return an authenticated one-request/one-response HTTP session.
  [[nodiscard]] vix::Result<vix::network::Operation<HttpsServerSession>> https_accept(
      vix::network::Provider &, vix::network::TcpListener &,
      const vix::tls::TlsServerConfig &, ServerOptions = {});

  // Negotiate an already accepted connection, then transfer its authenticated
  // TLS channel to a serial persistent HTTP/1.1 session.
  [[nodiscard]] vix::Result<vix::network::Operation<PersistentServerSession>>
  https_handshake_persistent(vix::network::Provider &,
                             vix::network::TcpConnection &&,
                             const vix::tls::TlsServerConfig &,
                             ServerOptions = {});
}
