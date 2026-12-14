#!/usr/bin/env python3
"""Keep platform system links explicit in native SDK metadata."""

import importlib.util
from pathlib import Path
import sys


def main() -> None:
    generator = Path(sys.argv[1]) / "cmake/GenerateNativeSdkUsage.py"
    spec = importlib.util.spec_from_file_location("vix_native_sdk_usage_generator", generator)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    classify = module.classify_link_requirement
    components = {"vix::vix_standard": "Standard"}
    assert classify("vix::vix_standard", components, "Windows") == ("requires", "Standard")
    assert classify("Threads::Threads", components, "Windows") == ("system", "Threads::Threads")
    assert classify("ws2_32", components, "Windows") == ("system", "ws2_32")
    assert classify("crypt32", components, "Windows") == ("system", "crypt32")
    assert classify("OpenSSL::SSL", components, "Windows") == ("managed", "OpenSSL::SSL")
    for system_name, requirement in (("Linux", "ws2_32"), ("Darwin", "ws2_32"),
                                     ("Linux", "crypt32"), ("Darwin", "crypt32"),
                                     ("Windows", "unknown_system_library")):
        try:
            classify(requirement, components, system_name)
        except ValueError:
            pass
        else:
            raise AssertionError(f"unqualified system link accepted: {system_name} {requirement}")


if __name__ == "__main__":
    main()
