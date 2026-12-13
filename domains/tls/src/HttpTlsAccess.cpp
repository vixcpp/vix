#include "HttpTlsAccess.hpp"

#include "PrivateChannel.hpp"

#include <utility>

namespace vix::tls::detail
{
  std::shared_ptr<vix::network::detail::ProviderCore>
  HttpTlsAccess::provider(const TlsChannel &channel) noexcept
  {
    return channel.channel_ ? channel.channel_->provider_for_http_composition()
                            : nullptr;
  }

  vix::network::Operation<void> HttpTlsAccess::shutdown_after_response(
      TlsChannel &channel, vix::network::OperationOptions options)
  {
    return channel.channel_->shutdown_after_http_response(
        std::move(options.cancellation), options.deadline);
  }
}
