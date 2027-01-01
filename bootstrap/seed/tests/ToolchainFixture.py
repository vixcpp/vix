"""Select system tools for test fixtures, never for production builds."""

import os
from pathlib import Path
import shutil


def compiler_path(explicit, variable="CXX", fallback=None):
    # Preserve a compiler path as one argument, including spaces. CXX/CC are
    # tool names or paths here, not shell commands or flag lists. Production
    # tool resolution and validation remain exclusively in Engine.
    value = str(explicit) if explicit is not None else os.environ.get(variable)
    if value is None:
        value = fallback or ("cl" if os.name == "nt" else "c++")
    if not value or "\0" in value:
        raise SystemExit(f"fixture {variable} must name one existing compiler")
    path = Path(value)
    found = str(path.absolute()) if path.is_file() else shutil.which(value)
    if found is None:
        raise SystemExit(f"fixture {variable} compiler is unavailable: {value}")
    return Path(found).absolute()
