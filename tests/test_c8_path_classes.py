"""Path classes, the pattern matcher and the settings file's two tables (C8.35).

The table is fixed, so the same rows give the same answers on every Python the suite runs on.
"""

from __future__ import annotations

import random

import pytest

import repairs_world as w

DEFAULT_TESTS_CI = ("tests/**", "test/**", "**/test_*.py", "**/*_test.py", "**/*_test.go", "**/conftest.py", ".github/**")
DEFAULT_DOCS = ("docs/**", "**/*.md", "**/*.rst", "LICENSE", "LICENSE.*", "NOTICE", "NOTICE.*")

TABLE = [
    ("README.md", "docs"),
    ("a/b/c.md", "docs"),
    ("docs/fisher_test.md", "docs"),
    ("docs/a/b/notes.txt", "docs"),
    ("a/b/index.rst", "docs"),
    ("LICENSE", "docs"),
    ("LICENSE.txt", "docs"),
    ("NOTICE", "docs"),
    ("NOTICE.md", "docs"),
    ("tests/a/b/c.py", "tests_ci"),
    ("tests/README.md", "tests_ci"),
    ("test/data.json", "tests_ci"),
    ("pkg/test_x.py", "tests_ci"),
    ("test_x.py", "tests_ci"),
    ("pkg/x_test.py", "tests_ci"),
    ("pkg/deep/x_test.go", "tests_ci"),
    ("conftest.py", "tests_ci"),
    ("pkg/conftest.py", "tests_ci"),
    (".github/workflows/ci.yml", "tests_ci"),
    (".github/CODEOWNERS", "tests_ci"),
    ("README.MD", "product"),
    ("src/a.py", "product"),
    ("src/LICENSE", "product"),
    ("src/NOTICE.txt", "product"),
    ("latest_test.txt", "product"),
    ("pkg/x_test.rb", "product"),
    ("pkg/test_x.pyc", "product"),
    ("pkg/Test_x.py", "product"),
    ("mytests/a.py", "product"),
    ("src/tests/a.py", "product"),
    ("src/docs/a.txt", "product"),
    ("github/workflows/ci.yml", "product"),
    ("LICENSES", "product"),
    ("contest.py", "product"),
    ("a/b/c.mdx", "product"),
    ("pyproject.toml", "product"),
    ("src/naïve dir/a b.py", "product"),
    ("src/naïve dir/notes.md", "docs"),
]


@pytest.mark.parametrize(("path", "cls"), TABLE, ids=[row[0] for row in TABLE])
def test_c8_35_the_default_rules_give_each_path_its_class(path: str, cls: str) -> None:
    c = w.pkg()
    assert c.path_class(path, rules=c.DEFAULT_RULES) == cls


def test_c8_35_the_default_rules_are_the_stated_lists() -> None:
    c = w.pkg()
    assert c.DEFAULT_RULES == c.PathRules(ignore=(), tests_ci=DEFAULT_TESTS_CI, docs=DEFAULT_DOCS)
    assert c.DEFAULT_RULES.ignore == ()
    assert c.DEFAULT_RULES.tests_ci == DEFAULT_TESTS_CI
    assert c.DEFAULT_RULES.docs == DEFAULT_DOCS


def test_c8_35_ignore_is_tried_first_and_gives_none() -> None:
    c = w.pkg()
    rules = c.PathRules(ignore=("uv.lock", "vendor/**", "**/*.md"), tests_ci=DEFAULT_TESTS_CI, docs=DEFAULT_DOCS)
    assert c.path_class("uv.lock", rules=rules) is None
    assert c.path_class("vendor/lib/tests/test_x.py", rules=rules) is None
    assert c.path_class("tests/README.md", rules=rules) is None
    assert c.path_class("README.md", rules=rules) is None
    assert c.path_class("pkg/uv.lock", rules=rules) == "product"
    assert c.path_class("tests/test_x.py", rules=rules) == "tests_ci"
    assert c.path_class("docs/guide.rst", rules=rules) == "docs"


