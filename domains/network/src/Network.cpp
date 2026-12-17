#include "Engine.hpp"
#include "SocketPlatform.hpp"
#include <vix/network/Provider.hpp>
#include <vix/network/TcpConnection.hpp>
#include <vix/network/TcpListener.hpp>
#include <vix/network/Address.hpp>
#include <vix/network/Errors.hpp>
#include <algorithm>
#include <optional>
#include <limits>
#include <system_error>
#include <utility>

namespace vix::network::detail
{
  vix::Error transport_error_for_test(int error) noexcept { return transport_error(error, "test"); }
  #ifdef VIX_NETWORK_TEST_CAPTURE
  namespace
  {
    thread_local const TcpConnectionState *read_capture_connection_for_test{};
    thread_local std::function<void(std::shared_ptr<OperationRecord<std::size_t>>)> read_capture_for_test;
    thread_local const TcpConnectionState *write_capture_connection_for_test{};
    thread_local std::function<void(std::shared_ptr<OperationRecord<void>>)> write_capture_for_test;
    std::function<void(std::shared_ptr<OperationRecord<std::size_t>>)> take_read_capture_for_test(const TcpConnectionState *connection)
    {
      if (read_capture_connection_for_test != connection)
        return {};
      read_capture_connection_for_test = nullptr;
      return std::move(read_capture_for_test);
    }
    std::function<void(std::shared_ptr<OperationRecord<void>>)> take_write_capture_for_test(const TcpConnectionState *connection)
    {
      if (write_capture_connection_for_test != connection)
        return {};
      write_capture_connection_for_test = nullptr;
      return std::move(write_capture_for_test);
    }
  }
  #endif
  class TcpConnectionState : public std::enable_shared_from_this<TcpConnectionState>
  {
  public:
    TcpConnectionState(NativeSocket fd, std::shared_ptr<ProviderCore> provider) noexcept : fd_(fd), provider_(provider), lease_(std::in_place, std::move(provider)) {}
    TcpConnectionState(NativeSocket fd, ProviderResourceLease lease) noexcept : fd_(fd), provider_(lease.provider()), lease_(std::in_place, std::move(lease)) {}
    ~TcpConnectionState()
    {
      if (provider_->cooperative() && !provider_->on_owner_thread())
        std::terminate();
      if (transport_owner_ != TcpTransportOwner::none && !closed_)
        std::terminate();
      (void)close();
    }
    vix::Result<void> close() noexcept
    {
      if (provider_->cooperative() && !provider_->on_owner_thread())
        return vix::Error{operation_in_progress, "cooperative connection is thread-affine"};
      std::lock_guard lock(mutex_);
      if (closed_)
        return error_ ? vix::Result<void>{*error_} : vix::Result<void>::success();
      if (transport_owner_ != TcpTransportOwner::none)
        return vix::Error{transport_owned, "transport is owned by a private Network lease"};
      return close_locked();
    }
    vix::Result<void> shutdown_write(
        TcpTransportOwner owner = TcpTransportOwner::none) noexcept
    {
      if (provider_->cooperative() && !provider_->on_owner_thread())
        return vix::Error{operation_in_progress, "cooperative connection is thread-affine"};
      std::lock_guard lock(mutex_);
      if (transport_owner_ != owner ||
          (owner != TcpTransportOwner::none && transport_release_pending_))
        return vix::Error{transport_owned, "transport is owned by a private Network lease"};
      if (closed_)
        return vix::Error{peer_closed,"connection is closed"};
      if (write_active_)
        return vix::Error{operation_in_progress,"write operation is active"};
      if (write_shutdown_)
        return vix::Result<void>::success();
      for (;;)
      {
        if (shutdown_socket_write(fd_) == 0)
        {
          write_shutdown_=true;
          return vix::Result<void>::success();
        }
        const int error = last_socket_error();
        if (socket_error_interrupted(error))
          continue;
        return transport_error(error, "shutdown write");
      }
    }
    int native_fd_for_test() const noexcept { return static_cast<int>(fd_); }
    vix::network::Operation<std::size_t> receive(std::span<std::byte> buffer, OperationOptions options,
                                                 TcpTransportOwner owner = TcpTransportOwner::none);
    vix::network::Operation<void> send(std::span<const std::byte> buffer, OperationOptions options,
                                       TcpTransportOwner owner = TcpTransportOwner::none);

