#include <vix/Input.hpp>
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <cstdio>
#include <limits>
#include <string>
#include <utility>
using namespace vix;
template <class F>
auto
with_file (const std::string &s, F fn)
{
  FILE *f = nullptr;
#ifdef _WIN32
  assert (tmpfile_s (&f) == 0);
#else
  f = std::tmpfile ();
#endif
  assert (f);
  assert (std::fwrite (s.data (), 1, s.size (), f) == s.size ());
  std::rewind (f);
  input_detail::Reader r (f);
  auto x = fn (r);
  std::fclose (f);
  return x;
}
template <class T>
void floating_contract ()
{
  // Use the same capability predicate as Input, independently of the build
  // frontend. An available overload must exercise both existing contracts.
  if constexpr (input_detail::floating_from_chars_available<T>)
    {
      auto overflow = with_file ("1e999", [] (input_detail::Reader &r) { return r.floating<T> (); });
      assert (!overflow && overflow.error ().identity () == input_error::numeric_range);
      auto limited = with_file (std::string (257, '1'),
                                [] (input_detail::Reader &r) { return r.floating<T> (); });
      assert (!limited && limited.error ().identity () == input_error::resource_limit);
    }
}
int
main ()
{
  auto a = with_file ("", [] (input_detail::Reader &r) { return r.line (); });
  assert (!a && a.error ().identity () == input_error::end_of_input);
  auto b = with_file ("\n", [] (input_detail::Reader &r) { return r.line (); });
  assert (b && b.value ().empty ());
  auto c = with_file ("abc", [] (input_detail::Reader &r) { return r.line (); });
  assert (c && c.value () == "abc");
  auto d = with_file ("12x 7", [] (input_detail::Reader &r) {
    auto x = r.integer<int> ();
    assert (!x && x.error ().identity () == input_error::invalid_syntax);
    return r.integer<int> ();
  });
  assert (d && d.value () == 7);
  auto e = with_file ("2147483648", [] (input_detail::Reader &r) { return r.integer<int> (); });
  assert (!e && e.error ().identity () == input_error::numeric_range);
  auto f = with_file ("-1", [] (input_detail::Reader &r) { return r.integer<unsigned> (); });
  assert (!f && f.error ().identity () == input_error::invalid_syntax);
  floating_contract<double> ();
  auto i
      = with_file (std::string (1024 * 1024 + 1, 'x') + "\nnext\n", [] (input_detail::Reader &r) {
          auto x = r.line ();
          assert (!x && x.error ().identity () == input_error::resource_limit);
          return r.line ();
        });
  assert (i && i.value () == "next");
  auto j = with_file ("9\n", [] (input_detail::Reader &r) {
    auto x = r.integer<int> ();
    assert (x && x.value () == 9);
    return r.line ();
  });
  assert (j && j.value ().empty ());
  auto k = with_file ("a\r\n", [] (input_detail::Reader &r) { return r.line (); });
  assert (k && k.value () == "a");
  auto l = with_file ("+1", [] (input_detail::Reader &r) { return r.integer<int> (); });
  assert (!l && l.error ().identity () == input_error::invalid_syntax);
  auto m
      = with_file ("hello world", [] (input_detail::Reader &r) { return r.token<std::string> (); });
  assert (m && m.value () == "hello");
  auto n = with_file (std::string (1024 * 1024 + 1, 't') + " next", [] (input_detail::Reader &r) {
    auto x = r.token<std::string> ();
    assert (!x && x.error ().identity () == input_error::resource_limit);
    return r.token<std::string> ();
  });
  assert (n && n.value () == "next");
  auto o = with_file (std::string (1024 * 1024 - 1, 'a') + "\r\n",
                      [] (input_detail::Reader &r) { return r.line (); });
  assert (o && o.value ().size () == 1024 * 1024 - 1);
  auto p = with_file (std::string (1024 * 1024, 'a') + "\r\n",
                      [] (input_detail::Reader &r) { return r.line (); });
  assert (!p && p.error ().identity () == input_error::resource_limit);
  auto q = with_file ("bare\r", [] (input_detail::Reader &r) { return r.line (); });
  assert (q && q.value () == "bare\r");
}
