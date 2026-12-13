#include <vix/standard.hpp>
#include <string>
#include <type_traits>
static_assert(std::is_same_v<decltype(vix::input()), vix::Result<std::string>>);
static_assert(std::is_same_v<decltype(vix::input<int>()), vix::Result<int>>);
int main() { return 0; }