  private:
    friend class NetworkAccess;
    friend class TcpTransportLease;
    vix::Result<void> claim_transport_ownership(TcpTransportOwner owner) noexcept
    {
      if (owner == TcpTransportOwner::none)
        return vix::Error{transport_owned, "an exclusive transport owner is required"};
      if (provider_->cooperative() && !provider_->on_owner_thread())
        return vix::Error{operation_in_progress, "cooperative connection is thread-affine"};
      std::lock_guard lock(mutex_);
      if (closed_)
        return vix::Error{peer_closed, "connection is closed"};
      if (transport_owner_ != TcpTransportOwner::none)
        return vix::Error{transport_owned, "transport already has a private owner"};
      if (read_active_ || write_active_)
        return vix::Error{operation_in_progress, "transport operation is active"};
      transport_owner_ = owner;
      return vix::Result<void>::success();
    }
    vix::Result<void> close_locked() noexcept
    {
      if (closed_)
        return error_ ? vix::Result<void>{*error_} : vix::Result<void>::success();
      if (read_active_ || write_active_)
        return vix::Error{operation_in_progress, "transport operation is active"};
      closed_ = true;
      if (descriptor_)
        provider_->retire(std::exchange(descriptor_, 0));
      const NativeSocket fd = std::exchange(fd_, invalid_socket);
      if (fd != invalid_socket && close_native_socket(fd) != 0)
        error_.emplace(vix::Error{close_failed, "close"});
      lease_.reset();
      return error_ ? vix::Result<void>{*error_} : vix::Result<void>::success();
    }
    void close_from_transport_lease(TcpTransportOwner owner) noexcept
    {
      if (provider_->cooperative() && !provider_->on_owner_thread())
        std::terminate();
      std::lock_guard lock(mutex_);
      if (transport_owner_ != owner || owner == TcpTransportOwner::none)
        std::terminate();
      transport_release_pending_ = true;
      if (!read_active_ && !write_active_)
        (void)close_locked();
    }
    template <class T>
    void release_direction(bool read)
    {
      std::lock_guard lock(mutex_);
      if (read)
      {
        read_active_ = false;
        read_result_published_ = false;
        read_record_.reset();
        read_buffer_ = {};
        ++read_slot_releases_for_test_;
      }
      else
      {
        write_active_ = false;
        write_result_published_ = false;
        write_record_.reset();
        write_buffer_ = {};
        write_offset_at_terminal_release_for_test_ = write_offset_;
        write_offset_ = 0;
        ++write_slot_releases_for_test_;
      }
      if (transport_release_pending_ && !read_active_ && !write_active_)
        (void)close_locked();
      else
        update_interest_locked();
    }
    void update_interest_locked()
    {
      if (!descriptor_)
        return;
      if (!read_active_ && !write_active_)
      {
        provider_->retire(std::exchange(descriptor_, 0));
        return;
      }
      auto weak = weak_from_this();
      (void)provider_->set_descriptor_handlers(descriptor_,
                                               read_active_ ? ReadinessHandler{[weak](std::uint32_t)
                                                                               { if(auto self=weak.lock()) return self->progress_receive(); return false; }}
                                                            : ReadinessHandler{},
                                               write_active_ ? ReadinessHandler{[weak](std::uint32_t)
                                                                                { if(auto self=weak.lock()) return self->progress_send(); return false; }}
                                                             : ReadinessHandler{});
    }
    bool progress_receive();
    bool progress_send();
    bool ensure_descriptor_locked();
    void hold_progression_for_test(bool hold) noexcept
    {
      std::lock_guard lock(mutex_);
      progression_held_for_test_ = hold;
    }
    bool post_read_progression_for_test()
    {
      auto self = shared_from_this();
      return provider_->post([self] { self->progress_receive(); });
    }
    bool post_write_progression_for_test()
    {
      auto self = shared_from_this();
      return provider_->post([self] { self->progress_send(); });
    }
    void publish_receive_for_test(vix::Completion<std::size_t> completion)
    {
      std::shared_ptr<OperationRecord<std::size_t>> record;
      {
        std::lock_guard lock(mutex_);
        record = read_record_.lock();
      }
      if (record)
        record->publish_native_for_test(std::move(completion));
    }
    void publish_send_for_test(vix::Completion<void> completion)
    {
      if (completion.status() == vix::CompletionStatus::Success)
      {
        std::lock_guard lock(mutex_);
        write_offset_ = write_buffer_.size();
      }
      std::shared_ptr<OperationRecord<void>> record;
      {
        std::lock_guard lock(mutex_);
        record = write_record_.lock();
      }
      if (record)
        record->publish_native_for_test(std::move(completion));
    }
    void fail_descriptor_arm_for_test(bool fail) noexcept
    {
      std::lock_guard lock(mutex_);
      fail_descriptor_arm_for_test_ = fail;
    }
#ifdef VIX_NETWORK_TEST_CAPTURE
    void limit_send_chunk_for_test(std::size_t limit) noexcept
    {
      std::lock_guard lock(mutex_);
      max_send_chunk_for_test_ = limit == 0 ? 1 : limit;
    }
    void limit_receive_chunk_for_test(std::size_t limit) noexcept
    {
      std::lock_guard lock(mutex_);
      max_receive_chunk_for_test_ = limit == 0 ? 1 : limit;
    }
    void set_before_native_receive_hook_for_test(void (*hook)(void *) noexcept, void *context) noexcept
    {
      std::lock_guard lock(mutex_);
      before_native_receive_hook_for_test_ = hook;
      before_native_receive_context_for_test_ = context;
    }
    void set_before_start_enqueue_hook_for_test(void (*hook)(void *) noexcept, void *context) noexcept
    {
      std::lock_guard lock(mutex_);
      before_start_enqueue_hook_for_test_ = hook;
      before_start_enqueue_context_for_test_ = context;
    }
    void set_before_start_execute_hook_for_test(void (*hook)(void *) noexcept, void *context) noexcept
    {
      std::lock_guard lock(mutex_);
      before_start_execute_hook_for_test_ = hook;
      before_start_execute_context_for_test_ = context;
    }
    void run_start_hook_for_test(bool before_enqueue) noexcept
    {
      void (*hook)(void *) noexcept{};
      void *context{};
      {
        std::lock_guard lock(mutex_);
        if (before_enqueue)
        {
          hook = std::exchange(before_start_enqueue_hook_for_test_, nullptr);
          context = std::exchange(before_start_enqueue_context_for_test_, nullptr);
        }
        else
        {
          hook = std::exchange(before_start_execute_hook_for_test_, nullptr);
          context = std::exchange(before_start_execute_context_for_test_, nullptr);
        }
      }
      if (hook)
        hook(context);
    }
#endif
    NetworkAccess::TransportCountersForTest transport_counters_for_test()
    {
      std::lock_guard lock(mutex_);
      return {read_progressions_for_test_, write_progressions_for_test_, native_recv_attempts_for_test_, native_send_attempts_for_test_,
              read_buffer_accesses_for_test_, write_buffer_accesses_for_test_, read_slot_releases_for_test_, write_slot_releases_for_test_, write_offset_, write_offset_at_terminal_release_for_test_, descriptor_arm_attempts_for_test_, descriptor_arm_wrong_thread_for_test_, maximum_native_receive_bytes_for_test_, maximum_native_send_bytes_for_test_};
    }
    NativeSocket fd_{invalid_socket};
    std::shared_ptr<ProviderCore> provider_;
    bool closed_{}, write_shutdown_{};
    TcpTransportOwner transport_owner_{TcpTransportOwner::none};
    bool transport_release_pending_{};
    bool read_active_{}, write_active_{};
    bool read_result_published_{}, write_result_published_{};
    std::weak_ptr<OperationRecord<std::size_t>> read_record_;
    std::weak_ptr<OperationRecord<void>> write_record_;
    std::span<std::byte> read_buffer_{};
    std::span<const std::byte> write_buffer_{};
    std::size_t write_offset_{};
    std::uint64_t descriptor_{};
    std::mutex mutex_;
    std::optional<ProviderResourceLease> lease_;
    std::optional<vix::Error> error_;
    bool progression_held_for_test_{};
    bool fail_descriptor_arm_for_test_{};
#ifdef VIX_NETWORK_TEST_CAPTURE
    void (*before_native_receive_hook_for_test_)(void *) noexcept{};
    void *before_native_receive_context_for_test_{};
    void (*before_start_enqueue_hook_for_test_)(void *) noexcept{};
    void *before_start_enqueue_context_for_test_{};
    void (*before_start_execute_hook_for_test_)(void *) noexcept{};
    void *before_start_execute_context_for_test_{};
    std::size_t max_send_chunk_for_test_{static_cast<std::size_t>(-1)};
    std::size_t max_receive_chunk_for_test_{static_cast<std::size_t>(-1)};
#endif
    std::uint64_t read_progressions_for_test_{}, write_progressions_for_test_{};
    std::uint64_t native_recv_attempts_for_test_{}, native_send_attempts_for_test_{};
    std::uint64_t read_buffer_accesses_for_test_{}, write_buffer_accesses_for_test_{};
    std::uint64_t read_slot_releases_for_test_{}, write_slot_releases_for_test_{};
    std::size_t write_offset_at_terminal_release_for_test_{};
    std::uint64_t descriptor_arm_attempts_for_test_{};
    std::uint64_t descriptor_arm_wrong_thread_for_test_{};
    std::size_t maximum_native_receive_bytes_for_test_{};
    std::size_t maximum_native_send_bytes_for_test_{};
  };

