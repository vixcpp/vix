#include <vix/http/Http.hpp>

#include "HttpApiInternal.hpp"
#include "PersistentSessionInternal.hpp"

#include <vix/MonotonicClock.hpp>
#include <vix/network/Errors.hpp>

#include <algorithm>
#include <array>
#include <cctype>
#include <coroutine>
#include <exception>
#include <mutex>
#include <utility>

namespace vix::http::detail
{
  class PersistentSessionState final
  {
  public:
    enum class Phase { ready, receiving, response_ready, sending, closed };

    PersistentSessionState(std::shared_ptr<vix::network::detail::ProviderCore> owner,
                           std::unique_ptr<PersistentTransport> connection,
                           vix::http::Limits configured)
        : provider(std::move(owner)), transport(std::move(connection)),
          limits(configured), parser(parser_limits(configured)) {}

    std::shared_ptr<vix::network::detail::ProviderCore> provider;
    std::unique_ptr<PersistentTransport> transport;
    vix::http::Limits limits;
    Http1Parser parser;
    std::mutex mutex;
    Phase phase{Phase::ready};
    bool request_closes{};
    std::string request_method;
  };

  PersistentServerSession PersistentSessionAccess::make(
      std::shared_ptr<vix::network::detail::ProviderCore> provider,
      std::unique_ptr<PersistentTransport> transport, vix::http::Limits limits)
  {
    return PersistentServerSession{std::make_shared<PersistentSessionState>(
        std::move(provider), std::move(transport), limits)};
  }

  namespace
  {
    constexpr auto operation_lifetime = vix::Duration::seconds(30);
    constexpr std::size_t maximum_body = 65536;

    struct Detached
    {
      struct promise_type
      {
        Detached get_return_object() const noexcept { return {}; }
        std::suspend_never initial_suspend() const noexcept { return {}; }
        std::suspend_never final_suspend() const noexcept { return {}; }
        void return_void() const noexcept {}
        void unhandled_exception() const noexcept { std::terminate(); }
      };
    };

    struct ProviderHandoff
    {
      std::shared_ptr<vix::network::detail::ProviderCore> provider;
      bool queued{true};
      bool await_ready() const noexcept { return false; }
      bool await_suspend(std::coroutine_handle<> continuation)
      {
        const bool posted = provider && provider->post([continuation]
            { continuation.resume(); });
        if (posted)
          return true;
        queued = false;
        return false;
      }
      bool await_resume() const noexcept { return queued; }
    };

    void retire(const std::shared_ptr<PersistentSessionState> &state) noexcept
    {
      {
        std::lock_guard lock(state->mutex);
        if (state->phase == PersistentSessionState::Phase::closed) return;
        state->phase = PersistentSessionState::Phase::closed;
      }
      state->transport->close();
    }

    bool connection_token(const std::vector<HeaderField> &headers,
                          std::string_view requested)
    {
      for (const auto &header : headers)
      {
        if (header.name.size() != 10 ||
            !std::equal(header.name.begin(), header.name.end(), "connection",
                        [](char a, char b)
                        { return std::tolower(static_cast<unsigned char>(a)) == b; }))
          continue;
        std::string_view value{header.value};
        while (!value.empty())
        {
          const auto comma = value.find(',');
          auto token = value.substr(0, comma);
          while (!token.empty() && (token.front() == ' ' || token.front() == '\t'))
            token.remove_prefix(1);
          while (!token.empty() && (token.back() == ' ' || token.back() == '\t'))
            token.remove_suffix(1);
          if (token.size() == requested.size() &&
              std::equal(token.begin(), token.end(), requested.begin(),
                         [](char a, char b)
                         { return std::tolower(static_cast<unsigned char>(a)) == b; }))
            return true;
          if (comma == std::string_view::npos) break;
          value.remove_prefix(comma + 1);
        }
      }
      return false;
    }

    struct RequestState
    {
      RequestState(std::shared_ptr<PersistentSessionState> owner,
                   vix::network::OperationOptions opts,
                   std::optional<vix::Deadline> idle)
          : session(std::move(owner)), options(std::move(opts)),
            idle_deadline(std::move(idle)) {}
      std::shared_ptr<PersistentSessionState> session;
      vix::network::OperationOptions options;
      std::optional<vix::Deadline> idle_deadline;
      std::array<std::byte, 4096> input{};
      std::array<std::byte, 4096> body_chunk{};
      std::vector<std::byte> body;
      bool message_started{};
    };

