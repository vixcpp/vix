#include <vix/Print.hpp>
#include <vector>
struct Unsupported {};
int main() { return vix::print(std::vector<Unsupported>{{}}) ? 0 : 1; }