  class TcpListenerState : public std::enable_shared_from_this<TcpListenerState>
  {
  public:
    TcpListenerState(NativeSocket fd, Endpoint endpoint, std::shared_ptr<ProviderCore> provider) noexcept
      : fd_(fd), endpoint_(std::move(endpoint)), provider_(std::move(provider)), lease_(std::in_place, provider_) {}
    ~TcpListenerState()
    {
      if (provider_->cooperative() && !provider_->on_owner_thread())
        std::terminate();
      (void)close();
    }

    vix::Result<Endpoint> local_endpoint() const
    {
      std::lock_guard lock(mutex_);
      if (closed_)
        return vix::Error{peer_closed, "listener is closed"};
      return endpoint_;
    }
    vix::Result<void> close() noexcept
    {
      if (provider_->cooperative() && !provider_->on_owner_thread())
        return vix::Error{operation_in_progress, "cooperative listener is thread-affine"};
      std::uint64_t descriptor{};
      NativeSocket fd{invalid_socket};
      {
        std::lock_guard lock(mutex_);
        if (closed_)
          return error_ ? vix::Result<void>{*error_} : vix::Result<void>::success();
        if (accept_active_)
          return vix::Error{operation_in_progress, "accept operation is active"};
        closed_ = true;
        descriptor = std::exchange(descriptor_, 0);
        fd = std::exchange(fd_, invalid_socket);
      }
      if (descriptor)
        provider_->retire(descriptor);
      if (fd != invalid_socket && close_native_socket(fd) != 0)
        error_.emplace(vix::Error{close_failed, "close listener"});
      lease_.reset();
      return error_ ? vix::Result<void>{*error_} : vix::Result<void>::success();
    }

    vix::network::Operation<TcpConnection> accept(OperationOptions options);

  private:
    void release_accept()
    {
      std::uint64_t descriptor{};
      {
        std::lock_guard lock(mutex_);
        accept_active_ = false;
        accept_result_published_ = false;
        accept_record_.reset();
        ++accept_generation_;
        descriptor = std::exchange(descriptor_, 0);
      }
      if (descriptor)
        provider_->retire(descriptor);
    }
    void progress_accept(std::uint64_t generation)
    {
      std::shared_ptr<OperationRecord<TcpConnection>> record;
      NativeSocket fd{invalid_socket};
      {
        std::lock_guard lock(mutex_);
        if (closed_ || generation != accept_generation_ || !accept_active_ || accept_result_published_)
          return;
        record = accept_record_.lock();
        fd = fd_;
      }
      if (!record)
        return;
      for (;;)
      {
        int error{};
        const NativeSocket accepted = accept_tcp_socket(fd, error);
        if (accepted != invalid_socket)
        {
          {
            std::lock_guard lock(mutex_);
            if (closed_ || generation != accept_generation_ || !accept_active_ || accept_result_published_ || accept_record_.lock() != record)
            {
              (void)close_native_socket(accepted);
              return;
            }
            accept_result_published_ = true;
          }
          if (!record->adopt_native_for_test(accepted))
          {
            (void)close_native_socket(accepted);
            std::terminate();
          }
          record->publish_native_success_with([](NativeSocket client_fd, ProviderResourceLease lease)
                                              { return make_tcp_connection(client_fd, std::move(lease)); });
          return;
        }
        if (socket_error_accept_retry(error))
          continue;
        if (socket_error_would_block(error))
          return;
        {
          std::lock_guard lock(mutex_);
          if (generation != accept_generation_ || !accept_active_ || accept_result_published_ || accept_record_.lock() != record)
            return;
          accept_result_published_ = true;
        }
        record->publish_native_for_test(vix::Completion<TcpConnection>{transport_error(error, "accept")});
        return;
      }
    }

    NativeSocket fd_{invalid_socket};
    Endpoint endpoint_;
    std::shared_ptr<ProviderCore> provider_;
    mutable std::mutex mutex_;
    bool closed_{}, accept_active_{}, accept_result_published_{};
    std::weak_ptr<OperationRecord<TcpConnection>> accept_record_;
    std::uint64_t descriptor_{};
    std::uint64_t accept_generation_{};
    std::optional<ProviderResourceLease> lease_;
    std::optional<vix::Error> error_;
  };

