"""The README says which Python the install needs before the lines that install it (C8.169)."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_c8_169_the_python_it_needs_stands_above_the_install_lines() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    section = text.split("\n## Install\n", 1)[1].split("\n## ", 1)[0]
    above, _, _ = section.partition("    python3 -m venv")
    said = re.sub(r"\s+", " ", above).strip()
    assert said == (
        "Repairs needs Python 3.11 or later, and the one that macOS ships is older: its pip answers "
        '"from versions: none" and does not say why.'
    )
    needs = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["requires-python"]
    assert needs == ">=3.11"
