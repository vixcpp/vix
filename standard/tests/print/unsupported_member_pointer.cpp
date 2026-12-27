#include <vix/Print.hpp>
struct Object { int value; };
int main() { return vix::print(&Object::value) ? 0 : 1; }
