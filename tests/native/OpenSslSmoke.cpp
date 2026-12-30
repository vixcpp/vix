#include <openssl/opensslv.h>
#include <openssl/ssl.h>

#include <iostream>

// Match the maintained LTS contract used by Vix's existing TLS build.
static_assert(OPENSSL_VERSION_MAJOR == 3 && OPENSSL_VERSION_MINOR == 5 && OPENSSL_VERSION_PATCH >= 9,
    "Vix TLS requires OpenSSL 3.5.9 or a compatible 3.5 patch release");

int main()
{
  if (OpenSSL_version_num() != OPENSSL_VERSION_NUMBER)
    return 1;
  SSL_CTX *context = SSL_CTX_new(TLS_client_method());
  if (context == nullptr)
    return 2;
  SSL_CTX_free(context);
  std::cout << OpenSSL_version(OPENSSL_VERSION) << '\n';
  return 0;
}
