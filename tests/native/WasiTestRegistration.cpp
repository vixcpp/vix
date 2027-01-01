// Preserve the former CTest WASI scenarios through the common native model.
#include <vix/engine/NativeFeatures.hpp>
#include <vix/engine/NativeManifest.hpp>
#include <vix/engine/NativeTestInvocation.hpp>

#include <algorithm>
#include <chrono>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace native = vix::engine::native;

namespace
{
  void require(bool condition, const std::string &message)
  {
    if (!condition) throw std::runtime_error(message);
  }

  struct Scenario
  {
    const char *member;
    const char *name;
    const char *source;
    std::vector<std::string> runnerOptions;
    std::vector<std::string> arguments{};
  };
}

int main()
{
  try
  {
    const auto root = std::filesystem::current_path();
    const std::vector<Scenario> scenarios{
        {"concurrency", "wasi-execution-unsupported", "tests/wasi_unsupported_test.cpp", {}},
        {"process", "wasi-process-unsupported", "tests/process_wasi_unsupported_test.cpp", {}},
        {"files", "wasi-preopen-contract", "tests/wasi/capability_test.cpp", {"--preopen-workspace"}},
        {"files", "wasi-functional", "tests/files_test.cpp", {"--preopen-workspace"}},
        {"network", "wasi-public-consumer", "tests/public_consumer.cpp", {"--require-version=49.0.3"}},
        {"network", "wasi-host-denied", "tests/wasi_cooperative_test.cpp",
            {"--require-version=49.0.3", "--runtime-argument=-S", "--runtime-argument=tcp=y"}, {"denied"}},
        {"network", "wasi-cooperative-loopback", "tests/wasi_cooperative_test.cpp",
            {"--require-version=49.0.3", "--runtime-argument=-S", "--runtime-argument=tcp=y",
             "--runtime-argument=-S", "--runtime-argument=inherit-network=y"}, {"loopback"}},
        {"network", "wasi-p2-host-denies-network", "tests/wasi/p2_socket_contract.c",
            {"--require-version=49.0.3", "--runtime-argument=-S", "--runtime-argument=tcp=y"}, {"denied"}},
        {"network", "wasi-p2-loopback-tcp", "tests/wasi/p2_socket_contract.c",
            {"--require-version=49.0.3", "--runtime-argument=-S", "--runtime-argument=tcp=y",
             "--runtime-argument=-S", "--runtime-argument=inherit-network=y"}, {"loopback"}},
    };
    for (const auto &scenario : scenarios)
    {
      const auto member = root / "domains" / scenario.member;
      const auto parsed = native::parse_native_manifest_file(member / "vix.toml");
      require(parsed.valid(), "native manifest must parse: " + member.string());
      const auto normal = native::configure_native_features(*parsed.value);
      require(normal.valid(), "default native features must validate");
      const auto matches = [&](const auto &test) { return test.name == scenario.name; };
      require(std::none_of(normal.project->tests.begin(), normal.project->tests.end(), matches),
          "WASI runtime scenarios must not enter ordinary host qualification");

      auto selected = *parsed.value;
      selected.enabledFeatures = {"wasi-tests"};
      const auto configured = native::configure_native_features(selected);
      require(configured.valid(), "explicit WASI feature must validate");
      const auto test = std::find_if(configured.project->tests.begin(), configured.project->tests.end(), matches);
      require(test != configured.project->tests.end(), "missing migrated WASI scenario: " + std::string{scenario.name});
      require(test->arguments == scenario.arguments && test->expectedExitCode == 0 && !test->skipExitCode,
          "WASI scenario must preserve actual success/failure, never silently skip");
      require(test->timeout == std::chrono::milliseconds{120000}, "WASI execution must remain bounded");
      const auto target = std::find_if(configured.project->targets.begin(), configured.project->targets.end(),
          [&](const auto &entry) { return entry.name == test->target; });
      require(target != configured.project->targets.end(), "migrated scenario must own a native target");
      require(target->sources == std::vector<std::string>{scenario.source}, "historical scenario source must remain active");
      require(std::filesystem::is_regular_file(member / scenario.source), "historical source must exist");
      require(std::any_of(target->compileRequirements.begin(), target->compileRequirements.end(),
          [](const auto &requirement) { return requirement.options.assertions == true; }),
          "essential WASI assertions must remain active in Release");
      std::vector<std::string> expected{"python3", "-B", "../../tests/WasiFixtureRunner.py"};
      expected.insert(expected.end(), scenario.runnerOptions.begin(), scenario.runnerOptions.end());
      expected.push_back("--");
      require(test->runner == expected, "host runner must preserve WASI capability/version policy");
      const auto executable = member / "build module Ω.wasm";
      expected.push_back(executable.string());
      expected.insert(expected.end(), scenario.arguments.begin(), scenario.arguments.end());
      require(native::make_native_test_arguments(*test, executable) == expected,
          "common Engine must preserve literal runner and artifact argument boundaries");
    }
    const auto standard = native::parse_native_manifest_file(root / "standard/vix.toml");
    require(standard.valid(), "canonical Standard manifest must parse");
    std::size_t argsCases = 0;
    for (const auto &test : standard.value->tests)
      if (test.name.starts_with("wasi-args-"))
      {
        const auto original = std::find_if(standard.value->tests.begin(), standard.value->tests.end(),
            [&](const auto &entry) { return entry.name == test.name.substr(5); });
        require(original != standard.value->tests.end() && original->target == test.target &&
            original->arguments == test.arguments && original->expectedExitCode == test.expectedExitCode,
            "WASI Args must preserve each existing source target, arguments and exact normal status");
        require(test.operatingSystems == std::vector{native::NativeOperatingSystem::wasi} &&
            std::find(original->operatingSystems.begin(), original->operatingSystems.end(), native::NativeOperatingSystem::wasi) ==
                original->operatingSystems.end(), "WASI and native Args runner policies must remain distinct");
        require(test.runner == std::vector<std::string>{"python3", "-B", "../tests/WasiFixtureRunner.py",
            "--require-version", "49.0.3", "--"} && !test.skipExitCode && test.timeout == original->timeout,
            "WASI Args must retain its pinned runtime, deadline and actual exit result");
        ++argsCases;
      }
    require(argsCases == 18, "all eighteen existing Args runtime scenarios require an explicit WASI runner");
    std::cout << "Nine Domain and eighteen Standard Args WASI registrations retain source, runner and status policy\n";
    return 0;
  }
  catch (const std::exception &error)
  {
    std::cerr << error.what() << '\n';
    return 1;
  }
}