def test_c8_35_tests_ci_wins_over_docs() -> None:
    c = w.pkg()
    rules = c.PathRules(ignore=(), tests_ci=("shared/**",), docs=("shared/**", "**/*.txt"))
    assert c.path_class("shared/notes.txt", rules=rules) == "tests_ci"
    assert c.path_class("other/notes.txt", rules=rules) == "docs"
    assert c.path_class("tests/README.md", rules=c.DEFAULT_RULES) == "tests_ci"


MATCHES = [
    ("**/*.md", "README.md", True),
    ("**/*.md", "a/b/c.md", True),
    ("**/*.md", "a/b/c.mdx", False),
    ("tests/**", "tests/a/b/c.py", True),
    ("tests/**", "src/tests/a.py", False),
    ("LICENSE", "LICENSE", True),
    ("LICENSE", "src/LICENSE", False),
    ("LICENSE", "license", False),
    ("src/*.py", "src/a.py", True),
    ("src/*.py", "src/.py", True),
    ("src/*.py", "src/a/b.py", False),
    ("src/*", "src/a/b", False),
    ("*.py", "a.py", True),
    ("*.py", "src/a.py", False),
    ("a?c", "abc", True),
    ("a?c", "ac", False),
    ("a?c", "abbc", False),
    ("a?c", "a/c", False),
    ("a/**/z", "a/z", True),
    ("a/**/z", "a/b/z", True),
    ("a/**/z", "a/b/c/d/z", True),
    ("a/**/z", "a/b/zz", False),
    ("a/**/z", "b/a/z", False),
    ("**", "anything/at/all", True),
    ("**/x/**", "x", True),
    ("**/x/**", "a/x/b/c", True),
    ("**/x/**", "a/xx/b", False),
    ("[ab].txt", "a.txt", False),
    ("[ab].txt", "[ab].txt", True),
    ("a+b.(txt)", "a+b.(txt)", True),
    ("a+b.(txt)", "aab.txt", False),
    ("a.b", "axb", False),
    ("x*y*z", "xyz", True),
    ("x*y*z", "x12y34z", True),
    ("x*y*z", "x12z34y", False),
    ("Docs/**", "docs/a", False),
]


@pytest.mark.parametrize(("pattern", "path", "expected"), MATCHES, ids=[f"{p} ~ {q}" for p, q, _ in MATCHES])
def test_c8_35_a_pattern_matches_whole_paths_part_by_part(pattern: str, path: str, expected: bool) -> None:
    c = w.pkg()
    rules = c.PathRules(ignore=(pattern,), tests_ci=(), docs=())
    assert (c.path_class(path, rules=rules) is None) is expected


def part_matches(pattern: str, text: str) -> bool:
    """One part against one part: `*` is any run of characters, `?` is exactly one."""
    reach = {0}
    for sign in pattern:
        if sign == "*":
            reach = {j for i in reach for j in range(i, len(text) + 1)}
        elif sign == "?":
            reach = {i + 1 for i in reach if i < len(text)}
        else:
            reach = {i + 1 for i in reach if i < len(text) and text[i] == sign}
    return len(text) in reach


def whole_matches(pattern: str, path: str) -> bool:
    """The stated rule, written a second way: `**` as a whole part is any run of whole parts."""
    reach = {0}
    parts = path.split("/")
    for piece in pattern.split("/"):
        if piece == "**":
            reach = {j for i in reach for j in range(i, len(parts) + 1)}
        else:
            reach = {i + 1 for i in reach if i < len(parts) and part_matches(piece, parts[i])}
    return len(parts) in reach


def test_c8_35_a_generated_set_of_patterns_and_paths_agrees_with_the_stated_rule() -> None:
    c = w.pkg()
    rng = random.Random(20261208)
    pieces = ["a", "b", "ab", "ba", "a.b", "*", "**", "?", "a*", "*b", "a?", "?b", "*.b", "a*b", "**a", "***"]
    names = ["a", "b", "ab", "ba", "a.b", "aab", "abb", "bab", ".b", "A"]
    seen = {True: 0, False: 0}
    for _ in range(4000):
        pattern = "/".join(rng.choice(pieces) for _ in range(rng.randint(1, 4)))
        path = "/".join(rng.choice(names) for _ in range(rng.randint(1, 4)))
        expected = whole_matches(pattern, path)
        seen[expected] += 1
        rules = c.PathRules(ignore=(), tests_ci=(), docs=(pattern,))
        assert c.path_class(path, rules=rules) == ("docs" if expected else "product"), (pattern, path)
    assert min(seen.values()) > 150, seen


