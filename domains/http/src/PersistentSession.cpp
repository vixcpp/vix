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
    enum class Phase {
      ready, receiving, body_ready, body_reading, response_ready,
      sending, stream_writing, stream_ready, stream_finishing, closed
    };

    PersistentSessionState(std::shared_ptr<vix::network::detail::ProviderCore> owner,
                           std::unique_ptr<PersistentTransport> connection,
                           vix::http::Limits configured)
        : provider(std::move(owner)), transport(std::move(connection)),
          limits(configured), parser([&]
          {
            auto parsed = parser_limits(configured);
            parsed.decoded_message_bytes = configured.total_decoded_message_bytes;
            parsed.serialized_message_bytes = configured.serialized_message_bytes;
            return parsed;
          }()) {}

    std::shared_ptr<vix::network::detail::ProviderCore> provider;
    std::unique_ptr<PersistentTransport> transport;
    vix::http::Limits limits;
    Http1Parser parser;
    std::mutex mutex;
    Phase phase{Phase::ready};
    bool request_closes{};
    std::string request_method;
    std::size_t stream_received{};
    std::uint64_t stream_sent{};
    std::optional<std::uint64_t> stream_length;
    bool stream_chunked{};
    bool stream_keep_alive{};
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

    bool header_named(const std::vector<HeaderField> &headers,
                      std::string_view name)
    {
      return std::any_of(headers.begin(), headers.end(), [name](const auto &header)
      {
        return header.name.size() == name.size() &&
            std::equal(header.name.begin(), header.name.end(), name.begin(),
                       [](char a, char b)
                       { return std::tolower(static_cast<unsigned char>(a)) == b; });
      });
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
            if (header_named(session->parser.head().fields, "expect"))
            {
              retire(session);
              parent->complete(vix::Completion<Request>{vix::Error{
                  unsupported_message, "request expectations are unsupported"}});
              co_return;
            }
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
            const bool authenticated_close =
                received.status() != vix::CompletionStatus::Cancelled &&
                session->transport->clean_peer_close(received.error());
            if (authenticated_close)
            {
              auto closing = session->transport->finish_peer_close(read_options);
              if (closing)
              {
                auto finished = co_await std::move(*closing);
                if (finished.status() != vix::CompletionStatus::Success)
                {
                  retire(session);
                  if (finished.status() == vix::CompletionStatus::Cancelled)
                    parent->complete(vix::Completion<Request>::cancelled());
                  else parent->complete(vix::Completion<Request>{finished.error()});
                  co_return;
                }
              }
            }
            retire(session);
            if (received.status() == vix::CompletionStatus::Cancelled)
              parent->complete(vix::Completion<Request>::cancelled());
            else if (authenticated_close)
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

    vix::Error parser_failure(ParseError reason)
    {
      if (reason == ParseError::message_too_large ||
          reason == ParseError::line_too_large ||
          reason == ParseError::headers_too_large ||
          reason == ParseError::too_many_headers)
        return vix::Error{message_too_large, "request exceeds configured limits"};
      return vix::Error{invalid_message, "malformed or ambiguous request framing"};
    }

    struct HeadState
    {
      HeadState(std::shared_ptr<PersistentSessionState> owner,
                vix::network::OperationOptions opts,
                std::optional<vix::Deadline> idle)
          : session(std::move(owner)), options(std::move(opts)),
            idle_deadline(std::move(idle)) {}
      std::shared_ptr<PersistentSessionState> session;
      vix::network::OperationOptions options;
      std::optional<vix::Deadline> idle_deadline;
      std::array<std::byte, 4096> input{};
      bool started{};
    };

    Detached drive_head(
        std::shared_ptr<HeadState> state,
        std::shared_ptr<vix::network::detail::OperationRecord<StreamRequestHead>> parent)
    {
      auto session = state->session;
      {
        std::lock_guard lock(session->mutex);
        if (session->phase != PersistentSessionState::Phase::ready)
        {
          parent->complete(vix::Completion<StreamRequestHead>{vix::Error{
              invalid_session_state, "session is not ready for a request head"}});
          co_return;
        }
        session->phase = PersistentSessionState::Phase::receiving;
        state->started = session->parser.buffered_bytes() != 0;
      }
      try
      {
        for (;;)
        {
          const auto step = session->parser.next(MessageKind::request, {}, {}, false);
          if (step.status == ParseStatus::headers_complete)
          {
            const auto &head = session->parser.head();
            if (head.version != "HTTP/1.1" ||
                header_named(head.fields, "expect") ||
                connection_token(head.fields, "upgrade") ||
                (head.body_mode == BodyMode::fixed_length &&
                 head.content_length > session->limits.request_body_bytes))
            {
              retire(session);
              parent->complete(vix::Completion<StreamRequestHead>{vix::Error{
                  head.version != "HTTP/1.1" ||
                      header_named(head.fields, "expect") ||
                      connection_token(head.fields, "upgrade")
                      ? unsupported_message : message_too_large,
                  "unsupported or oversized streaming request"}});
              co_return;
            }
            StreamRequestHead result;
            result.method = head.method;
            result.target = head.target;
            result.version = head.version;
            result.headers = public_headers(head.fields);
            result.chunked = head.body_mode == BodyMode::chunked;
            if (head.body_mode == BodyMode::fixed_length ||
                head.body_mode == BodyMode::none)
              result.content_length = head.content_length;
            {
              std::lock_guard lock(session->mutex);
              if (session->phase == PersistentSessionState::Phase::closed)
              {
                parent->complete(vix::Completion<StreamRequestHead>{vix::Error{
                    vix::network::peer_closed, "session closed during request head"}});
                co_return;
              }
              session->request_method = result.method;
              session->request_closes = connection_token(head.fields, "close");
              session->stream_received = 0;
              session->phase = PersistentSessionState::Phase::body_ready;
            }
            parent->complete(vix::Completion<StreamRequestHead>{std::move(result)});
            co_return;
          }
          if (step.status == ParseStatus::protocol_error)
          {
            retire(session);
            parent->complete(vix::Completion<StreamRequestHead>{
                parser_failure(step.error)});
            co_return;
          }
          if (step.status != ParseStatus::need_more)
          {
            retire(session);
            parent->complete(vix::Completion<StreamRequestHead>{vix::Error{
                invalid_message, "unexpected request-head parser state"}});
            co_return;
          }
          if (!(co_await ProviderHandoff{session->provider}))
          {
            retire(session);
            parent->complete(vix::Completion<StreamRequestHead>{vix::Error{
                vix::network::provider_stopped, "provider stopped during request head"}});
            co_return;
          }
          auto read_options = state->options;
          if (!state->started)
            read_options.deadline = vix::Deadline::earliest(
                read_options.deadline, state->idle_deadline);
          auto prepared = session->transport->receive(state->input, read_options);
          if (!prepared)
          {
            retire(session);
            parent->complete(vix::Completion<StreamRequestHead>{prepared.error()});
            co_return;
          }
          auto received = co_await prepared.take();
          if (received.status() != vix::CompletionStatus::Success)
          {
            const bool authenticated_close =
                received.status() != vix::CompletionStatus::Cancelled &&
                session->transport->clean_peer_close(received.error());
            if (authenticated_close)
            {
              auto closing = session->transport->finish_peer_close(read_options);
              if (closing)
              {
                auto finished = co_await std::move(*closing);
                if (finished.status() != vix::CompletionStatus::Success)
                {
                  retire(session);
                  if (finished.status() == vix::CompletionStatus::Cancelled)
                    parent->complete(vix::Completion<StreamRequestHead>::cancelled());
                  else parent->complete(vix::Completion<StreamRequestHead>{finished.error()});
                  co_return;
                }
              }
            }
            retire(session);
            if (received.status() == vix::CompletionStatus::Cancelled)
              parent->complete(vix::Completion<StreamRequestHead>::cancelled());
            else if (authenticated_close)
              parent->complete(vix::Completion<StreamRequestHead>{vix::Error{
                  state->started ? invalid_message : vix::network::peer_closed,
                  state->started ? "peer closed during request head"
                                 : "peer closed an idle HTTP session"}});
            else
              parent->complete(vix::Completion<StreamRequestHead>{received.error()});
            co_return;
          }
          const auto count = received.take();
          if (!count)
          {
            retire(session);
            parent->complete(vix::Completion<StreamRequestHead>{vix::Error{
                state->started ? invalid_message : vix::network::peer_closed,
                state->started ? "peer closed during request head"
                               : "peer closed an idle HTTP session"}});
            co_return;
          }
          if (session->parser.append(
                  std::span<const std::byte>{state->input.data(), count}) != count)
          {
            retire(session);
            parent->complete(vix::Completion<StreamRequestHead>{vix::Error{
                message_too_large, "request head exceeds parser staging limit"}});
            co_return;
          }
          state->started = true;
        }
      }
      catch (...)
      {
        retire(session);
        parent->complete(vix::Completion<StreamRequestHead>{vix::Error{
            vix::network::resource_exhausted, "cannot process request head"}});
      }
    }

    struct BodyState
    {
      BodyState(std::shared_ptr<PersistentSessionState> owner,
                std::span<std::byte> output,
                vix::network::OperationOptions opts)
          : session(std::move(owner)), body(output), options(std::move(opts)) {}
      std::shared_ptr<PersistentSessionState> session;
      std::span<std::byte> body;
      vix::network::OperationOptions options;
      std::array<std::byte, 4096> input{};
    };

    Detached drive_body(
        std::shared_ptr<BodyState> state,
        std::shared_ptr<vix::network::detail::OperationRecord<StreamBodyChunk>> parent)
    {
      auto session = state->session;
      {
        std::lock_guard lock(session->mutex);
        if (session->phase != PersistentSessionState::Phase::body_ready)
        {
          parent->complete(vix::Completion<StreamBodyChunk>{vix::Error{
              invalid_session_state, "request body is not readable"}});
          co_return;
        }
        session->phase = PersistentSessionState::Phase::body_reading;
      }
      try
      {
        for (;;)
        {
          const auto step = session->parser.next(
              MessageKind::request, {}, state->body, false);
          if (step.status == ParseStatus::body_data)
          {
            if (step.body_bytes > session->limits.request_body_bytes -
                std::min(session->stream_received,
                         session->limits.request_body_bytes))
            {
              retire(session);
              parent->complete(vix::Completion<StreamBodyChunk>{vix::Error{
                  message_too_large, "streaming request body exceeds limit"}});
              co_return;
            }
            session->stream_received += step.body_bytes;
            {
              std::lock_guard lock(session->mutex);
              if (session->phase == PersistentSessionState::Phase::body_reading)
                session->phase = PersistentSessionState::Phase::body_ready;
            }
            parent->complete(vix::Completion<StreamBodyChunk>{
                StreamBodyChunk{step.body_bytes, false, {}}});
            co_return;
          }
          if (step.status == ParseStatus::message_complete)
          {
            StreamBodyChunk result;
            result.end = true;
            result.trailers = public_headers(session->parser.head().trailers);
            {
              std::lock_guard lock(session->mutex);
              if (session->phase == PersistentSessionState::Phase::body_reading)
                session->phase = PersistentSessionState::Phase::response_ready;
            }
            parent->complete(vix::Completion<StreamBodyChunk>{std::move(result)});
            co_return;
          }
          if (step.status == ParseStatus::protocol_error)
          {
            retire(session);
            parent->complete(vix::Completion<StreamBodyChunk>{
                parser_failure(step.error)});
            co_return;
          }
          if (!(co_await ProviderHandoff{session->provider}))
          {
            retire(session);
            parent->complete(vix::Completion<StreamBodyChunk>{vix::Error{
                vix::network::provider_stopped, "provider stopped during body read"}});
            co_return;
          }
          auto prepared = session->transport->receive(state->input, state->options);
          if (!prepared)
          {
            retire(session);
            parent->complete(vix::Completion<StreamBodyChunk>{prepared.error()});
            co_return;
          }
          auto received = co_await prepared.take();
          if (received.status() != vix::CompletionStatus::Success)
          {
            const bool authenticated_close =
                received.status() != vix::CompletionStatus::Cancelled &&
                session->transport->clean_peer_close(received.error());
            if (authenticated_close)
            {
              auto closing = session->transport->finish_peer_close(state->options);
              if (closing)
              {
                auto finished = co_await std::move(*closing);
                if (finished.status() != vix::CompletionStatus::Success)
                {
                  retire(session);
                  if (finished.status() == vix::CompletionStatus::Cancelled)
                    parent->complete(vix::Completion<StreamBodyChunk>::cancelled());
                  else parent->complete(vix::Completion<StreamBodyChunk>{finished.error()});
                  co_return;
                }
              }
            }
            retire(session);
            if (received.status() == vix::CompletionStatus::Cancelled)
              parent->complete(vix::Completion<StreamBodyChunk>::cancelled());
            else if (authenticated_close)
              parent->complete(vix::Completion<StreamBodyChunk>{vix::Error{
                  invalid_message, "peer closed during streaming request body"}});
            else
              parent->complete(vix::Completion<StreamBodyChunk>{received.error()});
            co_return;
          }
          const auto count = received.take();
          if (!count)
          {
            retire(session);
            parent->complete(vix::Completion<StreamBodyChunk>{vix::Error{
                invalid_message, "peer closed during streaming request body"}});
            co_return;
          }
          if (session->parser.append(
                  std::span<const std::byte>{state->input.data(), count}) != count)
          {
            retire(session);
            parent->complete(vix::Completion<StreamBodyChunk>{vix::Error{
                message_too_large, "request body exceeds parser staging limit"}});
            co_return;
          }
        }
      }
      catch (...)
      {
        retire(session);
        parent->complete(vix::Completion<StreamBodyChunk>{vix::Error{
            vix::network::resource_exhausted, "cannot process request body"}});
      }
    }

    bool forbidden_stream_header(std::string_view name)
    {
      const auto matches = [name](std::string_view expected)
      {
        return name.size() == expected.size() &&
            std::equal(name.begin(), name.end(), expected.begin(),
                       [](char a, char b)
                       { return std::tolower(static_cast<unsigned char>(a)) == b; });
      };
      return matches("content-length") || matches("transfer-encoding") ||
             matches("connection");
    }

    vix::Result<std::vector<std::byte>> stream_response_head(
        const Response &response, const vix::http::Limits &limits,
        std::optional<std::uint64_t> body_length, bool keep_alive,
        bool response_to_head)
    {
      if (response.version != "HTTP/1.1" || !response.body.empty() ||
          !response.trailers.empty() || response.status_code < 200)
        return vix::Error{unsupported_message,
                          "streaming response requires a final HTTP/1.1 head without a body"};
      if (response.headers.size() > limits.header_fields)
        return vix::Error{message_too_large, "response has too many headers"};
      const bool status_no_body = response.status_code == 204 ||
                                  response.status_code == 304;
      if (status_no_body && body_length && *body_length != 0)
        return vix::Error{invalid_message, "status forbids a response body"};
      std::vector<HeaderField> fields;
      fields.reserve(response.headers.size() + (keep_alive ? 0 : 1));
      std::size_t header_bytes = 0;
      for (const auto &header : response.headers)
      {
        if (forbidden_stream_header(header.name) ||
            header.name.size() > limits.header_bytes -
                std::min(header_bytes, limits.header_bytes))
          return vix::Error{invalid_message,
                            "invalid response framing or header size"};
        header_bytes += header.name.size();
        if (header.value.size() > limits.header_bytes - header_bytes)
          return vix::Error{message_too_large, "response headers exceed limit"};
        header_bytes += header.value.size();
        fields.push_back({header.name, header.value});
      }
      if (!keep_alive) fields.push_back({"Connection", "close"});
      if (fields.size() > limits.header_fields)
        return vix::Error{message_too_large, "response has too many headers"};
      OutgoingFraming framing;
      if (status_no_body)
        framing.kind = OutgoingFraming::Kind::no_body;
      else if (body_length)
      {
        framing.kind = OutgoingFraming::Kind::fixed_length;
        framing.content_length = *body_length;
      }
      else
        framing.kind = OutgoingFraming::Kind::chunked;
      if (response_to_head && !body_length)
        return vix::Error{unsupported_message,
                          "HEAD streaming requires a declared representation length"};
      std::string encoded;
      if (!serialize_response_head(response.status_code, response.reason,
                                   fields, framing, encoded))
        return vix::Error{invalid_message, "invalid streaming response head"};
      const auto first_line_end = encoded.find("\r\n");
      const auto header_end = encoded.find("\r\n\r\n");
      if (first_line_end == std::string::npos ||
          header_end == std::string::npos ||
          (header_end != first_line_end && header_end < first_line_end + 2))
        return vix::Error{invalid_message, "response head has invalid framing"};
      const auto header_size = header_end == first_line_end ? 0 :
          header_end - first_line_end - 2;
      std::size_t field_count = 0;
      for (auto offset = first_line_end + 2; offset < header_end; )
      {
        const auto next = encoded.find("\r\n", offset);
        if (next == std::string::npos || next > header_end)
          return vix::Error{invalid_message, "response header framing is invalid"};
        ++field_count;
        offset = next + 2;
      }
      if (first_line_end > limits.start_line_bytes ||
          header_size > limits.header_bytes ||
          field_count > limits.header_fields ||
          encoded.size() > limits.serialized_message_bytes)
        return vix::Error{message_too_large, "response head exceeds limit"};
      std::vector<std::byte> bytes;
      bytes.reserve(encoded.size());
      for (const char ch : encoded)
        bytes.push_back(static_cast<std::byte>(static_cast<unsigned char>(ch)));
      return bytes;
    }

    struct StreamSendState
    {
      enum class Kind { begin, write, finish };
      StreamSendState(std::shared_ptr<PersistentSessionState> owner, Kind type,
                      std::vector<std::byte> payload,
                      vix::network::OperationOptions opts)
          : session(std::move(owner)), kind(type), bytes(std::move(payload)),
            options(std::move(opts)) {}
      std::shared_ptr<PersistentSessionState> session;
      Kind kind;
      std::vector<std::byte> bytes;
      vix::network::OperationOptions options;
      std::optional<std::uint64_t> length;
      bool chunked{};
      bool keep_alive{};
      bool no_body{};
      std::size_t body_bytes{};
    };

    Detached drive_stream_send(
        std::shared_ptr<StreamSendState> state,
        std::shared_ptr<vix::network::detail::OperationRecord<void>> parent)
    {
      auto session = state->session;
      bool short_fixed_body = false;
      {
        std::lock_guard lock(session->mutex);
        const auto expected = state->kind == StreamSendState::Kind::begin
            ? PersistentSessionState::Phase::response_ready
            : PersistentSessionState::Phase::stream_ready;
        if (session->phase != expected)
        {
          parent->complete(vix::Completion<void>{vix::Error{
              invalid_session_state, "stream response operation is out of order"}});
          co_return;
        }
        session->phase = state->kind == StreamSendState::Kind::finish
            ? PersistentSessionState::Phase::stream_finishing
            : PersistentSessionState::Phase::stream_writing;
        if (state->kind == StreamSendState::Kind::finish &&
            session->stream_length &&
            session->stream_sent != *session->stream_length)
        {
          // The head is already on the wire. A short fixed-length response
          // cannot be repaired or reported as a successful exchange.
          short_fixed_body = true;
        }
      }
      if (short_fixed_body)
      {
        retire(session);
        parent->complete(vix::Completion<void>{vix::Error{
            invalid_message, "stream response ended before declared length"}});
        co_return;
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
                vix::network::provider_stopped, "provider stopped during stream send"}});
            co_return;
          }
          const auto size = std::min<std::size_t>(16384, state->bytes.size() - offset);
          auto prepared = session->transport->send(
              std::span<const std::byte>{state->bytes}.subspan(offset, size),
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
          offset += size;
        }
        if (state->kind == StreamSendState::Kind::begin)
        {
          std::lock_guard lock(session->mutex);
          if (session->phase == PersistentSessionState::Phase::closed)
          {
            parent->complete(vix::Completion<void>{vix::Error{
                vix::network::peer_closed, "session closed during stream head"}});
            co_return;
          }
          session->stream_length = state->length;
          session->stream_chunked = state->chunked;
          session->stream_keep_alive = state->keep_alive;
          session->stream_sent = 0;
          session->phase = PersistentSessionState::Phase::stream_ready;
          parent->complete(vix::Completion<void>::success());
          co_return;
        }
        if (state->kind == StreamSendState::Kind::write)
        {
          std::lock_guard lock(session->mutex);
          if (session->phase == PersistentSessionState::Phase::closed)
          {
            parent->complete(vix::Completion<void>{vix::Error{
                vix::network::peer_closed, "session closed during body write"}});
            co_return;
          }
          session->stream_sent += state->body_bytes;
          session->phase = PersistentSessionState::Phase::stream_ready;
          parent->complete(vix::Completion<void>::success());
          co_return;
        }
        if (session->stream_keep_alive)
        {
          bool reset;
          {
            std::lock_guard lock(session->mutex);
            reset = session->phase == PersistentSessionState::Phase::stream_finishing &&
                    session->parser.reset_message();
            if (reset) session->phase = PersistentSessionState::Phase::ready;
          }
          if (!reset)
          {
            retire(session);
            parent->complete(vix::Completion<void>{vix::Error{
                invalid_session_state, "cannot reset streaming parser"}});
            co_return;
          }
          parent->complete(vix::Completion<void>::success());
          co_return;
        }
        if (!(co_await ProviderHandoff{session->provider}))
        {
          retire(session);
          parent->complete(vix::Completion<void>{vix::Error{
              vix::network::provider_stopped, "provider stopped before stream close"}});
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
        parent->complete(vix::Completion<void>::success());
      }
      catch (...)
      {
        retire(session);
        parent->complete(vix::Completion<void>{vix::Error{
            vix::network::resource_exhausted, "cannot send streaming response"}});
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

  vix::Result<vix::network::Operation<StreamRequestHead>>
  PersistentServerSession::receive_request_head(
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
      auto request = std::make_shared<detail::HeadState>(
          state_, options, std::move(idle_deadline));
      return vix::network::detail::OperationFactory<StreamRequestHead>::make(
          state_->provider, [request](auto parent)
          { (void)detail::drive_head(request, parent); });
    }
    catch (...)
    {
      return vix::Error{vix::network::resource_exhausted,
                        "cannot allocate request-head operation"};
    }
  }

  vix::Result<vix::network::Operation<StreamBodyChunk>>
  PersistentServerSession::read_request_body(
      std::span<std::byte> buffer, vix::network::OperationOptions options)
  {
    if (!state_)
      return vix::Error{invalid_session_state, "persistent session is empty"};
    if (buffer.empty())
      return vix::Error{invalid_session_state, "body read requires a nonempty span"};
    options.deadline = vix::Deadline::earliest(
        options.deadline,
        vix::Deadline::try_after(vix::MonotonicClock::now(), detail::operation_lifetime));
    try
    {
      auto read = std::make_shared<detail::BodyState>(
          state_, buffer.first(std::min<std::size_t>(buffer.size(), 16384)),
          std::move(options));
      return vix::network::detail::OperationFactory<StreamBodyChunk>::make(
          state_->provider, [read](auto parent)
          { (void)detail::drive_body(read, parent); });
    }
    catch (...)
    {
      return vix::Error{vix::network::resource_exhausted,
                        "cannot allocate request-body operation"};
    }
  }

  vix::Result<vix::network::Operation<void>>
  PersistentServerSession::begin_response(
      const Response &response, std::optional<std::uint64_t> body_length,
      vix::network::OperationOptions options, bool close_after_response)
  {
    if (!state_)
      return vix::Error{invalid_session_state, "persistent session is empty"};
    bool keep_alive;
    bool response_to_head;
    {
      std::lock_guard lock(state_->mutex);
      if (state_->phase != detail::PersistentSessionState::Phase::response_ready)
        return vix::Error{invalid_session_state,
                          "response requires a complete request body"};
      if (state_->request_method == "CONNECT" && response.status_code < 300)
        return vix::Error{unsupported_message, "CONNECT tunneling is unsupported"};
      keep_alive = !state_->request_closes && !close_after_response;
      response_to_head = state_->request_method == "HEAD";
    }
    if (body_length && *body_length > state_->limits.response_body_bytes)
      return vix::Error{message_too_large, "streaming response exceeds body limit"};
    options.deadline = vix::Deadline::earliest(
        options.deadline,
        vix::Deadline::try_after(vix::MonotonicClock::now(), detail::operation_lifetime));
    try
    {
      auto head = detail::stream_response_head(
          response, state_->limits, body_length, keep_alive, response_to_head);
      if (!head) return head.error();
      auto state = std::make_shared<detail::StreamSendState>(
          state_, detail::StreamSendState::Kind::begin, head.take(),
          std::move(options));
      state->no_body = response_to_head || response.status_code == 204 ||
                       response.status_code == 304;
      state->length = state->no_body ? std::optional<std::uint64_t>{0}
                                     : body_length;
      state->chunked = !body_length && !state->no_body;
      state->keep_alive = keep_alive;
      return vix::network::detail::OperationFactory<void>::make(
          state_->provider, [state](auto parent)
          { (void)detail::drive_stream_send(state, parent); });
    }
    catch (...)
    {
      return vix::Error{vix::network::resource_exhausted,
                        "cannot allocate streaming response head"};
    }
  }

  vix::Result<vix::network::Operation<void>>
  PersistentServerSession::write_response_body(
      std::span<const std::byte> body, vix::network::OperationOptions options)
  {
    if (!state_)
      return vix::Error{invalid_session_state, "persistent session is empty"};
    if (body.empty() || body.size() > 16384)
      return vix::Error{invalid_session_state,
                        "streaming write requires 1..16384 bytes"};
    bool chunked;
    bool too_large = false;
    {
      std::lock_guard lock(state_->mutex);
      if (state_->phase != detail::PersistentSessionState::Phase::stream_ready)
        return vix::Error{invalid_session_state, "response stream is not writable"};
      if (state_->stream_sent > state_->limits.response_body_bytes ||
          body.size() > state_->limits.response_body_bytes - state_->stream_sent ||
          (state_->stream_length &&
           (state_->stream_sent > *state_->stream_length ||
            body.size() > *state_->stream_length - state_->stream_sent)))
        too_large = true;
      chunked = state_->stream_chunked;
    }
    if (too_large)
    {
      close();
      return vix::Error{message_too_large,
                        "stream write exceeds response body or framing length"};
    }
    options.deadline = vix::Deadline::earliest(
        options.deadline,
        vix::Deadline::try_after(vix::MonotonicClock::now(), detail::operation_lifetime));
    try
    {
      std::vector<std::byte> bytes;
      if (chunked)
      {
        std::string encoded;
        if (!detail::serialize_chunk(body, {}, false, encoded))
          return vix::Error{invalid_message, "cannot encode response chunk"};
        bytes.reserve(encoded.size());
        for (const char ch : encoded)
          bytes.push_back(static_cast<std::byte>(static_cast<unsigned char>(ch)));
      }
      else
        bytes.assign(body.begin(), body.end());
      auto state = std::make_shared<detail::StreamSendState>(
          state_, detail::StreamSendState::Kind::write,
          std::move(bytes), std::move(options));
      state->body_bytes = body.size();
      return vix::network::detail::OperationFactory<void>::make(
          state_->provider, [state](auto parent)
          { (void)detail::drive_stream_send(state, parent); });
    }
    catch (...)
    {
      return vix::Error{vix::network::resource_exhausted,
                        "cannot allocate response chunk"};
    }
  }

  vix::Result<vix::network::Operation<void>>
  PersistentServerSession::finish_response(vix::network::OperationOptions options)
  {
    if (!state_)
      return vix::Error{invalid_session_state, "persistent session is empty"};
    bool chunked;
    {
      std::lock_guard lock(state_->mutex);
      if (state_->phase != detail::PersistentSessionState::Phase::stream_ready)
        return vix::Error{invalid_session_state, "response stream is not ready to finish"};
      chunked = state_->stream_chunked;
    }
    options.deadline = vix::Deadline::earliest(
        options.deadline,
        vix::Deadline::try_after(vix::MonotonicClock::now(), detail::operation_lifetime));
    try
    {
      std::vector<std::byte> bytes;
      if (chunked)
      {
        std::string encoded;
        if (!detail::serialize_chunk({}, {}, true, encoded))
          return vix::Error{invalid_message, "cannot encode final chunk"};
        bytes.reserve(encoded.size());
        for (const char ch : encoded)
          bytes.push_back(static_cast<std::byte>(static_cast<unsigned char>(ch)));
      }
      auto state = std::make_shared<detail::StreamSendState>(
          state_, detail::StreamSendState::Kind::finish,
          std::move(bytes), std::move(options));
      return vix::network::detail::OperationFactory<void>::make(
          state_->provider, [state](auto parent)
          { (void)detail::drive_stream_send(state, parent); });
    }
    catch (...)
    {
      return vix::Error{vix::network::resource_exhausted,
                        "cannot allocate stream completion"};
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
