#include <vix/config/Config.hpp>

int main()
{
  vix::config::Config configuration;
  configuration.set("external_consumer.answer", 41);
  return configuration.getInt("external_consumer.answer", 0) == 41 ? 0 : 1;
}
