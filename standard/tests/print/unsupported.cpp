#include <vix/Print.hpp>
struct Unsupported {};
int main() { return vix::print(Unsupported{}) ? 0 : 1; }
