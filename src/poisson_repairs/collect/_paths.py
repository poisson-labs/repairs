"""Path classes: the three lists of patterns, the matcher and the settings file's two tables."""

from __future__ import annotations

import functools
import re
import tomllib
from dataclasses import dataclass
from typing import Any

from ._records import CONFIG, CONFIG_TABLES, CollectError

#: The release tag pattern when the settings file sets none: final versions only.
DEFAULT_TAG = r"v[0-9]+(\.[0-9]+){1,3}"

SETTINGS_PATH = ".poisson/repairs.toml"

_PATHS_KEYS = ("ignore", "tests_ci", "docs")
_RELEASES_KEYS = ("tag",)

#: Every table of the settings file: `[paths]` and `[releases]` are read here, `[report]` and
#: `[[process_change]]` by the report. Nothing else is read from that file by any command.
SETTINGS_TABLES = frozenset({"paths", "releases", "report", "process_change"})


def pattern_is_valid(pattern: object) -> bool:
    """A pattern is a text that is not empty, does not start with `/` and has no empty part."""
    return (
        isinstance(pattern, str)
        and pattern != ""
        and not pattern.startswith("/")
        and "" not in pattern.split("/")
    )


def _patterns(value: object, name: str) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise TypeError(f"{name} is not a tuple of patterns")
    for pattern in value:
        if not isinstance(pattern, str):
            raise TypeError(f"{name} holds something that is not a text")
        if not pattern_is_valid(pattern):
            raise CollectError(CONFIG, reason="config")
    return value


@dataclass(frozen=True, kw_only=True)
class PathRules:
    """The patterns of the three classes that have lists. A path none matches is `product`."""

    ignore: tuple[str, ...]
    tests_ci: tuple[str, ...]
    docs: tuple[str, ...]

    def __post_init__(self) -> None:
        for name in _PATHS_KEYS:
            _patterns(getattr(self, name), name)


DEFAULT_RULES = PathRules(
    ignore=(),
    tests_ci=(
        "tests/**",
        "test/**",
        "**/test_*.py",
        "**/*_test.py",
        "**/*_test.go",
        "**/conftest.py",
        ".github/**",
    ),
    docs=("docs/**", "**/*.md", "**/*.rst", "LICENSE", "LICENSE.*", "NOTICE", "NOTICE.*"),
)


# --- the matcher --------------------------------------------------------------------------------
#
# Pattern and path are split on `/`. A part that is exactly `**` matches zero or more whole parts.
# In any other part `*` matches zero or more characters and `?` exactly one; every other character
# matches itself, with case. There are no character classes and no escapes. The same on every
# Python: no use of fnmatch, glob or pathlib.


@functools.lru_cache(maxsize=4096)
def _compiled(pattern: str) -> tuple[re.Pattern[str] | None, ...]:
    pieces: list[re.Pattern[str] | None] = []
    for part in pattern.split("/"):
        if part == "**":
            pieces.append(None)
            continue
        text = "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in part)
        pieces.append(re.compile(text, re.DOTALL))
    return tuple(pieces)


def matches(pattern: str, path: str) -> bool:
    """Whether `pattern` matches the whole of `path`."""
    parts = path.split("/")
    reach = {0}
    for piece in _compiled(pattern):
        if piece is None:
            reach = set(range(min(reach), len(parts) + 1))
        else:
            reach = {i + 1 for i in reach if i < len(parts) and piece.fullmatch(parts[i])}
        if not reach:
            return False
    return len(parts) in reach


def path_class(path: str, *, rules: PathRules) -> str | None:
    """`"product"`, `"tests_ci"`, `"docs"`, or None for an ignored path. `ignore` is tried
    first, then `tests_ci`, then `docs`."""
    if not isinstance(path, str):
        raise TypeError("path is not a text")
    if not isinstance(rules, PathRules):
        raise TypeError("rules is not a PathRules")
    if any(matches(pattern, path) for pattern in rules.ignore):
        return None
    if any(matches(pattern, path) for pattern in rules.tests_ci):
        return "tests_ci"
    if any(matches(pattern, path) for pattern in rules.docs):
        return "docs"
    return "product"


# --- the settings file --------------------------------------------------------------------------


def _refuse() -> CollectError:
    return CollectError(CONFIG, reason="config")


def load_settings(text: str | bytes | None) -> tuple[PathRules, re.Pattern[str]]:
    """The path rules and the compiled release tag pattern a settings file gives."""
    if text is None:
        return DEFAULT_RULES, re.compile(DEFAULT_TAG)
    if isinstance(text, bytes):
        try:
            text = text.decode("utf-8")
        except UnicodeDecodeError:
            raise _refuse() from None
    if not isinstance(text, str):
        raise TypeError("text is not a text, bytes or None")
    try:
        data: dict[str, Any] = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError, RecursionError):
        raise _refuse() from None

    lists = {name: getattr(DEFAULT_RULES, name) for name in _PATHS_KEYS}
    if "paths" in data:
        table = data["paths"]
        if not isinstance(table, dict) or any(key not in _PATHS_KEYS for key in table):
            raise _refuse()
        for key, value in table.items():
            if not isinstance(value, list) or not all(pattern_is_valid(p) for p in value):
                raise _refuse()
            lists[key] = tuple(value)

    tag = DEFAULT_TAG
    if "releases" in data:
        table = data["releases"]
        if not isinstance(table, dict) or any(key not in _RELEASES_KEYS for key in table):
            raise _refuse()
        if "tag" in table:
            tag = table["tag"]
            if not isinstance(tag, str):
                raise _refuse()
    try:
        compiled = re.compile(tag)
    except (re.error, OverflowError, RecursionError, ValueError):
        raise _refuse() from None
    return PathRules(**lists), compiled


def check_tables(text: bytes | None) -> None:
    """Refuse (`config`) a settings file with a key or a table at its top level that is none of
    `SETTINGS_TABLES`: a misspelled table, or a key written outside its table, would otherwise
    leave a default in force with nothing said. The loaders themselves pass over a table they
    do not own; this is the one check every command that reads the branch makes, once. A file
    that is not UTF-8 TOML is left to `load_settings`, which refuses it."""
    if text is None:
        return
    try:
        data = tomllib.loads(text.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError, RecursionError):
        return
    if not SETTINGS_TABLES.issuperset(data):
        raise CollectError(CONFIG_TABLES, reason="config")


def load_rules(text: str | bytes | None) -> PathRules:
    """The `PathRules` a settings file's text or bytes gives; None, for no file, gives
    `DEFAULT_RULES`. Only `[paths]` and `[releases]` are read; every other table is left to the
    module that owns it."""
    return load_settings(text)[0]
