#include <vix/requests/Url.hpp>

int main()
{
  const auto url = vix::requests::Url::parse("https://example.invalid/consumer?value=41");
  return url.scheme() == "https" && url.port() == 443 && url.path() == "/consumer" ? 0 : 1;
}
