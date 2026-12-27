#include <vix/Print.hpp>
void function() {}
int main() { return vix::print(&function) ? 0 : 1; }
