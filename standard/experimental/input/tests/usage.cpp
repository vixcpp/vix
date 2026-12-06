#include <vix/Input.hpp>
#include <string>
int main(){auto text=vix::input();auto name=vix::input("Name: ");auto number=vix::input<int>();auto price=vix::input<double>();auto age=vix::input<int>("Age: ");auto token=vix::input<std::string>();return int(bool(text))+int(bool(name))+int(bool(number))+int(bool(price))+int(bool(age))+int(bool(token));}
