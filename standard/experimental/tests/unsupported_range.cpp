#include <vix/Print.hpp>
#include <ranges>
int main() { return vix::print(std::views::iota(0)) ? 0 : 1; }
