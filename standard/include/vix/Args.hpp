/**
 * @file Args.hpp
 * @author Gaspard Kirira
 *
 * Copyright 2026, Gaspard Kirira.
 * All rights reserved.
 * https://github.com/vixcpp/vix
 *
 * Use of this source code is governed by an MIT license
 * that can be found in the LICENSE file.
 */

#ifndef VIX_ARGS_HPP
#define VIX_ARGS_HPP

#include <cstddef>
#include <exception>
#include <iterator>
#include <string_view>

namespace vix::detail
{
  [[noreturn]] inline void args_contract_violation() noexcept
  {
    std::terminate();
  }

  [[nodiscard]] inline std::string_view args_checked_view(const char *text) noexcept
  {
    if (text == nullptr)
      args_contract_violation();
    return std::string_view{text};
  }
} // namespace vix::detail

namespace vix
{
  /**
   * @brief A borrowed, read-only view of the user arguments in main's argv.
   *
   * Construction does not scan or copy the argument array. The caller must
   * keep argv and its null-terminated strings valid for the lifetime of this
   * view and any string_view returned from it. External mutation requires
   * synchronization and may invalidate previously returned string views.
   * Invalid metadata, null accessed entries and out-of-range access are
   * contract violations that terminate in Debug and Release builds.
   */
  class Arguments
  {
  public:
    class iterator
    {
    public:
      using value_type = std::string_view;
      using difference_type = std::ptrdiff_t;
      using iterator_concept = std::forward_iterator_tag;
      using iterator_category = std::forward_iterator_tag;

      iterator() noexcept = default;
      iterator(char *const *position, char *const *end) noexcept
          : position_(position), end_(end) {}

      [[nodiscard]] value_type operator*() const noexcept
      {
        if (position_ == end_ || position_ == nullptr)
          detail::args_contract_violation();
        return detail::args_checked_view(*position_);
      }

      iterator &operator++() noexcept
      {
        if (position_ == end_ || position_ == nullptr)
          detail::args_contract_violation();
        ++position_;
        return *this;
      }

      iterator operator++(int) noexcept
      {
        iterator previous = *this;
        ++*this;
        return previous;
      }

      friend bool operator==(const iterator &, const iterator &) noexcept = default;

    private:
      char *const *position_ = nullptr;
      char *const *end_ = nullptr;
    };

    Arguments(int argc, char **argv) noexcept : argc_(argc), argv_(argv)
    {
      if (argc < 0 || (argc > 0 && argv == nullptr))
        detail::args_contract_violation();
    }

    [[nodiscard]] std::size_t size() const noexcept
    {
      return argc_ > 0 ? static_cast<std::size_t>(argc_ - 1) : 0;
    }

    [[nodiscard]] bool empty() const noexcept { return size() == 0; }

    [[nodiscard]] std::string_view program() const noexcept
    {
      return argc_ > 0 ? detail::args_checked_view(argv_[0]) : std::string_view{};
    }

    [[nodiscard]] std::string_view operator[](std::size_t index) const noexcept
    {
      if (index >= size())
        detail::args_contract_violation();
      return detail::args_checked_view(argv_[index + 1]);
    }

    [[nodiscard]] iterator begin() const noexcept
    {
      if (argc_ == 0)
        return {};
      return {argv_ + 1, argv_ + argc_};
    }

    [[nodiscard]] iterator end() const noexcept
    {
      if (argc_ == 0)
        return {};
      return {argv_ + argc_, argv_ + argc_};
    }

  private:
    int argc_;
    char *const *argv_;
  };

  [[nodiscard]] inline Arguments args(int argc, char **argv) noexcept
  {
    return {argc, argv};
  }
} // namespace vix

#endif // VIX_ARGS_HPP
