#pragma once

#include "PrivateExchange.hpp"

#include <vix/ErrorIdentity.hpp>
#include <vix/tls/TlsChannel.hpp>

namespace vix::http::detail
{
  // Called only after HTTP framing has established the complete response and
  // the channel is attempting its final TLS shutdown. Other failures retain
  // their original identity and fail the exchange.
  [[nodiscard]] bool completed_response_allows_transport_close(
      const vix::ErrorIdentity &) noexcept;

  // Private test-only observation seam. It reports exchange progression but
  // never participates in scheduling, cancellation, or completion.
  struct PrivateExchangeTestObserver
  {
    void (*phase)(void *, const char *) noexcept{};
    void *context{};
  };

  // Private HTTPS composition path. TlsChannel is consumed and retains
  // exclusive ownership of its Network TCP lease for the whole exchange.
  [[nodiscard]] vix::Result<vix::network::Operation<ExchangeResponse>>
  start_private_tls_exchange(vix::tls::TlsChannel &&,
                             std::span<const std::byte> serialized_request,
                             vix::network::OperationOptions = {},
                             vix::Duration exchange_lifetime =
                                 default_exchange_lifetime,
                             std::size_t receive_chunk_for_test =
                                 default_exchange_receive_chunk,
                             PrivateExchangeTestObserver = {},
                             bool establish_default_deadline = true,
                             std::size_t response_body_limit = 65536,
                             Limits parser_limits = {});
}
