#include <vix/template/Engine.hpp>
#include <vix/template/StringLoader.hpp>
#include <memory>

int main()
{
  auto loader = std::make_shared<vix::template_::StringLoader>();
  loader->set("consumer", "Hello {{ name }}");
  vix::template_::Engine engine(loader);
  vix::template_::Context context;
  context.set("name", "external consumer");
  const auto result = engine.render("consumer", context);
  return result.success && result.output == "Hello external consumer" ? 0 : 1;
}
