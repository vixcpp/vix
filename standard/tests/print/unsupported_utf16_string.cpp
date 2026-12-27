#include <vix/Print.hpp>
#include <string>
int main() { return vix::print(std::u16string{u"utf16"}) ? 0 : 1; }
