#include <vix/log/GlobalLog.hpp>

int main()
{
  vix::log::set_level(vix::log::LogLevel::Off);
  return vix::log::level() == vix::log::LogLevel::Off ? 0 : 1;
}