  bool TcpConnectionState::ensure_descriptor_locked()
  {
#ifdef VIX_NETWORK_TEST_CAPTURE
    ++descriptor_arm_attempts_for_test_;
    if (!provider_->on_owner_thread())
      ++descriptor_arm_wrong_thread_for_test_;
#endif
    if (descriptor_)
      return true;
    if (fail_descriptor_arm_for_test_)
      return false;
    auto weak = weak_from_this();
    descriptor_ = provider_->register_descriptor(fd_,
                                                 read_active_ ? ReadinessHandler{[weak](std::uint32_t)
                                                                                 { if(auto self=weak.lock()) return self->progress_receive(); return false; }}
                                                              : ReadinessHandler{},
                                                 write_active_ ? ReadinessHandler{[weak](std::uint32_t)
                                                                                  { if(auto self=weak.lock()) return self->progress_send(); return false; }}
                                                               : ReadinessHandler{});
    return descriptor_ != 0;
  }
  bool TcpConnectionState::progress_receive()
  {
    std::shared_ptr<OperationRecord<std::size_t>> record;
    std::span<std::byte> buffer;
    NativeSocket fd;
#ifdef VIX_NETWORK_TEST_CAPTURE
    std::size_t max_receive_chunk;
#endif
#ifdef VIX_NETWORK_TEST_CAPTURE
    void (*before_native_receive)(void *) noexcept{};
    void *before_native_receive_context{};
#endif
    {
      std::lock_guard lock(mutex_);
      ++read_progressions_for_test_;
      if (!read_active_ || closed_ || read_result_published_)
        return false;
      if (progression_held_for_test_)
        return true;
      record = read_record_.lock();
      if (!record)
        return false;
      buffer = read_buffer_;
      fd = fd_;
#ifdef VIX_NETWORK_TEST_CAPTURE
      max_receive_chunk = max_receive_chunk_for_test_;
      before_native_receive = before_native_receive_hook_for_test_;
      before_native_receive_context = before_native_receive_context_for_test_;
#endif
    }
    for (;;)
    {
      {
        std::lock_guard lock(mutex_);
        if (!read_active_ || closed_)
          return false;
        ++native_recv_attempts_for_test_;
        ++read_buffer_accesses_for_test_;
      }
#ifdef VIX_NETWORK_TEST_CAPTURE
      if (before_native_receive)
        before_native_receive(before_native_receive_context);
#endif
      auto receive_buffer = buffer;
#ifdef VIX_NETWORK_TEST_CAPTURE
      if (receive_buffer.size() > max_receive_chunk)
        receive_buffer = receive_buffer.first(max_receive_chunk);
#endif
      const auto result = receive_socket(fd, receive_buffer);
      if (result >= 0)
      {
        {
          std::lock_guard lock(mutex_);
          if (!read_active_ || closed_ || read_result_published_ || read_record_.lock() != record)
            return false;
          maximum_native_receive_bytes_for_test_ = std::max(
              maximum_native_receive_bytes_for_test_, static_cast<std::size_t>(result));
          read_result_published_ = true;
        }
        record->publish_native_for_test(vix::Completion<std::size_t>{static_cast<std::size_t>(result)});
        return false;
      }
      const int error = last_socket_error();
      if (socket_error_interrupted(error))
        continue;
      if (socket_error_would_block(error))
        return true;
      {
        std::lock_guard lock(mutex_);
        if (!read_active_ || closed_ || read_result_published_ || read_record_.lock() != record)
          return false;
        read_result_published_ = true;
      }
      record->publish_native_for_test(vix::Completion<std::size_t>{transport_error(error, "recv")});
      return false;
    }
  }
  bool TcpConnectionState::progress_send()
  {
    std::shared_ptr<OperationRecord<void>> record;
    std::span<const std::byte> buffer;
    std::size_t offset;
#ifdef VIX_NETWORK_TEST_CAPTURE
    std::size_t max_send_chunk;
#endif
    NativeSocket fd;
    {
      std::lock_guard lock(mutex_);
      ++write_progressions_for_test_;
      if (!write_active_ || closed_ || write_result_published_)
        return false;
      if (progression_held_for_test_)
        return true;
      record = write_record_.lock();
      if (!record)
        return false;
      buffer = write_buffer_;
      offset = write_offset_;
      fd = fd_;
#ifdef VIX_NETWORK_TEST_CAPTURE
      max_send_chunk = max_send_chunk_for_test_;
#endif
    }
    // A readiness notification and the starter command can both be queued.
    // Once one has advanced the complete span, later callbacks are inert.
    if (offset == buffer.size())
      return false;
    for (;;)
    {
      {
        std::lock_guard lock(mutex_);
        if (!write_active_ || closed_)
          return false;
        ++native_send_attempts_for_test_;
        ++write_buffer_accesses_for_test_;
      }
      auto remaining = buffer.subspan(offset);
#ifdef VIX_NETWORK_TEST_CAPTURE
      if (remaining.size() > max_send_chunk)
        remaining = remaining.first(max_send_chunk);
#endif
      const auto result = send_socket(fd, remaining);
      if (result > 0)
      {
        offset += static_cast<std::size_t>(result);
        {
          std::lock_guard lock(mutex_);
          if (!write_active_)
            return false;
          maximum_native_send_bytes_for_test_ = std::max(
              maximum_native_send_bytes_for_test_, static_cast<std::size_t>(result));
          write_offset_ = offset;
        }
        if (offset == buffer.size())
        {
          {
            std::lock_guard lock(mutex_);
            if (!write_active_ || closed_ || write_result_published_ || write_record_.lock() != record)
              return false;
            write_result_published_ = true;
          }
          record->publish_native_for_test(vix::Completion<void>::success());
          return false;
        }
        continue;
      }
      const int error = last_socket_error();
      if (result < 0 && socket_error_interrupted(error))
        continue;
      if (result < 0 && socket_error_would_block(error))
        return true;
      {
        std::lock_guard lock(mutex_);
        if (!write_active_ || closed_ || write_result_published_ || write_record_.lock() != record)
          return false;
        write_result_published_ = true;
      }
      record->publish_native_for_test(vix::Completion<void>{transport_error(result < 0 ? error : socket_error_peer_closed_code(), "send")});
      return false;
    }
  }
  vix::network::Operation<std::size_t> TcpConnectionState::receive(std::span<std::byte> buffer,
                                                                   OperationOptions options,
                                                                   TcpTransportOwner owner)
  {
    auto self = shared_from_this();
#ifdef VIX_NETWORK_TEST_CAPTURE
    auto capture = take_read_capture_for_test(self.get());
    return OperationFactory<std::size_t>::make_with_capture(provider_, [self, buffer, options, owner](auto record) mutable
#else
    return OperationFactory<std::size_t>::make(provider_, [self, buffer, options, owner](auto record) mutable
#endif
                                               {
      if (self->provider_->cooperative() && !self->provider_->on_owner_thread())
      { record->complete(vix::Completion<std::size_t>{vix::Error{operation_in_progress, "cooperative connection is thread-affine"}}); return; }
      bool closed = false, claimed = false, empty = false;
      { std::lock_guard lock(self->mutex_);
        if(self->transport_owner_ != owner ||
           (owner != TcpTransportOwner::none && self->transport_release_pending_)) claimed = true;
        else if(self->closed_) closed = true;
        else if(buffer.empty()) empty = true;
        else {
        if(self->read_active_) std::terminate();
        self->read_active_=true; self->read_result_published_=false; self->read_record_=record; self->read_buffer_=buffer;
        record->set_terminal_cleanup([self]{ self->release_direction<std::size_t>(true); });
        }
      }
      if(claimed) { record->complete(vix::Completion<std::size_t>{vix::Error{transport_owned,"transport has an exclusive private owner"}}); return; }
      if(closed) { record->complete(vix::Completion<std::size_t>{vix::Error{peer_closed,"connection is closed"}}); return; }
      if(empty) { record->complete(vix::Completion<std::size_t>{std::size_t{0}}); return; }
      record->observe_cancellation(options.cancellation); if(options.deadline) record->observe_deadline(*options.deadline);
#ifdef VIX_NETWORK_TEST_CAPTURE
      self->run_start_hook_for_test(true);
#endif
      if(!self->provider_->post([self, record]
      {
#ifdef VIX_NETWORK_TEST_CAPTURE
        self->run_start_hook_for_test(false);
#endif
        bool active = false;
        bool arm_failed = false;
        {
          std::lock_guard lock(self->mutex_);
          active = self->read_active_ && !self->closed_ &&
                   self->read_record_.lock() == record;
          if (active)
            arm_failed = !self->ensure_descriptor_locked();
        }
        if (!active)
          return;
        if (arm_failed)
        {
          record->complete(vix::Completion<std::size_t>{
              vix::Error{io_failure, "cannot arm receive"}});
          return;
        }
        self->progress_receive();
      })) record->complete(vix::Completion<std::size_t>{vix::Error{provider_stopped,"provider is stopped"}})
#ifdef VIX_NETWORK_TEST_CAPTURE
      ; },std::move(capture));
#else
      ; });
#endif
  }
  vix::network::Operation<void> TcpConnectionState::send(std::span<const std::byte> buffer,
                                                         OperationOptions options,
                                                         TcpTransportOwner owner)
  {
    auto self = shared_from_this();
#ifdef VIX_NETWORK_TEST_CAPTURE
    auto capture = take_write_capture_for_test(self.get());
    return OperationFactory<void>::make_with_capture(provider_, [self, buffer, options, owner](auto record) mutable
#else
    return OperationFactory<void>::make(provider_, [self, buffer, options, owner](auto record) mutable
#endif
                                        {
      if (self->provider_->cooperative() && !self->provider_->on_owner_thread())
      { record->complete(vix::Completion<void>{vix::Error{operation_in_progress, "cooperative connection is thread-affine"}}); return; }
      bool closed = false, claimed = false, write_is_shutdown = false;
      { std::lock_guard lock(self->mutex_);
        if(self->transport_owner_ != owner ||
           (owner != TcpTransportOwner::none && self->transport_release_pending_)) claimed = true;
        else if(self->closed_) closed = true;
        else if(self->write_shutdown_) write_is_shutdown = true;
        else if(buffer.empty()) { }
        else {
        if(self->write_active_) std::terminate();
        self->write_active_=true; self->write_result_published_=false; self->write_record_=record; self->write_buffer_=buffer; self->write_offset_=0;
        record->set_terminal_cleanup([self]{ self->release_direction<void>(false); });
        }
      }
      if(claimed) { record->complete(vix::Completion<void>{vix::Error{transport_owned,"transport has an exclusive private owner"}}); return; }
      if(closed) { record->complete(vix::Completion<void>{vix::Error{peer_closed,"connection is closed"}}); return; }
      if(write_is_shutdown) { record->complete(vix::Completion<void>{vix::Error{vix::network::write_shutdown,"connection write direction is shut down"}}); return; }
      if(buffer.empty()) { record->complete(vix::Completion<void>::success()); return; }
      record->observe_cancellation(options.cancellation); if(options.deadline) record->observe_deadline(*options.deadline);
#ifdef VIX_NETWORK_TEST_CAPTURE
      self->run_start_hook_for_test(true);
#endif
      if(!self->provider_->post([self, record]
      {
#ifdef VIX_NETWORK_TEST_CAPTURE
        self->run_start_hook_for_test(false);
#endif
        bool active = false;
        bool arm_failed = false;
        {
          std::lock_guard lock(self->mutex_);
          active = self->write_active_ && !self->closed_ &&
                   self->write_record_.lock() == record;
          if (active)
            arm_failed = !self->ensure_descriptor_locked();
        }
        if (!active)
          return;
        if (arm_failed)
        {
          record->complete(vix::Completion<void>{
              vix::Error{io_failure, "cannot arm send"}});
          return;
        }
        self->progress_send();
      })) record->complete(vix::Completion<void>{vix::Error{provider_stopped,"provider is stopped"}})
#ifdef VIX_NETWORK_TEST_CAPTURE
      ; },std::move(capture));
#else
      ; });
