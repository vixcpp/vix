#include <vix/async/core/io_context.hpp>

int main()
{
  vix::async::core::io_context context;
  context.shutdown();
}
