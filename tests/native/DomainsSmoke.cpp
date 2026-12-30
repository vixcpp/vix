#include <vix/concurrency/ExecutionResource.hpp>
#include <vix/files/Files.hpp>
#include <vix/process/ProcessDomain.hpp>

#include <iostream>

int main()
{
  auto path = vix::files::Path::from_utf8("native/\xcf\x80.txt");
  if (!path || !path.value().to_utf8()) return 1;
  auto executable = vix::process::Executable::search_path("vix-native-domain-consumer");
  if (!executable) return 2;
#if defined(__wasi__)
  auto resource = vix::concurrency::ExecutionResource::create();
  if (resource || resource.error().identity() != vix::concurrency::errors::execution_unavailable) return 3;
#else
  auto created = vix::concurrency::ExecutionResource::create({1, 1});
  if (!created) return 3;
  auto resource = created.take();
  auto submitted = resource.submit([] { return 41; });
  if (!submitted) return 4;
  auto completion = submitted.value().take_completion();
  if (!completion || completion.value().status() != vix::CompletionStatus::Success || completion.value().value() != 41) return 5;
  if (!resource.shutdown()) return 6;
#endif
  std::cout << "Native domains: PASS\n";
  return 0;
}
