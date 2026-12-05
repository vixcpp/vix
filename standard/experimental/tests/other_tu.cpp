#include <vix/Print.hpp>
#include <string>
bool other_tu() { return vix::print("B", std::string(30000, 'b')); }
