#pragma once

#include <vix/Result.hpp>
#include <vix/ErrorIdentity.hpp>
#include <vix/network/Address.hpp>
#include <vix/network/Operation.hpp>
#include <vix/network/Provider.hpp>
#include <vix/network/TcpListener.hpp>

#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <span>
#include <string>
#include <vector>

namespace vix::http
{
  inline constexpr auto invalid_message = vix::ErrorIdentity::define<"vix.http">(10);
  inline constexpr auto message_too_large = vix::ErrorIdentity::define<"vix.http">(11);
  inline constexpr auto invalid_session_state = vix::ErrorIdentity::define<"vix.http">(12);
  inline constexpr auto unsupported_message = vix::ErrorIdentity::define<"vix.http">(13);
  inline constexpr auto invalid_transport_provider = vix::ErrorIdentity::define<"vix.http">(14);

  struct HeaderField
  {
    std::string name;
    std::string value;
  };

  // Message values own their fields, body, and trailers. Operations snapshot
  // values before returning, so callers may edit or destroy the originals.
  // Bodies are buffered and bounded; public streaming is not yet offered.
  struct Request
  {
    std::string method{"GET"};
    std::string target{"/"};
    std::string version{"HTTP/1.1"};
    std::vector<HeaderField> headers;
    std::vector<std::byte> body;
    std::vector<HeaderField> trailers;
  };

  struct Response
  {
    std::string version{"HTTP/1.1"};
    unsigned status_code{200};
    std::string reason{"OK"};
    std::vector<HeaderField> headers;
    std::vector<std::byte> body;
    std::vector<HeaderField> trailers;
  };

  struct StreamRequestHead
  {
    std::string method;
    std::string target;
    std::string version;
    std::vector<HeaderField> headers;
    std::optional<std::uint64_t> content_length;
    bool chunked{};
  };

  struct StreamBodyChunk
  {
    std::size_t bytes{};
    bool end{};
    std::vector<HeaderField> trailers;
  };

  struct Limits
  {
    // Defaults allow 64 KiB content with headers and chunk framing inside a
    // separate 128 KiB wire and decoded-message ceiling.
    std::size_t request_body_bytes{65536};
    std::size_t response_body_bytes{65536};
    std::size_t start_line_bytes{8192};
    std::size_t header_bytes{32768};
    std::size_t header_fields{100};
    std::size_t trailer_bytes{8192};
    std::size_t trailer_fields{32};
    std::size_t total_decoded_message_bytes{131072};
    std::size_t serialized_message_bytes{131072};
  };

  struct ExchangeOptions
  {
    vix::network::OperationOptions operation{};
    Limits limits{};
  };

  struct ServerOptions
  {
    vix::network::OperationOptions operation{};
    Limits limits{};
  };

  namespace detail
  {
    class SessionState;
    struct SessionAccess;
    class PersistentSessionState;
    struct PersistentSessionAccess;
  }

  // A one-request, one-response protocol session. It owns the accepted
  // transport until close(), destruction, or terminal protocol failure. The
  // application decides what the request means; this type does not route it.
  class ServerSession final
  {
  public:
    ServerSession(ServerSession &&) noexcept;
    ServerSession &operator=(ServerSession &&) noexcept;
    ServerSession(const ServerSession &) = delete;
    ServerSession &operator=(const ServerSession &) = delete;
    ~ServerSession();

    // May be started once. Cancellation and deadlines use OperationOptions;
    // a failed or cancelled receive closes the session.
    [[nodiscard]] vix::Result<vix::network::Operation<Request>> receive_request(
        vix::network::OperationOptions = {});
    // Requires one successfully received request and may be started once.
    // Cancellation or transport failure closes the session.
    [[nodiscard]] vix::Result<vix::network::Operation<void>> send_response(
        const Response &, vix::network::OperationOptions = {});
    void close() noexcept;

  private:
    explicit ServerSession(std::shared_ptr<detail::SessionState>) noexcept;
    std::shared_ptr<detail::SessionState> state_;
    friend struct detail::SessionAccess;
    friend vix::Result<vix::network::Operation<ServerSession>> accept(
        vix::network::Provider &, vix::network::TcpListener &, ServerOptions);
  };

