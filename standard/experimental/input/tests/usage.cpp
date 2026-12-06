#include <vix/Input.hpp>
#include <string>
int main(){auto text=vix::input();auto name=vix::input("Name: ");auto number=vix::input<int>();
#if !defined(__APPLE__) || !defined(_LIBCPP_VERSION)
  auto price=vix::input<double>();
#endif
auto age=vix::input<int>("Age: ");auto token=vix::input<std::string>();return int(bool(text))+int(bool(name))+int(bool(number))+
#if !defined(__APPLE__) || !defined(_LIBCPP_VERSION)
  int(bool(price))+
#endif
int(bool(age))+int(bool(token));}
