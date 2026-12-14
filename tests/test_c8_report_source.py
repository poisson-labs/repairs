"""What the package's own source may not hold: an interval, a test or a quantile of its own, or
any word of a model provider (C8.38, C8.44).

Both are read from every `.py` file of the installed package, with `ast` and `tokenize`.
"""

from __future__ import annotations

import ast
import io
import tokenize
from pathlib import Path

import pytest

STATISTICS = ("scipy", "numpy", "statistics")
MATHS = ("erf", "erfc", "erfinv", "NormalDist", "lgamma", "comb", "sqrt")
QUANTILES = (1.64, 1.65, 1.96, 2.58, 0.84, 1.28)

PROVIDERS = ("anthropic", "openai", "google.generativeai", "mistralai", "cohere", "litellm", "langchain", "ollama")
PROVIDER_TEXT = ("anthropic", "openai", "generativelanguage", "aiplatform", "mistral", "cohere", "bedrock", "ollama", "openrouter", "huggingface")


def sources() -> dict[str, str]:
    """Every `.py` file of the installed package, by its path under the package."""
    import poisson_repairs

    root = Path(poisson_repairs.__file__).resolve().parent
    found = {path.relative_to(root).as_posix(): path.read_text(encoding="utf-8") for path in sorted(root.rglob("*.py"))}
    assert "__init__.py" in found and "cli.py" in found
    return found


def has_report(found: dict[str, str]) -> bool:
    return "report.py" in found or "report/__init__.py" in found


def imported(tree: ast.AST) -> list[str]:
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.append(node.module)
    return names


def within(name: str, tops: tuple[str, ...]) -> bool:
    return any(name == top or name.startswith(top + ".") for top in tops)


def own_statistics(source: str) -> list[str]:
    """What in a source file would compute an interval, a test or a quantile of its own: a statistics
    import, a name from the maths of an interval, or a quantile written as a number."""
    tree = ast.parse(source)
    found = [f"import {name}" for name in imported(tree) if within(name, STATISTICS)]
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in MATHS:
            found.append(f"name {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in MATHS:
            found.append(f"attribute {node.attr}")
        elif isinstance(node, ast.alias) and (node.name in MATHS or node.asname in MATHS):
            found.append(f"name {node.name}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in MATHS:
            found.append(f"name {node.name}")
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.NUMBER:
            text = token.string.replace("_", "")
            try:
                value = float(int(text, 0)) if text.lower().startswith(("0x", "0o", "0b")) else abs(complex(text))
            except ValueError:
                continue
            if round(value, 2) in QUANTILES:
                found.append(f"number {token.string}")
    return found


def provider_words(source: str) -> list[str]:
    """What in a source file names a model provider: an import of its library, or its name in the text."""
    found = [f"import {name}" for name in imported(ast.parse(source)) if within(name, PROVIDERS)]
    low = source.lower()
    return found + [f"text {word}" for word in PROVIDER_TEXT if word in low]


# --- the readers themselves -------------------------------------------------------------------------------


@pytest.mark.parametrize(("source", "want"), [
    ("import scipy.stats\n", ["import scipy.stats"]),
    ("from scipy.stats import norm\n", ["import scipy.stats"]),
    ("import numpy as np\n", ["import numpy"]),
    ("from statistics import mean\n", ["import statistics"]),
    ("def f():\n    import statistics\n", ["import statistics"]),
    ("import math\nx = math.sqrt(2)\n", ["attribute sqrt"]),
    ("from math import erf\n", ["name erf"]),
    ("from math import sqrt as root\n", ["name sqrt"]),
    ("from math import comb, lgamma\ny = comb(4, 2)\n", ["name comb", "name comb", "name lgamma"]),
    ("z = 1.96\n", ["number 1.96"]),
    ("z = 1.959963984540054\n", ["number 1.959963984540054"]),
    ("z = -1.6449\n", ["number 1.6449"]),
    ("z = 2.5758\n", ["number 2.5758"]),
    ("z = 0.8416\n", ["number 0.8416"]),
    ("z = 1.2816\n", ["number 1.2816"]),
    ("z = 1.645\n", ["number 1.645"]),
    ("z = 196e-2\n", ["number 196e-2"]),
    ("x = n ** 0.5\ndays = 86400\nw = 30\nlimit = 1.0\nshare = 100 * x\nq = 0.05\n", []),
    ("# z is 1.96 in a comment\nname = 'sqrt of 1.96'\n", []),
    ("import statisticsx\nimport numpyish.core\n", []),
])
def test_c8_38_the_reader_finds_what_it_must_and_nothing_else(source: str, want: list[str]) -> None:
    assert sorted(own_statistics(source)) == sorted(want)


@pytest.mark.parametrize(("source", "want"), [
    ("import anthropic\n", ["import anthropic", "text anthropic"]),
    ("from openai import OpenAI\n", ["import openai", "text openai"]),
    ("import google.generativeai as genai\n", ["import google.generativeai"]),
    ("from langchain.chat_models import x\n", ["import langchain.chat_models"]),
    ("import litellm\n", ["import litellm"]),
    ("URL = 'https://api.OpenAI.com/v1'\n", ["text openai"]),
    ("# ask Bedrock for a link\n", ["text bedrock"]),
    ("host = 'generativelanguage.googleapis.com'\n", ["text generativelanguage"]),
    ("x = 'HuggingFace'\ny = 'OpenRouter'\nz = 'aiplatform'\n", ["text aiplatform", "text huggingface", "text openrouter"]),
    ("import mistralai\n", ["import mistralai", "text mistral"]),
    ("import ollama\n", ["import ollama", "text ollama"]),
    ("import cohere\n", ["import cohere", "text cohere"]),
    ("import json\nurl = 'https://api.github.com'\n", []),
])
def test_c8_44_the_reader_finds_what_it_must_and_nothing_else(source: str, want: list[str]) -> None:
    assert sorted(provider_words(source)) == sorted(want)


# --- the package ------------------------------------------------------------------------------------------


def test_c8_38_the_package_has_no_interval_test_or_quantile_of_its_own() -> None:
    found = sources()
    assert has_report(found), "the package has no report module to read"
    held = {name: own_statistics(source) for name, source in found.items()}
    assert {name: what for name, what in held.items() if what} == {}


def test_c8_38_the_numbers_come_from_prove_by_its_public_names() -> None:
    found = sources()
    assert has_report(found), "the package has no report module to read"
    report = "\n".join(source for name, source in found.items() if name == "report.py" or name.startswith("report/"))
    for name in ("wilson", "fisher_test", "holm", "interval_rd", "mde_two_proportion", "kaplan_meier", "WILSON_LEVEL", "DEFAULT_Q", "POWER"):
        assert name in report, f"{name} is not asked of Prove"
    names = [name for source in found.values() for name in imported(ast.parse(source))]
    prove = sorted({name for name in names if within(name, ("poisson_prove",))})
    assert prove in (["poisson_prove.stats"], ["poisson_prove"], ["poisson_prove", "poisson_prove.stats"]), prove


def test_c8_44_the_package_talks_to_no_model_provider() -> None:
    found = sources()
    assert has_report(found), "the package has no report module to read"
    held = {name: provider_words(source) for name, source in found.items()}
    assert {name: what for name, what in held.items() if what} == {}
