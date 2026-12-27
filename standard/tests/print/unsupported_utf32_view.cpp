#include <vix/Print.hpp>
#include <string_view>
int main() { return vix::print(std::u32string_view{U"utf32"}) ? 0 : 1; }
