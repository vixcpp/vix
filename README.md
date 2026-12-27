<h1 align="center">Vix.cpp</h1>

<p align="center">
  <strong>A C++ programming platform.</strong>
</p>

<p align="center">
  <a href="https://vixcpp.com">Website</a>
  ·
  <a href="https://vixcpp.com/docs">Documentation</a>
  ·
  <a href="https://registry.vixcpp.com">Registry</a>
  ·
  <a href="https://vixcpp.com/news">News</a>
  ·
  <a href="https://vixcpp.com/downloads">Downloads</a>
</p>

Vix is a C++ programming platform that brings together a set of libraries and a toolchain for native software development. It provides a common programming model for working with system resources, handling errors, and coordinating the execution of operations.

The platform is built on a set of fundamental concepts defined by the Vix Standard. These concepts are used across the different Vix Domains to provide capabilities related to files, processes, networking, concurrency, and communication protocols.

The Toolchain supports program development from project creation through compilation, execution, testing, and distribution. Vix builds upon the C++ language and its existing compilers without imposing a particular application model.

## Getting started

Vix allows developers to write and run a C++ program from a single source file without first creating a project or configuring a build system.

```cpp
#include <vix/Print.hpp>

int main()
{
    vix::print("Hello, World!");
}
```

Save this program in a file named `main.cpp`, then run it:

```sh
vix main.cpp
```

`vix::print` also displays finite standard containers and compound values.
For example, `vix::print(std::vector<int>{1, 2, 3})` writes `[1, 2, 3]`,
while `vix::print(std::optional<int>{42})` writes `optional(42)`. Text is
unquoted at the top level and quoted inside containers. UTF-8 text is emitted
as supplied, without validation or transcoding. Wide, UTF-16, and UTF-32 text
is not supported by this output primitive.

For programs that require multiple source files, libraries, or tests, the Toolchain allows developers to create a project with its own manifest.

```sh
vix new hello
cd hello
vix run
```

