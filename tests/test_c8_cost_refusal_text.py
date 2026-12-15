"""A price table `cost` refuses is refused in fixed text: one line that holds nothing the file
holds. A model's id is private, and a quoted TOML key can hold a path or a line end."""

from __future__ import annotations

from pathlib import Path

import pytest

import repairs_local as lv

S = [lv.sid(n) for n in range(4)]
GOOD = {"input": "15.0", "output": "75.0", "cache_read": "1.5", "cache_write": "18.75"}
BAD_PRICES = "the prices file's prices is not a table of one table per model."
BAD_PRICE_KEYS = "the prices file holds a model's table that does not have exactly the four prices: input, output, cache_read and cache_write."
BAD_PRICE = "the prices file holds a price that is not a finite number of 0 or more."


def table(model: str, values: dict[str, str]) -> str:
    return f"[prices.{model}]\n" + "".join(f"{key} = {value}\n" for key, value in values.items())


def refuse(tmp_path: Path, prices: str) -> str:
    made = lv.Case(tmp_path)
    number = made.land()["pr"]
    made.tag("v0.1.0", 0)
    made.log(S[1], pulls=[lv.ref("acme/shop", number)], models={lv.OPUS: (1_000_000, 0, 0, 0)})
    config = made.folder / "prices.toml"
    config.write_text(prices, encoding="utf-8")
    args = made.args()
    before = lv.names_of(made.folder)
    done = lv.run("cost", *args, "--config", config, cwd=made.folder)
    sentence = lv.refused(done)
    assert lv.names_of(made.folder) == before, "nothing is written"
    return sentence


CASES = {
    "a model named as a path, a key missing": (table('"/Users/alice/secret"', {k: v for k, v in GOOD.items() if k != "input"}), BAD_PRICE_KEYS),
    "a model named over two lines": (table('"first\\nsecond"', {**GOOD, "batch": "1"}), BAD_PRICE_KEYS),
    "a key that is a path": (table('"claude-fable-5-2"', {**GOOD, '"/Users/alice/secret"': "1"}), BAD_PRICE_KEYS),
    "a key over two lines": (table('"claude-fable-5-2"', {**GOOD, '"first\\nsecond"': "1"}), BAD_PRICE_KEYS),
    "a bad value under a model named as a path": (table('"/Users/alice/secret"', {**GOOD, "output": "-1"}), BAD_PRICE),
    "a value that is a text holding a path": (table('"claude-fable-5-2"', {**GOOD, "output": '"/Users/alice/secret"'}), BAD_PRICE),
    "a model that is a value, not a table": ('[prices]\n"/Users/alice/secret" = 1\n', BAD_PRICES),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_a_refused_price_table_is_one_fixed_line_that_holds_nothing_of_the_file(tmp_path: Path, name: str) -> None:
    prices, expected = CASES[name]
    sentence = refuse(tmp_path, prices)
    assert sentence == expected
    for part in ("alice", "secret", "/", "first", "second", "claude-fable-5-2", "batch"):
        assert part not in sentence, part
