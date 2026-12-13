// Private libFuzzer target. Build directly with Clang; never linked into SDK targets.
#include "Http1.hpp"

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <span>
#include <string>
#include <string_view>

using namespace vix::http::detail;

namespace
{
  struct Outcome
  {
    ParseStatus status{ParseStatus::need_more};
    ParseError error{ParseError::none};
    std::string body;
    std::string start;
  };

  Outcome run(std::span<const std::byte> wire, MessageKind kind,
              std::string_view method, unsigned partition)
  {
    Http1Parser parser;
    Outcome outcome;
    std::array<std::byte, 37> output{};
    std::size_t position = 0;
    std::uint32_t random = 0x91e10da5U;
    std::size_t turns = 0;
    const auto drain = [&](bool eof)
    {
      for (;;)
      {
        if (++turns > wire.size() * 3 + 128)
          std::abort();
        const auto step = parser.next(kind, method, output, eof);
        outcome.status = step.status;
        outcome.error = step.error;
        if (step.status == ParseStatus::body_data)
        {
          if (step.body_bytes == 0 || outcome.body.size() + step.body_bytes > 131072)
            std::abort();
          outcome.body.append(reinterpret_cast<const char *>(output.data()), step.body_bytes);
        }
        else if (step.status == ParseStatus::headers_complete)
          continue;
        else if (step.status == ParseStatus::need_more ||
                 step.status == ParseStatus::protocol_error ||
                 step.status == ParseStatus::message_complete)
          break;
      }
    };
    while (position < wire.size() && outcome.status != ParseStatus::protocol_error &&
           outcome.status != ParseStatus::message_complete)
    {
      random ^= random << 13U;
      random ^= random >> 17U;
      random ^= random << 5U;
      const std::size_t count = partition == 0 ? wire.size() - position :
          partition == 1 ? 1 : std::min<std::size_t>(1 + random % 31U,
                                                     wire.size() - position);
      if (parser.append(wire.subspan(position, count)) != count)
        std::abort();
      position += count;
      drain(false);
    }
    if (outcome.status != ParseStatus::protocol_error &&
        outcome.status != ParseStatus::message_complete)
      drain(true);
    if (parser.buffered_bytes() > Limits{}.staged_bytes ||
        parser.head().fields.size() > Limits{}.header_fields ||
        parser.head().trailers.size() > Limits{}.trailer_fields)
      std::abort();
    if (outcome.status == ParseStatus::protocol_error)
    {
      if (!parser.failed() || parser.next(kind, method, output, true).error != outcome.error ||
          parser.append(wire.first(std::min<std::size_t>(1, wire.size()))) != 0)
        std::abort();
    }
    if (outcome.status == ParseStatus::message_complete)
    {
      const auto &head = parser.head();
      outcome.start = kind == MessageKind::request ? head.method + " " + head.target :
                      std::to_string(head.status_code) + " " + head.reason;
      if (!head.tunnel_established)
      {
        if (!parser.reset_message())
          std::abort();
        (void)parser.next(kind, method, output, true);
      }
    }
    return outcome;
  }
}

extern "C" int LLVMFuzzerTestOneInput(const std::uint8_t *data, std::size_t size)
{
  if (size > 8192)
    return 0;
  // Text corpus files use visible CRLF escapes so they remain reviewable in Git.
  std::string decoded;
  decoded.reserve(size);
  for (std::size_t i = 0; i < size; ++i)
  {
    if (i + 3 < size && data[i] == '\\' && data[i + 1] == 'r' &&
        data[i + 2] == '\\' && data[i + 3] == 'n')
    {
      decoded.append("\r\n");
      i += 3;
    }
    else
      decoded.push_back(static_cast<char>(data[i]));
  }
  const auto wire = std::span<const std::byte>{
      reinterpret_cast<const std::byte *>(decoded.data()), decoded.size()};
  const auto kind = decoded.size() >= 5 && std::string_view{decoded.data(), 5} == "HTTP/" ?
      MessageKind::response : MessageKind::request;
  const std::string_view method = size > 1 && (data[1] & 1U) != 0 ? "HEAD" : "GET";
  const auto whole = run(wire, kind, method, 0);
  const auto bytewise = run(wire, kind, method, 1);
  const auto partitioned = run(wire, kind, method, 2);
  if (whole.status != bytewise.status || whole.error != bytewise.error ||
      whole.body != bytewise.body || whole.start != bytewise.start ||
      whole.status != partitioned.status || whole.error != partitioned.error ||
      whole.body != partitioned.body || whole.start != partitioned.start)
    std::abort();

  // Derived serializer round trip; mutation bytes control valid reason and length.
  std::string encoded;
  if (!serialize_response_head(200, "OK", {},
                               {OutgoingFraming::Kind::fixed_length, size}, encoded))
    std::abort();
  encoded.append(reinterpret_cast<const char *>(data), size);
  const auto round_trip = run({reinterpret_cast<const std::byte *>(encoded.data()),
                               encoded.size()}, MessageKind::response, "GET", 2);
  if (round_trip.status != ParseStatus::message_complete ||
      round_trip.body.size() != size)
    std::abort();
  return 0;
}