#endif
  }
  vix::network::Operation<TcpConnection> TcpListenerState::accept(OperationOptions options)
  {
    auto self = shared_from_this();
    return OperationFactory<TcpConnection>::make(provider_, [self, options](auto record) mutable
                                                 {
      if (self->provider_->cooperative() && !self->provider_->on_owner_thread())
      { record->complete(vix::Completion<TcpConnection>{vix::Error{operation_in_progress, "cooperative listener is thread-affine"}}); return; }
      bool closed = false;
      bool arm_failed = false;
      std::uint64_t generation{};
      NativeSocket fd{invalid_socket};
      {
        std::lock_guard lock(self->mutex_);
        closed = self->closed_;
        if (!closed)
        {
          if (self->accept_active_)
            std::terminate();
          self->accept_active_ = true;
          self->accept_result_published_ = false;
          self->accept_record_ = record;
          generation = ++self->accept_generation_;
          fd = self->fd_;
          record->set_terminal_cleanup([self] { self->release_accept(); });
        }
      }
      if (closed)
      {
        record->complete(vix::Completion<TcpConnection>{vix::Error{peer_closed, "listener is closed"}});
        return;
      }
      // register_descriptor may rendezvous with the provider thread. That
      // thread can concurrently progress this listener and needs mutex_.
      auto weak = self->weak_from_this();
      const auto descriptor = self->provider_->register_descriptor(
          fd, ReadinessHandler{[weak, generation](std::uint32_t)
                               { if (auto listener = weak.lock()) { listener->progress_accept(generation); return true; } return false; }},
          {});
      bool retire_descriptor = false;
      {
        std::lock_guard lock(self->mutex_);
        if (generation != self->accept_generation_ || !self->accept_active_ ||
            self->accept_result_published_ || self->closed_)
          retire_descriptor = true;
        else
        {
          self->descriptor_ = descriptor;
          arm_failed = !descriptor;
          if (!arm_failed)
            record->bind_descriptor_direction(descriptor, true);
        }
      }
      if (retire_descriptor)
      {
        if (descriptor) self->provider_->retire(descriptor);
        return;
      }
      if (arm_failed)
      {
        record->complete(vix::Completion<TcpConnection>{vix::Error{io_failure, "cannot arm accept"}});
        return;
      }
      record->observe_cancellation(options.cancellation);
      if (options.deadline)
        record->observe_deadline(*options.deadline);
      if (!self->provider_->post([self, generation] { self->progress_accept(generation); }))
        record->complete(vix::Completion<TcpConnection>{vix::Error{provider_stopped, "provider is stopped"}});
    });
  }
}