# --- the settings file ------------------------------------------------------------------------------


def test_c8_35_no_file_gives_the_defaults() -> None:
    c = w.pkg()
    assert c.load_rules(None) == c.DEFAULT_RULES
    assert c.load_rules("") == c.DEFAULT_RULES
    assert c.load_rules(b"") == c.DEFAULT_RULES


def test_c8_35_a_given_key_replaces_its_list_whole_and_an_absent_key_keeps_the_default() -> None:
    c = w.pkg()
    text = '[paths]\ntests_ci = ["checks/**"]\n'
    rules = c.load_rules(text)
    assert rules == c.PathRules(ignore=(), tests_ci=("checks/**",), docs=DEFAULT_DOCS)
    assert c.path_class("tests/test_x.py", rules=rules) == "product"
    assert c.path_class("checks/x.py", rules=rules) == "tests_ci"
    assert c.load_rules(text.encode("utf-8")) == rules


def test_c8_35_every_key_may_be_given() -> None:
    c = w.pkg()
    text = (
        '[paths]\nignore = ["uv.lock", "vendor/**"]\ntests_ci = ["tests/**", "**/*.test.ts"]\n'
        'docs = ["docs/**", "**/*.md"]\n\n[releases]\ntag = "v[0-9]+(\\\\.[0-9]+){1,3}"\n'
    )
    assert c.load_rules(text) == c.PathRules(
        ignore=("uv.lock", "vendor/**"), tests_ci=("tests/**", "**/*.test.ts"), docs=("docs/**", "**/*.md"),
    )


def test_c8_35_an_empty_list_empties_the_class() -> None:
    c = w.pkg()
    rules = c.load_rules("[paths]\ndocs = []\n")
    assert rules == c.PathRules(ignore=(), tests_ci=DEFAULT_TESTS_CI, docs=())
    assert c.path_class("README.md", rules=rules) == "product"


def test_c8_35_any_other_table_is_passed_over() -> None:
    c = w.pkg()
    text = (
        'title = "kept by someone else"\n\n[report]\nwindow_days = 30\nanything = ["at", "all"]\n\n'
        '[[process_change]]\nname = "x"\n\n[paths]\nignore = ["gen/**"]\n'
    )
    assert c.load_rules(text) == c.PathRules(ignore=("gen/**",), tests_ci=DEFAULT_TESTS_CI, docs=DEFAULT_DOCS)


REFUSED = {
    "a product key": '[paths]\nproduct = ["src/**"]\n',
    "an unknown key in paths": '[paths]\ngenerated = ["gen/**"]\n',
    "an unknown key in releases": '[releases]\ntag = "v[0-9]+"\nbranch = "main"\n',
    "an empty pattern": '[paths]\nignore = [""]\n',
    "a pattern that starts with a slash": '[paths]\ndocs = ["/docs/**"]\n',
    "a pattern with an empty part": '[paths]\ntests_ci = ["tests//x"]\n',
    "a pattern that ends with a slash": '[paths]\ntests_ci = ["tests/"]\n',
    "a tag that does not compile": '[releases]\ntag = "v[0-9"\n',
    "a tag that is not a text": "[releases]\ntag = 3\n",
    "a list that is a text": '[paths]\nignore = "vendor/**"\n',
    "a list that holds a number": "[paths]\nignore = [3]\n",
    "paths that is not a table": "paths = 3\n",
    "releases that is not a table": 'releases = ["v1"]\n',
    "text that is not TOML": "[paths\nignore = [\n",
    "bytes that are not UTF-8": b'[paths]\nignore = ["\xff"]\n',
}


@pytest.mark.parametrize("text", list(REFUSED.values()), ids=list(REFUSED))
def test_c8_35_a_file_that_breaks_the_rules_is_refused(text: str | bytes) -> None:
    c = w.pkg()
    reason, _ = w.reason_of(lambda: c.load_rules(text))
    assert reason == "config"
