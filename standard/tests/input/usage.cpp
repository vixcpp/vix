#include <string>
#include <vix/Input.hpp>
template <class T>
int floating_usage ()
{
  if constexpr (vix::input_detail::floating_from_chars_available<T>)
    {
      auto price = vix::input<T> ();
      return int (bool (price));
    }
  else
    return 0;
}
int
main ()
{
  auto text = vix::input ();
  auto name = vix::input ("Name: ");
  auto number = vix::input<int> ();
  const int price = floating_usage<double> ();
  auto age = vix::input<int> ("Age: ");
  auto token = vix::input<std::string> ();
  return int (bool (text)) + int (bool (name)) + int (bool (number)) +
         price +
         int (bool (age)) + int (bool (token));
}
