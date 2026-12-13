#pragma once

#include "Http1.hpp"

#include <vix/http/Http.hpp>

#include <algorithm>

namespace vix::http::detail
{
  [[nodiscard]] inline Limits parser_limits(const vix::http::Limits &configured)
  {
    Limits result;
    result.start_line_bytes = std::min(configured.start_line_bytes, result.start_line_bytes);
    result.header_bytes = std::min(configured.header_bytes, result.header_bytes);
    result.header_fields = std::min(configured.header_fields, result.header_fields);
    result.trailer_bytes = std::min(configured.trailer_bytes, result.trailer_bytes);
    result.trailer_fields = std::min(configured.trailer_fields, result.trailer_fields);
    result.serialized_message_bytes =
        std::min(configured.serialized_message_bytes, result.serialized_message_bytes);
    result.decoded_message_bytes =
        std::min(configured.total_decoded_message_bytes, result.decoded_message_bytes);
    return result;
  }

  [[nodiscard]] vix::Result<std::vector<std::byte>> snapshot_request(
      const vix::http::Request &, const vix::http::Limits &);
  [[nodiscard]] vix::Result<std::vector<std::byte>> snapshot_response(
      const vix::http::Response &, const vix::http::Limits &, bool response_to_head,
      bool keep_alive = false);
  [[nodiscard]] std::vector<vix::http::HeaderField> public_headers(
      const std::vector<vix::http::detail::HeaderField> &);
}