    Detached drive_request(
        std::shared_ptr<RequestState> state,
        std::shared_ptr<vix::network::detail::OperationRecord<Request>> parent)
    {
      auto session = state->session;
      {
        std::lock_guard lock(session->mutex);
        if (session->phase != PersistentSessionState::Phase::ready)
        {
          parent->complete(vix::Completion<Request>{vix::Error{
              invalid_session_state, "persistent session is not ready for a request"}});
          co_return;
        }
        session->phase = PersistentSessionState::Phase::receiving;
        state->message_started = session->parser.buffered_bytes() != 0;
      }
      try
      {
        for (;;)
        {
          const auto limit = std::min(session->limits.request_body_bytes, maximum_body);
          const auto capacity = std::min(state->body_chunk.size(), limit -
              std::min(state->body.size(), limit));
          auto step = session->parser.next(
              MessageKind::request, {},
              std::span<std::byte>{state->body_chunk}.first(capacity), false);
          if (step.status == ParseStatus::headers_complete)
          {
            state->message_started = true;
            if (session->parser.head().version != "HTTP/1.1")
            {
              retire(session);
              parent->complete(vix::Completion<Request>{vix::Error{
                  unsupported_message, "persistent sessions require HTTP/1.1"}});
              co_return;
            }
            if (session->parser.head().body_mode == BodyMode::fixed_length &&
                session->parser.head().content_length > limit)
            {
              retire(session);
              parent->complete(vix::Completion<Request>{vix::Error{
                  message_too_large, "request body exceeds configured limit"}});
              co_return;
            }
            continue;
          }
          if (step.status == ParseStatus::body_data)
          {
            if (step.body_bytes == 0)
            {
              retire(session);
              parent->complete(vix::Completion<Request>{vix::Error{
                  message_too_large, "request body exceeds configured limit"}});
              co_return;
            }
            state->body.insert(state->body.end(), state->body_chunk.begin(),
                               state->body_chunk.begin() +
                                   static_cast<std::ptrdiff_t>(step.body_bytes));
            continue;
          }
          if (step.status == ParseStatus::protocol_error)
          {
            retire(session);
            parent->complete(vix::Completion<Request>{vix::Error{
                invalid_message, "malformed or ambiguous request framing"}});
            co_return;
          }
          if (step.status == ParseStatus::message_complete)
          {
            const auto &head = session->parser.head();
            if (connection_token(head.fields, "upgrade"))
            {
              retire(session);
              parent->complete(vix::Completion<Request>{vix::Error{
                  unsupported_message, "HTTP connection upgrade is unsupported"}});
              co_return;
            }
            Request request;
            request.method = head.method;
            request.target = head.target;
            request.version = head.version;
            request.headers = public_headers(head.fields);
            request.trailers = public_headers(head.trailers);
            request.body = std::move(state->body);
            {
              std::lock_guard lock(session->mutex);
              if (session->phase == PersistentSessionState::Phase::closed)
              {
                parent->complete(vix::Completion<Request>{vix::Error{
                    vix::network::peer_closed, "session closed during request"}});
                co_return;
              }
              session->request_method = request.method;
              session->request_closes = connection_token(head.fields, "close");
              session->phase = PersistentSessionState::Phase::response_ready;
            }
            parent->complete(vix::Completion<Request>{std::move(request)});
            co_return;
          }
          if (!(co_await ProviderHandoff{session->provider}))
          {
            retire(session);
            parent->complete(vix::Completion<Request>{vix::Error{
                vix::network::provider_stopped, "provider stopped during request"}});
            co_return;
          }
          auto read_options = state->options;
          if (!state->message_started)
            read_options.deadline = vix::Deadline::earliest(
                read_options.deadline, state->idle_deadline);
          auto prepared = session->transport->receive(state->input, read_options);
          if (!prepared)
          {
            retire(session);
            parent->complete(vix::Completion<Request>{prepared.error()});
            co_return;
          }
          auto received = co_await prepared.take();
          if (received.status() != vix::CompletionStatus::Success)
          {
            retire(session);
            if (received.status() == vix::CompletionStatus::Cancelled)
              parent->complete(vix::Completion<Request>::cancelled());
            else if (session->transport->clean_peer_close(received.error()))
              parent->complete(vix::Completion<Request>{vix::Error{
                  !state->message_started && session->parser.buffered_bytes() == 0
                      ? vix::network::peer_closed : invalid_message,
                  !state->message_started && session->parser.buffered_bytes() == 0
                      ? "peer closed an idle HTTP session"
                      : "peer closed during an HTTP request"}});
            else
              parent->complete(vix::Completion<Request>{received.error()});
            co_return;
          }
          const auto count = received.take();
          if (count == 0)
          {
            retire(session);
            const bool idle = !state->message_started &&
                              session->parser.buffered_bytes() == 0;
            parent->complete(vix::Completion<Request>{vix::Error{
                idle ? vix::network::peer_closed : invalid_message,
                idle ? "peer closed an idle HTTP session"
                     : "peer closed during an HTTP request"}});
            co_return;
          }
          if (session->parser.append(
                  std::span<const std::byte>{state->input.data(), count}) != count)
          {
            retire(session);
            parent->complete(vix::Completion<Request>{vix::Error{
                invalid_message, "incomplete or oversized request"}});
            co_return;
          }
          state->message_started = true;
        }
      }
      catch (...)
      {
        retire(session);
        parent->complete(vix::Completion<Request>{vix::Error{
            vix::network::resource_exhausted, "cannot process persistent request"}});
      }
    }

