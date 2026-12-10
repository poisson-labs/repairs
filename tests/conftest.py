"""Shared settings for the collectors' tests.

The whole run has a sealed environment: an empty home folder, no user or system git
configuration, no `GIT_*` variable from the caller, no token, and `GITHUB_API_URL` pointed at a
closed loopback port. A test that wants a GitHub read starts its own stand-in and names it; no
test can reach the real GitHub or any other host.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Iterator

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

#: A loopback address nothing listens on (the discard port). A run that forgets `--offline`, or
#: a collector that ignores the stand-in it was given, fails here and never leaves the machine.
CLOSED = "http://127.0.0.1:9"


@pytest.fixture(autouse=True, scope="session")
def sealed_environment(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    home = tmp_path_factory.mktemp("home")
    with pytest.MonkeyPatch.context() as patch:
        for name in list(os.environ):
            if name.startswith(("GIT_", "GITHUB_", "GH_")) or name in ("SSH_ASKPASS", "PAGER", "LESS"):
                patch.delenv(name)
        patch.setenv("HOME", str(home))
        patch.setenv("XDG_CONFIG_HOME", str(home / "config"))
        patch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        patch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
        patch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
        patch.setenv("GIT_TERMINAL_PROMPT", "0")
        patch.setenv("GITHUB_API_URL", CLOSED)
        yield
