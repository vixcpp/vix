#include <vix/Print.hpp>
#include <vix/standard.hpp>
#include <array>

int main()
{
  vix::print("ordinary call");
  return vix::print("installed SDK", std::array<int, 2>{1, 2}) ? 0 : 1;
}