    struct ResponseState
    {
      ResponseState(std::shared_ptr<PersistentSessionState> owner,
                    std::vector<std::byte> data, bool keep,
                    vix::network::OperationOptions opts)
          : session(std::move(owner)), bytes(std::move(data)), keep_alive(keep),
            options(std::move(opts)) {}
      std::shared_ptr<PersistentSessionState> session;
      std::vector<std::byte> bytes;
      bool keep_alive{};
      vix::network::OperationOptions options;
    };

    Detached drive_response(
        std::shared_ptr<ResponseState> state,
        std::shared_ptr<vix::network::detail::OperationRecord<void>> parent)
    {
      auto session = state->session;
      {
        std::lock_guard lock(session->mutex);
        if (session->phase != PersistentSessionState::Phase::response_ready)
        {
          parent->complete(vix::Completion<void>{vix::Error{
              invalid_session_state, "persistent session has no request to answer"}});
          co_return;
        }
        session->phase = PersistentSessionState::Phase::sending;
      }
      try
      {
        std::size_t offset = 0;
        while (offset < state->bytes.size())
        {
          if (!(co_await ProviderHandoff{session->provider}))
          {
            retire(session);
            parent->complete(vix::Completion<void>{vix::Error{
                vix::network::provider_stopped, "provider stopped during response"}});
            co_return;
          }
          const auto count = std::min<std::size_t>(16384, state->bytes.size() - offset);
          auto prepared = session->transport->send(
              std::span<const std::byte>{state->bytes}.subspan(offset, count),
              state->options);
          if (!prepared)
          {
            retire(session);
            parent->complete(vix::Completion<void>{prepared.error()});
            co_return;
          }
          auto sent = co_await prepared.take();
          if (sent.status() != vix::CompletionStatus::Success)
          {
            retire(session);
            if (sent.status() == vix::CompletionStatus::Cancelled)
              parent->complete(vix::Completion<void>::cancelled());
            else
              parent->complete(vix::Completion<void>{sent.error()});
            co_return;
          }
          offset += count;
        }
        if (state->keep_alive)
        {
          bool reset;
          {
            std::lock_guard lock(session->mutex);
            reset = session->phase == PersistentSessionState::Phase::sending &&
                    session->parser.reset_message();
            if (reset) session->phase = PersistentSessionState::Phase::ready;
          }
          if (!reset)
          {
            retire(session);
            parent->complete(vix::Completion<void>{vix::Error{
                invalid_session_state, "cannot reset persistent parser"}});
            co_return;
          }
          parent->complete(vix::Completion<void>::success());
          co_return;
        }
        if (!(co_await ProviderHandoff{session->provider}))
        {
          retire(session);
          parent->complete(vix::Completion<void>{vix::Error{
              vix::network::provider_stopped, "provider stopped before close"}});
          co_return;
        }
        auto finish = session->transport->finish(state->options);
        if (finish)
        {
          auto finished = co_await std::move(*finish);
          if (finished.status() != vix::CompletionStatus::Success)
          {
            retire(session);
            if (finished.status() == vix::CompletionStatus::Cancelled)
              parent->complete(vix::Completion<void>::cancelled());
            else
              parent->complete(vix::Completion<void>{finished.error()});
            co_return;
          }
        }
        retire(session);
        if (!(co_await ProviderHandoff{session->provider}))
        {
          parent->complete(vix::Completion<void>{vix::Error{
              vix::network::provider_stopped,
              "provider stopped while retiring persistent session"}});
          co_return;
        }
        parent->complete(vix::Completion<void>::success());
      }
      catch (...)
      {
        retire(session);
        parent->complete(vix::Completion<void>{vix::Error{
            vix::network::resource_exhausted, "cannot send persistent response"}});
      }
    }
  }
}

