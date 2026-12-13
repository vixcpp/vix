#include <string>
#include <vix/Input.hpp>
int
main ()
{
  auto text = vix::input ();
  auto name = vix::input ("Name: ");
  auto number = vix::input<int> ();
#if defined(VIX_INPUT_FLOAT_FROM_CHARS_LINKS)
  auto price = vix::input<double> ();
#endif
  auto age = vix::input<int> ("Age: ");
  auto token = vix::input<std::string> ();
  return int (bool (text)) + int (bool (name)) + int (bool (number)) +
#if defined(VIX_INPUT_FLOAT_FROM_CHARS_LINKS)
         int (bool (price)) +
#endif
         int (bool (age)) + int (bool (token));
}
