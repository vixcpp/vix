#include <vix/io/Output.hpp>
#include <vix/io/Write.hpp>
#include <sstream>

int main()
{
  std::ostringstream stream;
  vix::io::Output output(stream);
  const auto result = vix::io::write(output, "external consumer");
  return result.ok() && stream.str() == "external consumer" ? 0 : 1;
}