namespace vix::http
{
  PersistentServerSession::PersistentServerSession(
      std::shared_ptr<detail::PersistentSessionState> state) noexcept
      : state_(std::move(state)) {}
  PersistentServerSession::PersistentServerSession(PersistentServerSession &&) noexcept = default;
  PersistentServerSession &PersistentServerSession::operator=(PersistentServerSession &&) noexcept = default;
  PersistentServerSession::~PersistentServerSession() { close(); }

  void PersistentServerSession::close() noexcept
  {
    if (state_) detail::retire(state_);
  }

  bool PersistentServerSession::ready_for_request() const noexcept
  {
    if (!state_) return false;
    std::lock_guard lock(state_->mutex);
    return state_->phase == detail::PersistentSessionState::Phase::ready;
  }

  vix::Result<vix::network::Operation<Request>>
  PersistentServerSession::receive_request(
      vix::network::OperationOptions options,
      std::optional<vix::Deadline> idle_deadline)
  {
    if (!state_)
      return vix::Error{invalid_session_state, "persistent session is empty"};
    options.deadline = vix::Deadline::earliest(
        options.deadline,
        vix::Deadline::try_after(vix::MonotonicClock::now(), detail::operation_lifetime));
    try
    {
      auto request = std::make_shared<detail::RequestState>(
          state_, options, std::move(idle_deadline));
      return vix::network::detail::OperationFactory<Request>::make(
          state_->provider, [request](auto parent)
          { (void)detail::drive_request(request, parent); });
    }
    catch (...)
    {
      return vix::Error{vix::network::resource_exhausted,
                        "cannot allocate persistent request operation"};
    }
  }

  vix::Result<vix::network::Operation<void>>
  PersistentServerSession::send_response(const Response &response,
                                         vix::network::OperationOptions options,
                                         bool close_after_response)
  {
    if (!state_)
      return vix::Error{invalid_session_state, "persistent session is empty"};
    options.deadline = vix::Deadline::earliest(
        options.deadline,
        vix::Deadline::try_after(vix::MonotonicClock::now(), detail::operation_lifetime));
    bool keep_alive;
    bool response_to_head;
    {
      std::lock_guard lock(state_->mutex);
      if (state_->phase != detail::PersistentSessionState::Phase::response_ready)
        return vix::Error{invalid_session_state,
                          "persistent response requires a received request"};
      if (state_->request_method == "CONNECT" &&
          response.status_code >= 200 && response.status_code < 300)
        return vix::Error{unsupported_message, "CONNECT tunneling is unsupported"};
      keep_alive = !state_->request_closes && !close_after_response;
      response_to_head = state_->request_method == "HEAD";
    }
    auto bytes = detail::snapshot_response(
        response, state_->limits, response_to_head, keep_alive);
    if (!bytes) return bytes.error();
    try
    {
      auto state = std::make_shared<detail::ResponseState>(
          state_, bytes.take(), keep_alive, std::move(options));
      return vix::network::detail::OperationFactory<void>::make(
          state_->provider, [state](auto parent)
          { (void)detail::drive_response(state, parent); });
    }
    catch (...)
    {
      return vix::Error{vix::network::resource_exhausted,
                        "cannot allocate persistent response operation"};
    }
  }
}
