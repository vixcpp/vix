#pragma once

#include "Engine.hpp"

#include <vix/http/Http.hpp>

#include <memory>
#include <optional>
#include <span>

namespace vix::http::detail
{
  class PersistentTransport
  {
  public:
    virtual ~PersistentTransport() = default;
    virtual vix::Result<vix::network::Operation<std::size_t>> receive(
        std::span<std::byte>, vix::network::OperationOptions) = 0;
    virtual vix::Result<vix::network::Operation<void>> send(
        std::span<const std::byte>, vix::network::OperationOptions) = 0;
    // TCP needs no protocol close operation. TLS returns close_notify work.
    virtual std::optional<vix::network::Operation<void>> finish(
        vix::network::OperationOptions) = 0;
    // A TLS peer close_notify needs our reciprocal alert before transport
    // retirement; plain TCP has no corresponding protocol operation.
    virtual std::optional<vix::network::Operation<void>> finish_peer_close(
        vix::network::OperationOptions) = 0;
    virtual bool clean_peer_close(const vix::Error &) const noexcept = 0;
    virtual void close() noexcept = 0;
  };

  struct PersistentSessionAccess
  {
    static PersistentServerSession make(
        std::shared_ptr<vix::network::detail::ProviderCore>,
        std::unique_ptr<PersistentTransport>, vix::http::Limits);
  };
}