namespace vix::network
{
  struct detail_native_endpoint
  {
    static detail::NativeAddress make(const Endpoint &endpoint) noexcept
    {
      return detail::make_native_address(endpoint.address_.family_, endpoint.address_.bytes_,
                                         endpoint.address_.scope_id_, endpoint.port_);
    }
  };
}

namespace vix::network
{
  namespace
  {
    void publish_connect_result(const std::shared_ptr<detail::OperationRecord<TcpConnection>> &record, detail::NativeSocket socket)
    {
      int error{};
      if (detail::connection_error(socket, error) != 0)
      {
        record->publish_native_for_test(vix::Completion<TcpConnection>{detail::connect_error(detail::last_socket_error(), "getsockopt")});
        return;
      }
      if (error != 0)
      {
        record->publish_native_for_test(vix::Completion<TcpConnection>{detail::connect_error(error, "connect")});
        return;
      }
      record->publish_native_success_with([](detail::NativeSocket connected_socket, detail::ProviderResourceLease lease)
                                          { return detail::make_tcp_connection(connected_socket, std::move(lease)); });
    }
  }
  vix::Result<Provider> Provider::create()
  {
    auto created = detail::ProviderCore::create();
    if (!created)
      return created.error();
    return Provider{std::static_pointer_cast<void>(created.take())};
  }
  vix::Result<Provider> Provider::create_cooperative()
  {
    auto created = detail::ProviderCore::create(true);
    if (!created)
      return created.error();
    return Provider{std::static_pointer_cast<void>(created.take())};
  }
  Provider::~Provider()
  {
    if (core_)
    {
      auto core = std::static_pointer_cast<detail::ProviderCore>(core_);
      if ((core->cooperative() && !core->on_owner_thread()) || core->has_dependencies())
        std::terminate();
    }
  }
  vix::Result<void> Provider::shutdown()
  {
    if (!core_)
      return vix::Error{provider_stopped, "provider has no lifecycle authority"};
    return std::static_pointer_cast<detail::ProviderCore>(core_)->shutdown();
  }
  vix::Result<std::size_t> Provider::poll()
  {
    if (!core_)
      return vix::Error{provider_stopped, "provider has no lifecycle authority"};
    return std::static_pointer_cast<detail::ProviderCore>(core_)->poll();
  }
  vix::Result<std::size_t> detail::RunnerAccess::run_one(Provider &provider)
  {
    if (!provider.core_)
      return vix::Error{provider_stopped, "provider has no lifecycle authority"};
    return std::static_pointer_cast<ProviderCore>(provider.core_)->run_one();
  }
  detail::RunnerAccess::Admission
  detail::RunnerAccess::admission(Provider &provider) noexcept
  {
    if (!provider.core_)
      return Admission::stopped;
    auto core = std::static_pointer_cast<ProviderCore>(provider.core_);
    if (!core->running())
      return Admission::stopped;
#if defined(__wasi__)
    if (core->cooperative())
      return Admission::unsupported;
#endif
    return core->may_run_here() ? Admission::ready : Admission::reentrant;
  }
  bool detail::RunnerAccess::cooperative(Provider &provider) noexcept
  {
    return provider.core_ &&
           std::static_pointer_cast<ProviderCore>(provider.core_)->cooperative();
  }
  Operation<TcpConnection> Provider::connect(const Endpoint &endpoint, OperationOptions options)
  {
    auto core = std::static_pointer_cast<detail::ProviderCore>(core_);
    return detail::OperationFactory<TcpConnection>::make(core, [core, endpoint, options](auto record) mutable
                                                         {
      if (core && core->cooperative() && !core->on_owner_thread())
      { record->complete(vix::Completion<TcpConnection>{vix::Error{operation_in_progress, "cooperative provider is thread-affine"}}); return; }
      if (!core || !core->running()) { record->complete(vix::Completion<TcpConnection>{vix::Error{provider_stopped,"provider is stopped"}}); return; }
      if (!endpoint.port()) { record->complete(vix::Completion<TcpConnection>{vix::Error{invalid_port,"destination port must not be zero"}}); return; }
      record->observe_cancellation(options.cancellation);
      if (options.deadline) record->observe_deadline(*options.deadline);
      auto weak=record->weak_from_this();
      if (!core->post([weak,core,endpoint]
      {
        auto pending=weak.lock();
        if (!pending) return;
        const auto phase=pending->phase();
        if (phase!=detail::OperationRecord<TcpConnection>::Phase::suspending && phase!=detail::OperationRecord<TcpConnection>::Phase::suspended) return;
        const auto address=detail_native_endpoint::make(endpoint);
        auto created=detail::create_tcp_socket(endpoint.address().family());
        if (!created) { pending->publish_native_for_test(vix::Completion<TcpConnection>{created.error()}); return; }
        const auto socket=created.take();
        if (!pending->adopt_native_for_connect(socket)) { (void)detail::close_native_socket(socket); std::terminate(); }
        if (detail::connect_socket(socket,address)==0)
        {
          pending->publish_native_success_with([](detail::NativeSocket connected_socket, detail::ProviderResourceLease lease)
          { return detail::make_tcp_connection(connected_socket,std::move(lease)); });
          return;
        }
        const int error=detail::last_socket_error();
        if (!detail::socket_error_connect_pending(error)) { pending->publish_native_for_test(vix::Completion<TcpConnection>{detail::connect_error(error,"connect")}); return; }
        const auto token=core->register_descriptor(socket,{},[weak,socket](std::uint32_t)
        { if(auto locked_record=weak.lock()) publish_connect_result(locked_record,socket); return false; });
        if (!token) { pending->publish_native_for_test(vix::Completion<TcpConnection>{vix::Error{io_failure,"cannot register connect socket"}}); return; }
        pending->bind_descriptor_direction(token,false);
      })) record->complete(vix::Completion<TcpConnection>{vix::Error{provider_stopped,"provider is stopped"}}); });
  }
  vix::Result<TcpListener> Provider::listen(const Endpoint &endpoint, ListenOptions options)
  {
    auto core = std::static_pointer_cast<detail::ProviderCore>(core_);
    if (!core || !core->running())
      return vix::Error{provider_stopped, "provider is stopped"};
    if (core->cooperative() && !core->on_owner_thread())
      return vix::Error{operation_in_progress, "cooperative provider is thread-affine"};
    if (!options.backlog)
      return vix::Error{invalid_port, "listen backlog must not be zero"};
    if (options.backlog > static_cast<std::uint32_t>(std::numeric_limits<int>::max()))
      return vix::Error{io_failure, "listen backlog exceeds native range"};
    const auto address = detail_native_endpoint::make(endpoint);
    auto created = detail::create_tcp_socket(endpoint.address().family());
    if (!created)
      return created.error();
    const auto socket = created.take();
    if (detail::configure_listener_socket(socket) != 0)
    {
      const int error = detail::last_socket_error();
      (void)detail::close_native_socket(socket);
      return vix::Error{detail::connect_error(error, "configure listener").identity(),
          "configure listener failed: " +
          std::error_code(error, std::system_category()).message()};
    }
    if (detail::bind_socket(socket, address) != 0)
    {
      const int error = detail::last_socket_error();
      (void)detail::close_native_socket(socket);
      const auto identity = detail::socket_error_address_in_use(error)
          ? address_in_use : detail::connect_error(error, "bind").identity();
      return vix::Error{identity, "bind " + endpoint.address().display() + ":" +
          std::to_string(endpoint.port()) + " failed: " +
          std::error_code(error, std::system_category()).message() +
          " (OS error " + std::to_string(error) + ")"};
    }
    if (detail::listen_socket(socket, static_cast<int>(options.backlog)) != 0)
    {
      const int error = detail::last_socket_error();
      (void)detail::close_native_socket(socket);
      return vix::Error{detail::connect_error(error, "listen").identity(),
          "listen " + endpoint.address().display() + ":" +
          std::to_string(endpoint.port()) + " failed: " +
          std::error_code(error, std::system_category()).message() +
          " (OS error " + std::to_string(error) + ")"};
    }
    auto local = detail::local_socket_address(socket);
    if (!local)
    {
      (void)detail::close_native_socket(socket);
      return local.error();
    }
    auto local_endpoint = detail::endpoint_from_native_address(local.value());
    if (!local_endpoint)
    {
      (void)detail::close_native_socket(socket);
      return local_endpoint.error();
    }
    return TcpListener{std::make_shared<detail::TcpListenerState>(socket, local_endpoint.take(), std::move(core))};
  }
  TcpConnection::TcpConnection(std::shared_ptr<detail::TcpConnectionState> state) noexcept : state_(std::move(state)) {}
  TcpConnection::TcpConnection(TcpConnection &&) noexcept = default;
  TcpConnection::~TcpConnection() = default;
  vix::Result<void> TcpConnection::close()
  {
    if (!state_)
      return vix::Result<void>::success();
    return state_->close();
  }
  vix::Result<void> TcpConnection::shutdown_write()
  {
    if (!state_)
      return vix::Error{peer_closed,"connection is closed"};
    return state_->shutdown_write();
  }
  Operation<std::size_t> TcpConnection::receive(std::span<std::byte> buffer, OperationOptions options)
  {
    if (!state_)
      std::terminate();
    return state_->receive(buffer, std::move(options));
  }
  Operation<void> TcpConnection::send(std::span<const std::byte> buffer, OperationOptions options)
  {
    if (!state_)
      std::terminate();
    return state_->send(buffer, std::move(options));
  }
  TcpListener::TcpListener(std::shared_ptr<detail::TcpListenerState> state) noexcept : state_(std::move(state)) {}
  TcpListener::TcpListener(TcpListener &&) noexcept = default;
  TcpListener::~TcpListener() = default;
  Operation<TcpConnection> TcpListener::accept(OperationOptions options)
  {
    if (!state_)
      std::terminate();
    return state_->accept(std::move(options));
  }
  vix::Result<Endpoint> TcpListener::local_endpoint() const
  {
    if (!state_)
      return vix::Error{peer_closed, "listener is closed"};
    return state_->local_endpoint();
  }
  vix::Result<void> TcpListener::close()
  {
    if (!state_)
      return vix::Result<void>::success();
    return state_->close();
  }
}

