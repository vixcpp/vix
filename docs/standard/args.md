# Args

`<vix/Args.hpp>` and `<vix/standard.hpp>` expose a borrowed view of the arguments supplied to `main`:

```cpp
#include <vix/Args.hpp>

int main(int argc, char **argv)
{
  auto arguments = vix::args(argc, argv);
  auto program = arguments.program();
  for (std::string_view argument : arguments)
  {
    // Use each argument after argv[0].
  }
}
```

`program()` returns `argv[0]`; ordinary indexing and iteration start at `argv[1]`. `size()` counts user arguments, and `empty()` is true when there are none. `argc == 0` gives an empty collection and an empty program view, whether `argv` is null or non-null. `argc == 1` has a program view but no user arguments. Empty strings and whitespace within an argument are preserved. Iteration is a C++20 forward range yielding read-only `std::string_view` values. Individual string views determine their length by scanning the null-terminated argument when accessed.

Construction is O(1), zero-allocation, zero-copy, and does not inspect any array element. The `Arguments` object is trivially copyable and owns nothing. The caller must keep `argv`, its entries, and their null-terminated byte strings valid for the view and every returned `std::string_view`. `argc` must be nonnegative. If `argc > 0`, `argv` must be non-null, and each accessed entry must point to a valid null-terminated byte string. Negative `argc`, positive `argc` with null `argv`, a null entry when accessed, out-of-bounds indexing, and dereferencing or incrementing an end iterator violate the contract. These violations call `std::terminate` in Debug and Release builds. Arbitrary invalid memory cannot be detected.

Mutation of an argument's bytes can change values observed through the view. Replacing a pointer in the original array can change future accesses and may invalidate earlier views. Mutation, reclamation, and concurrent access to the underlying storage require caller synchronization. Do not retain the view or its values past the lifetime of the original argument storage.

The view performs no parsing, encoding conversion, or normalization. Narrow `argv` on Windows does not imply UTF-8; its bytes depend on the C runtime and process launch environment. The implementation is C++20 and independent of Vix domains and external libraries. Native runtime qualification and Android/WASI evidence are recorded in the Args engineering qualification report.
