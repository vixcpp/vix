#include <vix/engine/Engine.hpp>
#include <vix/engine/ArtifactPublication.hpp>
#include <vix/engine/NativeBootstrapPlan.hpp>
#include <vix/engine/NativeBootstrapRecipe.hpp>
#include <vix/engine/NativeBootstrapEntry.hpp>
#include <vix/engine/NativeCompileDatabase.hpp>
#include <vix/bootstrap/FrontendText.hpp>

#include <charconv>
#include <algorithm>
#include <chrono>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace
{
  namespace fs = std::filesystem;
  using vix::bootstrap::frontend::text;

  struct TemporaryState
  {
    fs::path path;
    TemporaryState()
    {
      const auto root = fs::temp_directory_path();
      for (unsigned attempt = 0; attempt < 100; ++attempt)
      {
        const auto next = root / ("vix-seed-export-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()) + "-" + std::to_string(attempt));
        if (fs::create_directory(next)) { path = next; return; }
      }
      throw std::runtime_error("cannot create private bootstrap export build state");
    }
    ~TemporaryState() { std::error_code error; fs::remove_all(path, error); }
    TemporaryState(const TemporaryState &) = delete;
    TemporaryState &operator=(const TemporaryState &) = delete;
  };

  fs::path argument_path(std::string_view value)
  {
    return fs::path{std::u8string{value.begin(), value.end()}};
  }

  std::string path_text(const fs::path &value)
  {
    const auto bytes = value.u8string();
    return {bytes.begin(), bytes.end()};
  }

  void help()
  {
    std::cout << "Usage: vix-seed [build] [project-directory] [options]\n"
                 "Build verified local sources with Vix Engine. No package acquisition.\n"
                 "  --target NAME             Select a native target or workspace target\n"
                 "  --profile debug|release   Build profile (default: debug)\n"
                 "  -j, --jobs N              Positive maximum number of build workers\n"
                 "  --compilation-database FILE  Publish native tooling metadata outside the source tree\n"
                 "  --bootstrap-plan FILE     Export a complete cold build for Stage 0\n"
                 "  --bootstrap-recipe FILE   Export a portable recipe outside the source tree\n"
                 "  --bootstrap-entrypoint FILE  Export a provisional host entrypoint\n"
                 "  --bootstrap-root NAME=DIR Explicit local tool/SDK root (repeatable)\n"
                 "  --bootstrap-variant NAME  Explicit qualified recipe profile name\n"
                 "                            Root paths are relative to the invocation directory\n"
                 "  --help                    Show this help\n"
                 "  --                        Treat the following argument as a directory\n";
  }

  void diagnostic(const vix::diagnostics::Diagnostic &finding)
  {
    using vix::diagnostics::Severity;
    std::cerr << (finding.severity == Severity::warning ? "warning" :
                  finding.severity == Severity::note ? "note" : "error");
    if (!finding.code.empty())
    {
      std::cerr << '[';
      text(std::cerr, finding.code);
      std::cerr << ']';
    }
    if (finding.primary)
    {
      std::cerr << ' ';
      text(std::cerr, finding.primary->file);
      if (finding.primary->line) std::cerr << ':' << *finding.primary->line;
      if (finding.primary->column) std::cerr << ':' << *finding.primary->column;
    }
    std::cerr << ": ";
    text(std::cerr, finding.title);
    std::cerr << '\n';
    for (const auto &note : finding.notes)
    {
      std::cerr << "  note: ";
      text(std::cerr, note);
      std::cerr << '\n';
    }
    for (const auto &location : finding.related)
    {
      std::cerr << "  related: ";
      text(std::cerr, location.location.file);
      if (location.location.line) std::cerr << ':' << *location.location.line;
      if (location.location.column) std::cerr << ':' << *location.location.column;
      std::cerr << ": ";
      text(std::cerr, location.message);
      std::cerr << '\n';
    }
    for (const auto &suggestion : finding.helps)
    {
      std::cerr << "  help: ";
      text(std::cerr, suggestion);
      std::cerr << '\n';
    }
  }

  int seed_main(int argc, char **argv)
  {
    vix::engine::NativeBuildRequest request;
    request.forwardInterrupts = true;
    bool directorySeen = false;
    bool profileSeen = false;
    bool jobsSeen = false;
    bool positionalOnly = false;
    std::optional<fs::path> bootstrapPlan;
    std::optional<fs::path> compilationDatabase;
    std::optional<fs::path> bootstrapRecipe;
    std::optional<fs::path> bootstrapEntry;
    std::vector<vix::engine::bootstrap::RecipeRoot> bootstrapRoots;
    std::optional<std::string> bootstrapVariant;
    int index = 1;
    if (index < argc && std::string_view{argv[index]} == "build") ++index;
    for (; index < argc; ++index)
    {
      const std::string_view argument{argv[index]};
      if (!positionalOnly && argument == "--help") { help(); return 0; }
      if (!positionalOnly && argument == "--") { positionalOnly = true; continue; }
      if (!positionalOnly && (argument == "--target" || argument == "--profile" ||
                              argument == "--jobs" || argument == "-j" || argument == "--bootstrap-plan" ||
                              argument == "--bootstrap-recipe" || argument == "--bootstrap-entrypoint" || argument == "--bootstrap-root" || argument == "--bootstrap-variant" || argument == "--compilation-database"))
      {
        if (++index == argc || std::string_view{argv[index]}.empty())
          throw std::invalid_argument(std::string{argument} + " requires a value");
        const std::string_view value{argv[index]};
        if (argument == "--compilation-database")
        {
          if (compilationDatabase) throw std::invalid_argument("--compilation-database may occur only once");
          compilationDatabase = fs::absolute(argument_path(value));
          request.controls.retainCompileCommands = true;
        }
        else if (argument == "--bootstrap-entrypoint")
        {
          if (bootstrapEntry) throw std::invalid_argument("--bootstrap-entrypoint may occur only once");
          bootstrapEntry = fs::absolute(argument_path(value));
        }
        else if (argument == "--bootstrap-recipe")
        {
          if (bootstrapRecipe) throw std::invalid_argument("--bootstrap-recipe may occur only once");
          bootstrapRecipe = fs::absolute(argument_path(value));
        }
        else if (argument == "--bootstrap-root")
        {
          const auto equal = value.find('=');
          if (equal == value.npos || equal == 0 || equal + 1 == value.size())
            throw std::invalid_argument("--bootstrap-root requires NAME=DIR");
          if (std::any_of(bootstrapRoots.begin(), bootstrapRoots.end(), [&](const auto &root) { return root.name == value.substr(0, equal); }))
            throw std::invalid_argument("bootstrap root names must be unique");
          bootstrapRoots.push_back({std::string{value.substr(0, equal)}, fs::absolute(argument_path(value.substr(equal + 1)))});
        }
        else if (argument == "--bootstrap-variant")
        {
          if (bootstrapVariant) throw std::invalid_argument("--bootstrap-variant may occur only once");
          bootstrapVariant = value;
        }
        else if (argument == "--bootstrap-plan")
        {
          if (bootstrapPlan) throw std::invalid_argument("--bootstrap-plan may occur only once");
          bootstrapPlan = fs::absolute(argument_path(value));
        }
        else if (argument == "--target")
        {
          if (request.target) throw std::invalid_argument("--target may occur only once");
          request.target = std::string{value};
        }
        else if (argument == "--profile")
        {
          if (profileSeen) throw std::invalid_argument("--profile may occur only once");
          profileSeen = true;
          if (value != "debug" && value != "release")
            throw std::invalid_argument("--profile must be debug or release");
          request.profile = value;
        }
        else
        {
          if (jobsSeen) throw std::invalid_argument("--jobs may occur only once");
          jobsSeen = true;
          const auto parsed = std::from_chars(value.data(), value.data() + value.size(), request.jobs);
          if (parsed.ec != std::errc{} || parsed.ptr != value.data() + value.size() || request.jobs < 1)
            throw std::invalid_argument("--jobs requires a positive integer representable by Engine");
        }
      }
      else
      {
        if (!positionalOnly && argument.starts_with('-'))
          throw std::invalid_argument("unknown option: " + std::string{argument});
        if (argument.empty() || directorySeen)
          throw std::invalid_argument("provide exactly one nonempty project directory");
        directorySeen = true;
        request.projectRoot = argument_path(argument);
      }
    }

    if (bootstrapRecipe.has_value() + bootstrapPlan.has_value() + bootstrapEntry.has_value() > 1)
      throw std::invalid_argument("select exactly one bootstrap export mode");
    if (compilationDatabase && (bootstrapRecipe || bootstrapPlan || bootstrapEntry))
      throw std::invalid_argument("compilation metadata cannot be combined with a bootstrap export");
    if (compilationDatabase)
    {
      const auto source = fs::weakly_canonical(fs::absolute(request.projectRoot));
      const auto output = fs::weakly_canonical(*compilationDatabase);
      const auto relative = output.lexically_relative(source);
      if ((relative.empty() && output.root_path() == source.root_path()) || (!relative.empty() && !relative.is_absolute() &&
          std::none_of(relative.begin(), relative.end(), [](const auto &part) { return part == ".."; })))
        throw std::invalid_argument("compilation database must be outside the source tree");
    }
    if ((bootstrapRecipe || bootstrapEntry) && (!bootstrapVariant || bootstrapRoots.empty()))
      throw std::invalid_argument("bootstrap recipe/entrypoint export requires --bootstrap-variant and at least one --bootstrap-root");
    if (!bootstrapRecipe && !bootstrapEntry && (bootstrapVariant || !bootstrapRoots.empty()))
      throw std::invalid_argument("bootstrap roots and variant require recipe or entrypoint export");
    std::unique_ptr<TemporaryState> coldState;
    if (bootstrapPlan || bootstrapRecipe || bootstrapEntry)
    {
      coldState = std::make_unique<TemporaryState>();
      request.stateDirectory = coldState->path;
    }
    const auto result = vix::engine::Engine{}.build(request);
    for (const auto &finding : result.execution.diagnostics) diagnostic(finding);
    if (!result.success())
    {
      if (!result.diagnostic.empty())
      {
        std::cerr << "Build failed: ";
        text(std::cerr, result.diagnostic);
        std::cerr << '\n';
      }
      return result.execution.status == vix::engine::ExecutionStatus::Cancelled ? 130 : 1;
    }
    if (bootstrapEntry)
    {
      vix::engine::bootstrap::LaunchOptions policy; policy.forwardInterrupts = true;
      const auto published = vix::engine::bootstrap::publish_native_stage0(result, bootstrapRoots, *bootstrapVariant, *bootstrapEntry, policy);
      if (!published.recipe)
      { text(std::cerr, published.issue); std::cerr << '\n'; return published.cancelled ? 130 : 1; }
      std::cout << "Bootstrap entrypoint: "; text(std::cout, path_text(published.output)); std::cout << '\n';
    }
    else if (bootstrapRecipe)
    {
      vix::engine::bootstrap::LaunchOptions policy; policy.forwardInterrupts = true;
      const auto published = vix::engine::bootstrap::publish_native_recipe(result, bootstrapRoots,
          *bootstrapVariant, *bootstrapRecipe, policy);
      if (!published.recipe)
      { text(std::cerr, published.issue); std::cerr << '\n'; return published.cancelled ? 130 : 1; }
      std::cout << "Bootstrap recipe: "; text(std::cout, path_text(published.output)); std::cout << '\n';
    }
    else if (bootstrapPlan)
    {
      const auto exported = vix::engine::bootstrap::export_native_plan(result);
      std::string issue = exported.issue;
      const auto bytes = exported.plan ? vix::engine::bootstrap::encode(*exported.plan, issue) : std::nullopt;
      if (!bytes) { std::cerr << "Bootstrap plan failed: "; text(std::cerr, issue); std::cerr << '\n'; return 1; }
      const auto staged = coldState->path / "bootstrap.plan";
      std::ofstream stream(staged, std::ios::binary); stream << *bytes; stream.close();
      if (!stream) throw std::runtime_error("cannot stage complete bootstrap plan");
      const auto published = vix::engine::publish_standalone_artifact(staged,
          fs::absolute(request.projectRoot) / "vix.toml", *bootstrapPlan, nullptr, vix::engine::StandaloneArtifactMode::data);
      if (!published.succeeded) { text(std::cerr, published.diagnostic); std::cerr << '\n'; return 1; }
      std::cout << "Bootstrap plan: "; text(std::cout, path_text(published.output)); std::cout << '\n';
    }
    else for (const auto &artifact : result.plan.artifacts)
    {
      if (artifact.imported) continue;
      std::cout << "Artifact [";
      text(std::cout, artifact.target);
      std::cout << "]: ";
      text(std::cout, path_text(artifact.path));
      std::cout << '\n';
    }
    std::cout << "Tasks executed: " << result.execution.tasksRun << '\n';
    if (compilationDatabase)
    {
      const auto database = vix::engine::native::native_compilation_database(result.plan);
      if (!database.json) throw std::runtime_error(database.issue);
      TemporaryState staged;
      const auto file = staged.path / "compile_commands.json";
      std::ofstream stream(file, std::ios::binary);
      stream << *database.json; stream.close();
      if (!stream) throw std::runtime_error("cannot stage complete native compilation database");
      const auto published = vix::engine::publish_standalone_artifact(file,
          fs::absolute(request.projectRoot) / "vix.toml", *compilationDatabase, nullptr,
          vix::engine::StandaloneArtifactMode::data);
      if (!published.succeeded) throw std::runtime_error(published.diagnostic);
      std::cout << "Compilation database: "; text(std::cout, path_text(published.output)); std::cout << '\n';
    }
    if (!result.execution.diagnosticsComplete)
      std::cerr << "note: diagnostic evidence is incomplete\n";
    return 0;
  }

  int checked_main(int argc, char **argv)
  {
    try { return seed_main(argc, argv); }
    catch (const std::invalid_argument &error)
    {
      std::cerr << "vix-seed: "; text(std::cerr, error.what()); std::cerr << '\n'; return 2;
    }
    catch (const std::exception &error)
    {
      std::cerr << "vix-seed: "; text(std::cerr, error.what()); std::cerr << '\n'; return 1;
    }
  }
}

#ifdef _WIN32
int wmain(int argc, wchar_t **argv)
{
  try
  {
    std::vector<std::string> owned;
    for (int index = 0; index < argc; ++index) owned.push_back(path_text(fs::path{argv[index]}));
    std::vector<char *> arguments;
    for (auto &argument : owned) arguments.push_back(argument.data());
    arguments.push_back(nullptr);
    return checked_main(argc, arguments.data());
  }
  catch (const std::exception &error)
  {
    std::cerr << "vix-seed: "; text(std::cerr, error.what()); std::cerr << '\n'; return 1;
  }
}
#else
int main(int argc, char **argv) { return checked_main(argc, argv); }
#endif