namespace vix::network::detail
{
  TcpConnection make_tcp_connection(NativeSocket fd, ProviderResourceLease lease)
  {
    return NetworkAccess::from_handoff(fd, std::move(lease));
  }
  TcpConnection NetworkAccess::adopt_tcp_for_test(Provider &provider, int fd)
  {
    return TcpConnection{std::make_shared<TcpConnectionState>(
        fd, std::static_pointer_cast<ProviderCore>(provider.core_))};
  }
  std::shared_ptr<ProviderCore> NetworkAccess::core_for_test(const Provider &provider) { return std::static_pointer_cast<ProviderCore>(provider.core_); }
  std::shared_ptr<ProviderCore> NetworkAccess::core_for_http(const Provider &provider) { return std::static_pointer_cast<ProviderCore>(provider.core_); }
  std::shared_ptr<ProviderCore> NetworkAccess::provider_for_tcp_connection(const TcpConnection &connection) noexcept
  { return connection.state_ ? connection.state_->provider_ : nullptr; }
  int NetworkAccess::native_fd_for_test(const TcpConnection &connection) noexcept { return connection.state_ ? connection.state_->native_fd_for_test() : -1; }
  void NetworkAccess::hold_transport_progression_for_test(const TcpConnection &connection, bool hold) noexcept
  {
    if (connection.state_)
      connection.state_->hold_progression_for_test(hold);
  }
  void NetworkAccess::fail_descriptor_arm_for_test(const TcpConnection &connection, bool fail) noexcept
  {
    if (connection.state_)
      connection.state_->fail_descriptor_arm_for_test(fail);
  }
  bool NetworkAccess::post_read_progression_for_test(const TcpConnection &connection)
  {
    return connection.state_ && connection.state_->post_read_progression_for_test();
  }
  bool NetworkAccess::post_write_progression_for_test(const TcpConnection &connection)
  {
    return connection.state_ && connection.state_->post_write_progression_for_test();
  }
  void NetworkAccess::publish_receive_for_test(const TcpConnection &connection, vix::Completion<std::size_t> completion)
  {
    if (connection.state_)
      connection.state_->publish_receive_for_test(std::move(completion));
  }
  void NetworkAccess::publish_send_for_test(const TcpConnection &connection, vix::Completion<void> completion)
  {
    if (connection.state_)
      connection.state_->publish_send_for_test(std::move(completion));
  }
  #ifdef VIX_NETWORK_TEST_CAPTURE
  void NetworkAccess::limit_send_chunk_for_test(const TcpConnection &connection,
                                                std::size_t limit) noexcept
  {
    if (connection.state_)
      connection.state_->limit_send_chunk_for_test(limit);
  }
  void NetworkAccess::limit_receive_chunk_for_test(const TcpConnection &connection,
                                                   std::size_t limit) noexcept
  {
    if (connection.state_)
      connection.state_->limit_receive_chunk_for_test(limit);
  }
  void NetworkAccess::capture_next_receive_record_for_test(const TcpConnection &connection, std::shared_ptr<OperationRecord<std::size_t>> &record)
  {
    read_capture_connection_for_test = connection.state_.get();
    read_capture_for_test = [&record](std::shared_ptr<OperationRecord<std::size_t>> captured)
    { record = std::move(captured); };
  }
  void NetworkAccess::capture_next_send_record_for_test(const TcpConnection &connection, std::shared_ptr<OperationRecord<void>> &record)
  {
    write_capture_connection_for_test = connection.state_.get();
    write_capture_for_test = [&record](std::shared_ptr<OperationRecord<void>> captured)
    { record = std::move(captured); };
  }
  #endif
  NetworkAccess::TransportCountersForTest NetworkAccess::transport_counters_for_test(const TcpConnection &connection)
  {
    return connection.state_ ? connection.state_->transport_counters_for_test() : TransportCountersForTest{};
  }
  NetworkAccess::TransportCountersForTest NetworkAccess::transport_counters_for_test(const TcpTransportLease &lease)
  {
    return lease.state_ ? lease.state_->transport_counters_for_test() : TransportCountersForTest{};
  }
  std::shared_ptr<ProviderCore> NetworkAccess::provider_for_tls_lease(const TcpTransportLease &lease) noexcept
  {
    return lease.state_ && lease.owner_ == TcpTransportOwner::tls
               ? lease.state_->provider_
               : std::shared_ptr<ProviderCore>{};
  }
  std::shared_ptr<ProviderCore> NetworkAccess::provider_for_http_lease(const TcpTransportLease &lease) noexcept
  {
    return lease.state_ && lease.owner_ == TcpTransportOwner::http
               ? lease.state_->provider_
               : std::shared_ptr<ProviderCore>{};
  }
  TcpConnection NetworkAccess::from_handoff(NativeSocket fd, ProviderResourceLease lease)
  {
    return TcpConnection{std::make_shared<TcpConnectionState>(fd, std::move(lease))};
  }
  TcpTransportLease::TcpTransportLease(std::shared_ptr<TcpConnectionState> state,
                                       TcpTransportOwner owner) noexcept
      : state_(std::move(state)), owner_(owner)
  {
  }
  TcpTransportLease::TcpTransportLease(TcpTransportLease &&other) noexcept
      : state_(std::move(other.state_)),
        owner_(std::exchange(other.owner_, TcpTransportOwner::none))
  {
  }
  TcpTransportLease::~TcpTransportLease()
  {
    if (state_)
      state_->close_from_transport_lease(owner_);
    owner_ = TcpTransportOwner::none;
  }
  vix::network::Operation<std::size_t> TcpTransportLease::receive(
      std::span<std::byte> buffer, OperationOptions options)
  {
    if (!state_)
      std::terminate();
    return state_->receive(buffer, std::move(options), owner_);
  }
  vix::network::Operation<void> TcpTransportLease::send(
      std::span<const std::byte> buffer, OperationOptions options)
  {
    if (!state_)
      std::terminate();
    return state_->send(buffer, std::move(options), owner_);
  }
  vix::Result<void> TcpTransportLease::shutdown_write() noexcept
  {
    if (!state_)
      return vix::Error{peer_closed, "transport lease is empty"};
    return state_->shutdown_write(owner_);
  }
  void TcpTransportLease::close() noexcept
  {
    auto state = std::exchange(state_, std::shared_ptr<TcpConnectionState>{});
    if (!state)
      return;
    auto provider = state->provider_;
    if (provider->cooperative() || provider->on_owner_thread())
    {
      state->close_from_transport_lease(owner_);
      owner_ = TcpTransportOwner::none;
      return;
    }
    // A protocol parent may finish on a Network continuation worker. Queue
    // descriptor retirement to the provider reactor instead of synchronously
    // rendezvousing with the reactor from that worker.
    const auto owner = std::exchange(owner_, TcpTransportOwner::none);
    if (!provider->post([state = std::move(state), owner]
                        { state->close_from_transport_lease(owner); }))
      std::terminate(); // A live transport resource prevents provider shutdown.
  }
  vix::Result<TcpTransportLease> NetworkAccess::claim_tcp_for_tls(TcpConnection &&connection)
  {
    return claim_tcp_for_owner(std::move(connection), TcpTransportOwner::tls);
  }
  vix::Result<TcpTransportLease> NetworkAccess::claim_tcp_for_http(TcpConnection &&connection)
  {
    return claim_tcp_for_owner(std::move(connection), TcpTransportOwner::http);
  }
  vix::Result<TcpTransportLease> NetworkAccess::claim_tcp_for_owner(
      TcpConnection &&connection, TcpTransportOwner owner)
  {
    if (!connection.state_)
      return vix::Error{peer_closed, "connection is closed"};
    auto state = connection.state_;
    auto claimed = state->claim_transport_ownership(owner);
    if (!claimed)
      return claimed.error();
    TcpTransportLease lease{std::move(state), owner};
    connection.state_.reset();
    return vix::Result<TcpTransportLease>{std::move(lease)};
  }
#ifdef VIX_NETWORK_TEST_CAPTURE
  TcpConnection NetworkAccess::alias_tcp_for_test(const TcpConnection &connection)
  {
    if (!connection.state_)
      std::terminate();
    return TcpConnection{connection.state_};
  }
  void NetworkAccess::set_before_native_receive_hook_for_test(
      const TcpConnection &connection, void (*hook)(void *) noexcept, void *context) noexcept
  {
    if (connection.state_)
      connection.state_->set_before_native_receive_hook_for_test(hook, context);
  }
  void NetworkAccess::set_before_start_enqueue_hook_for_test(
      const TcpConnection &connection, void (*hook)(void *) noexcept, void *context) noexcept
  {
    if (connection.state_)
      connection.state_->set_before_start_enqueue_hook_for_test(hook, context);
  }
  void NetworkAccess::set_before_start_execute_hook_for_test(
      const TcpConnection &connection, void (*hook)(void *) noexcept, void *context) noexcept
  {
    if (connection.state_)
      connection.state_->set_before_start_execute_hook_for_test(hook, context);
  }
#endif
}