  // A serial HTTP/1.1 server connection. One request is fully received before
  // its response begins; the next request begins only after that response
  // completes. Buffered bytes after a message remain owned by this session.
  // A malformed, incomplete, cancelled, or failed exchange retires it.
  // Individual receive/send operations have a finite 30-second default.
  class PersistentServerSession final
  {
  public:
    PersistentServerSession(PersistentServerSession &&) noexcept;
    PersistentServerSession &operator=(PersistentServerSession &&) noexcept;
    PersistentServerSession(const PersistentServerSession &) = delete;
    PersistentServerSession &operator=(const PersistentServerSession &) = delete;
    ~PersistentServerSession();

    // The optional idle deadline only applies until the first request byte.
    // The operation deadline continues to bound the full request.
    [[nodiscard]] vix::Result<vix::network::Operation<Request>> receive_request(
        vix::network::OperationOptions = {},
        std::optional<vix::Deadline> idle_deadline = {});
    // close_after_response permits an application to cap connection reuse.
    [[nodiscard]] vix::Result<vix::network::Operation<void>> send_response(
        const Response &, vix::network::OperationOptions = {},
        bool close_after_response = false);
    // Streaming methods form a serial alternative to receive_request and
    // send_response. The body span must outlive the read operation. Writes
    // snapshot at most 16 KiB before returning their operation.
    [[nodiscard]] vix::Result<vix::network::Operation<StreamRequestHead>>
    receive_request_head(vix::network::OperationOptions = {},
                         std::optional<vix::Deadline> idle_deadline = {});
    [[nodiscard]] vix::Result<vix::network::Operation<StreamBodyChunk>>
    read_request_body(std::span<std::byte>, vix::network::OperationOptions = {});
    // A known length selects Content-Length; nullopt selects chunked framing.
    // The Response supplies only status, reason, and headers.
    [[nodiscard]] vix::Result<vix::network::Operation<void>>
    begin_response(const Response &, std::optional<std::uint64_t> body_length,
                   vix::network::OperationOptions = {},
                   bool close_after_response = false);
    [[nodiscard]] vix::Result<vix::network::Operation<void>>
    write_response_body(std::span<const std::byte>,
                        vix::network::OperationOptions = {});
    [[nodiscard]] vix::Result<vix::network::Operation<void>>
    finish_response(vix::network::OperationOptions = {});
    [[nodiscard]] bool ready_for_request() const noexcept;
    void close() noexcept;

  private:
    explicit PersistentServerSession(std::shared_ptr<detail::PersistentSessionState>) noexcept;
    std::shared_ptr<detail::PersistentSessionState> state_;
    friend struct detail::PersistentSessionAccess;
  };

  // Synchronously snapshots and validates request before returning an
  // operation. The operation owns the snapshot and connection through one
  // bounded exchange. Cancellation completes as Cancelled; deadline expiry,
  // transport errors, and invalid peer messages complete with an error. A
  // finite 30 second deadline is applied, capped by any earlier caller
  // deadline.
  [[nodiscard]] vix::Result<vix::network::Operation<Response>> exchange(
      vix::network::Provider &, const vix::network::Endpoint &,
      const Request &, ExchangeOptions = {});

  // Accepts one transport and returns an HTTP session operation. A session
  // accepts exactly one request and sends at most one response. The accept
  // operation is cancellable and uses the earlier of the caller deadline and
  // a finite 30 second deadline.
  [[nodiscard]] vix::Result<vix::network::Operation<ServerSession>> accept(
      vix::network::Provider &, vix::network::TcpListener &,
      ServerOptions = {});

  // Accepts one connection and transfers its Network transport lease to a
  // serial persistent session. Existing accept() remains one-exchange.
  [[nodiscard]] vix::Result<vix::network::Operation<PersistentServerSession>>
  accept_persistent(vix::network::Provider &, vix::network::TcpListener &,
                    ServerOptions = {});
}