Official distributions are available on the [Downloads](https://vixcpp.com/downloads) page. Installation instructions and platform-specific requirements are described in the [official documentation](https://vixcpp.com/docs).

## Programming model

Programs that interact with their environment must handle operations whose outcomes depend on external conditions. A file may be inaccessible, a network connection may be interrupted, and a process may fail to start.

Vix defines common concepts for representing these situations so that the platform's libraries can share the same conventions without each introducing its own model for error handling, resource management, and execution.

### Standard

The Vix Standard defines the semantics of the fundamental concepts used throughout the platform, including results, errors, operation completion, resource ownership, cancellation, and timing constraints.

These concepts are independent of the specific mechanisms employed by operating systems. Their purpose is to maintain consistent semantics when operations are performed across different environments.

### Domains

The Domains apply the concepts defined by the Standard to specific system capabilities. Each Domain has a defined responsibility and can be used independently where its dependencies permit.

| Domain      | Responsibility                                       |
| ----------- | ---------------------------------------------------- |
| Files       | Working with files, paths, and directories.          |
| Process     | Process creation, execution, and supervision.        |
| Network     | Network connections and operations.                  |
| Concurrency | Concurrent execution and coordination of operations. |
| TLS         | Secure and authenticated communication.              |
| HTTP        | Communication based on the HTTP/1.1 protocol.        |

The organization of the Domains allows multiple capabilities to be composed without imposing a particular application architecture.

For example, a file-reading operation explicitly represents its possible failures and resource limits.

```cpp
#include <vix/files/Files.hpp>
#include <vix/Print.hpp>

int main()
{
    using namespace vix::files;

    auto path = Path::from_utf8("message.txt");

    if (!path)
    {
        vix::print(path.error().message());
        return 1;
    }

    auto content = read_utf8(path.value(), ReadLimit{4096});

    if (!content)
    {
        vix::print(content.error().message());
        return 1;
    }

    vix::print(content.value());
}
```

The read limit and error handling are part of the program itself. The developer therefore retains responsibility for decisions concerning the resources used by the application.

## Toolchain

The Vix Toolchain provides the tools needed to create, build, run, and maintain C++ projects. It supports native Vix projects while allowing the integration of projects that use CMake.

Native Vix projects describe their targets, sources, and dependencies in a `vix.toml` manifest. Dependency resolution is recorded in a `vix.lock` file to enable reproducible dependency installation.

```sh
vix new
vix build
vix run
vix test
vix dev
vix fmt
```

The commands and their behavior are described in the Toolchain documentation.

### Diagnostics

The Toolchain organizes compilation, linking, build, and runtime diagnostics to help developers identify the source of a problem in their programs.

The presentation of diagnostics distinguishes primary errors from their technical context. Information needed for further investigation remains accessible through verbose mode.

Each identified diagnostic has a corresponding documentation entry that explains its meaning, the circumstances under which it may occur, and how to resolve the problem.

### Extensions

The Toolchain can be extended through executable plugins. These plugins allow new tools to be developed and made accessible through the `vix` command without incorporating their implementation into the CLI itself.

This mechanism allows the ecosystem to evolve independently of the fundamental responsibilities of the Toolchain.

## Registry

The Vix Registry is the official package distribution service for the Vix ecosystem. It provides developers with a place to publish their libraries, discover packages, and integrate them into their projects.

The Toolchain supports dependencies from both the Registry and Git repositories.

```sh
vix add publisher/package
vix add https://github.com/publisher/library.git
vix install
vix update
```

Dependency resolution distinguishes between the versions requested by a project and the versions actually selected. The lockfile preserves the information necessary to identify the resolved dependencies.

Library authors can also publish their packages using the Toolchain:

```sh
vix publish
```

The Registry is available at [registry.vixcpp.com](https://registry.vixcpp.com).

## Platforms

Vix is designed to operate across different execution environments while accounting for the capabilities and restrictions of each.

| Environment | Target                       |
| ----------- | ---------------------------- |
| Linux       | Native applications          |
| Windows     | Native applications          |
| macOS       | Native applications          |
| Android     | C++ components using the NDK |
| WebAssembly | WASI Preview 2               |

Support for a platform does not necessarily imply that every operation is available on it. Certain capabilities depend on the operating system, process permissions, or resources provided by the execution environment.

The documentation specifies the supported platforms, known limitations, and qualification status of individual capabilities.

## Performance

The performance of Vix is studied through reproducible experiments involving the Toolchain, the libraries, and their use of hardware resources.

Public benchmarks describe the programs used, execution conditions, characteristics of the environment, measurement methods, and results. Conclusions are limited to the conditions under which the experiments were conducted.

Their purpose is to allow developers to evaluate the properties of the platform and independently reproduce the measurements.

## Documentation

The official Vix documentation is available at [vixcpp.com/docs](https://vixcpp.com/docs).

It covers learning the platform, its public interfaces, specifications, Toolchain, and diagnostics. Architectural decisions and engineering work also provide insight into the reasoning behind the current design.

Public documentation is maintained on the official website to avoid duplication and inconsistencies between multiple sources.

## Contributing

Vix is an open-source project to which developers can contribute through code, tests, documentation, research, and issue reports.

Contributions must respect the existing contracts of the platform and include the validation necessary to establish their correctness.

Contribution guidelines are described in [CONTRIBUTING.md](CONTRIBUTING.md).

Security issues must be reported in accordance with the policy defined in [SECURITY.md](SECURITY.md).

## Development

Vix is developed and maintained by [Softadastra](https://softadastra.com).

The development of the platform prioritizes correctness, control over resource usage, simplicity of interfaces, and a thorough understanding of the mechanisms underlying its implementation. Changes are introduced progressively, taking into account their consequences for existing components and the programs that use them.

## License

Vix is distributed under the [MIT License](LICENSE).
