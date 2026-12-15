"""A session's cost, row by row: the cost record first, then the price table, a floor where
either is partial; and the price tables that are refused (C8.73)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_local as lv

S = [lv.sid(n) for n in range(20)]

#: Dollars per million tokens. One million of each count costs input + output + cache_read + cache_write.
PRICES = """[prices."claude-opus-5-5"]
input = 15.0
output = 75.0
cache_read = 1.5
cache_write = 18.75

[prices."claude-sonnet-5-5"]
input = 3
output = 15
cache_read = 0.3
cache_write = 3.75
"""
MILLION = 1_000_000


def one_release(tmp_path: Path, sessions: list[dict[str, Any]], *, prices: str | None = PRICES, records: int = 0) -> tuple[lv.Case, dict[str, Any]]:
    """One release whose one landing every given session links. Returns the case and its row."""
    made = lv.Case(tmp_path)
    number = made.land()["pr"]
    made.tag("v0.1.0", 0)
    for index, fields in enumerate(sessions):
        made.log(S[index + 1], pulls=[lv.ref("acme/shop", number)], **fields)
    for _ in range(records):
        made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", number)])
    more: list[Any] = []
    if prices is not None:
        config = made.folder / "repairs.toml"
        config.write_text(prices, encoding="utf-8")
        more = ["--config", config]
    doc = made.cost(*more)
    (row,) = doc["releases"]
    assert tuple(sorted(row)) == lv.RELEASE_KEYS
    return made, row


def basis(row: dict[str, Any]) -> tuple[int, int, int, int, int]:
    return row["sessions"], row["by_cost_record"], row["by_price_table"], row["partly_priced"], row["unpriced"]


# --- the five rows ---------------------------------------------------------------------------------------------------


def test_c8_73_a_full_cost_record_is_the_cost(tmp_path: Path) -> None:
    _, row = one_release(tmp_path, [{"cost_usd": 12.34, "cost_covers": "all", "models": {lv.OPUS: (MILLION, MILLION, 0, 0)}}])
    assert basis(row) == (1, 1, 0, 0, 0)
    assert (row["usd"], row["at_least"]) == (12.34, False)


def test_c8_73_a_full_cost_record_wins_over_the_price_table(tmp_path: Path) -> None:
    # Priced by the table these tokens would cost $90.00; the cost record says $1.25.
    _, row = one_release(tmp_path, [{"cost_usd": 1.25, "cost_covers": "all", "models": {lv.OPUS: (MILLION, MILLION, 0, 0)}}])
    assert (row["usd"], basis(row)) == (1.25, (1, 1, 0, 0, 0))
    # And with no model of its own in the table at all.
    _, row = one_release(tmp_path, [{"cost_usd": 1.25, "cost_covers": "all", "models": {"some-other-model": (MILLION, MILLION, 0, 0)}}])
    assert (row["usd"], basis(row), row["at_least"]) == (1.25, (1, 1, 0, 0, 0), False)


def test_c8_73_a_cost_record_of_zero_is_a_cost(tmp_path: Path) -> None:
    _, row = one_release(tmp_path, [{"cost_usd": 0.0, "cost_covers": "all", "models": {lv.OPUS: (MILLION, MILLION, 0, 0)}}])
    assert (row["usd"], basis(row), row["at_least"]) == (0.0, (1, 1, 0, 0, 0), False)


def test_c8_73_a_partial_cost_record_is_a_floor(tmp_path: Path) -> None:
    _, row = one_release(tmp_path, [{"cost_usd": 12.34, "cost_covers": "part", "models": {lv.OPUS: (MILLION, MILLION, 0, 0)}}])
    assert basis(row) == (1, 1, 0, 1, 0)
    assert (row["usd"], row["at_least"]) == (12.34, True)


def test_c8_73_with_no_cost_record_the_price_table_prices_every_token_count(tmp_path: Path) -> None:
    _, row = one_release(tmp_path, [{"models": {lv.OPUS: (2 * MILLION, 3 * MILLION, 4 * MILLION, 8 * MILLION)}}])
    assert basis(row) == (1, 0, 1, 0, 0)
    assert row["usd"] == 2 * 15.0 + 3 * 75.0 + 4 * 1.5 + 8 * 18.75 == 411.0
    assert row["at_least"] is False


def test_c8_73_each_count_has_its_own_price(tmp_path: Path) -> None:
    for place, price in enumerate((15.0, 75.0, 1.5, 18.75)):
        counts = [0, 0, 0, 0]
        counts[place] = 2 * MILLION
        _, row = one_release(tmp_path, [{"models": {lv.OPUS: tuple(counts)}}])
        assert row["usd"] == 2 * price, place


def test_c8_73_the_price_is_per_million_tokens_and_the_sum_is_over_models(tmp_path: Path) -> None:
    models = {lv.OPUS: lv.tokens(7, 120_000, 40_000, 2_000_000, 80_000), lv.SONNET: lv.tokens(3, 500_000, 100_000, 0, 0)}
    _, row = one_release(tmp_path, [{"models": models}])
    opus = 0.12 * 15.0 + 0.04 * 75.0 + 2 * 1.5 + 0.08 * 18.75  # 1.80 + 3.00 + 3.00 + 1.50
    sonnet = 0.5 * 3 + 0.1 * 15  # 1.50 + 1.50
    assert row["usd"] == round(opus + sonnet, 2) == 12.3
    assert basis(row) == (1, 0, 1, 0, 0) and row["at_least"] is False


def test_c8_73_a_session_with_a_model_missing_from_the_table_is_priced_on_the_rest(tmp_path: Path) -> None:
    models = {lv.OPUS: (MILLION, 0, 0, 0), lv.HAIKU: (900 * MILLION, 900 * MILLION, 0, 0)}
    _, row = one_release(tmp_path, [{"models": models}])
    assert basis(row) == (1, 0, 1, 1, 0)
    assert (row["usd"], row["at_least"]) == (15.0, True)


def test_c8_73_a_session_with_no_model_in_the_table_is_unpriced(tmp_path: Path) -> None:
    _, row = one_release(tmp_path, [{"models": {lv.HAIKU: (MILLION, MILLION, 0, 0)}}])
    assert basis(row) == (1, 0, 0, 0, 1)
    assert (row["usd"], row["at_least"]) == (0.0, True)


def test_c8_73_with_no_price_table_a_session_with_no_cost_record_is_unpriced(tmp_path: Path) -> None:
    sessions = [{"models": {lv.OPUS: (MILLION, MILLION, 0, 0)}}, {"cost_usd": 2.5, "cost_covers": "all"}]
    made, row = one_release(tmp_path, sessions, prices=None)
    assert not (made.folder / ".poisson").exists(), "no settings file under the folder the command ran in"
    assert basis(row) == (2, 1, 0, 0, 1)
    assert (row["usd"], row["at_least"]) == (2.5, True)
    # A settings file that holds no price table is the same.
    _, row = one_release(tmp_path, sessions, prices='[report]\nwindow_days = 30\n\n[paths]\nignore = ["vendor/**"]\n')
    assert basis(row) == (2, 1, 0, 0, 1) and row["usd"] == 2.5


def test_c8_73_a_record_with_no_log_is_unpriced(tmp_path: Path) -> None:
    _, row = one_release(tmp_path, [{"cost_usd": 4.0, "cost_covers": "all"}], records=2)
    assert basis(row) == (3, 1, 0, 0, 2)
    assert (row["usd"], row["at_least"]) == (4.0, True)


def test_c8_73_a_log_with_no_counted_message_and_no_cost_record_is_unpriced(tmp_path: Path) -> None:
    _, row = one_release(tmp_path, [{}])
    assert basis(row) == (1, 0, 0, 0, 1) and (row["usd"], row["at_least"]) == (0.0, True)


def test_c8_73_every_row_at_once(tmp_path: Path) -> None:
    sessions = [
        {"cost_usd": 100.0, "cost_covers": "all", "models": {lv.OPUS: (MILLION, 0, 0, 0)}},
        {"cost_usd": 20.0, "cost_covers": "part"},
        {"models": {lv.SONNET: (MILLION, 0, 0, 0)}},  # $3.00
        {"models": {lv.SONNET: (0, 0, MILLION, 0), lv.HAIKU: (MILLION, 0, 0, 0)}},  # $0.30, partly
        {"models": {lv.HAIKU: (MILLION, 0, 0, 0)}},
    ]
    _, row = one_release(tmp_path, sessions, records=1)
    assert basis(row) == (6, 2, 2, 2, 2)
    assert (row["usd"], row["at_least"]) == (123.3, True)


def test_c8_73_only_fully_priced_sessions_leave_the_figure_exact(tmp_path: Path) -> None:
    exact = [{"cost_usd": 100.0, "cost_covers": "all"}, {"models": {lv.SONNET: (MILLION, 0, 0, 0)}}]
    _, row = one_release(tmp_path, exact)
    assert (row["usd"], row["at_least"], basis(row)) == (103.0, False, (2, 1, 1, 0, 0))
    for extra in ({"cost_usd": 1.0, "cost_covers": "part"}, {"models": {lv.SONNET: (MILLION, 0, 0, 0), lv.HAIKU: (1, 0, 0, 0)}}, {"models": {lv.HAIKU: (1, 0, 0, 0)}}):
        _, row = one_release(tmp_path, [*exact, extra])
        assert row["at_least"] is True, extra


def test_c8_73_usd_is_rounded_to_the_cent(tmp_path: Path) -> None:
    _, row = one_release(tmp_path, [{"cost_usd": 1.004, "cost_covers": "all"}, {"cost_usd": 2.003, "cost_covers": "all"}])
    assert row["usd"] == 3.01, "the sum is rounded, not each session"
    _, row = one_release(tmp_path, [{"models": {lv.OPUS: (1234, 0, 0, 0)}}])  # $0.01851
    assert row["usd"] == 0.02


def test_c8_73_the_prices_file_defaults_to_the_one_beside_the_sessions_file_and_never_the_checkouts_settings(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    number = made.land()["pr"]
    made.tag("v0.1.0", 0)
    made.log(S[1], pulls=[lv.ref("acme/shop", number)], models={lv.OPUS: (MILLION, 0, 0, 0)})
    here = tmp_path / "a-working-folder"
    (here / ".poisson").mkdir(parents=True)
    (here / ".poisson" / "repairs.toml").write_text(PRICES, encoding="utf-8")
    bare = made.cost(cwd=here)["releases"][0]
    assert (bare["usd"], basis(bare)) == (0.0, (1, 0, 0, 0, 1)), "the settings file of the folder it runs in is not read"
    home = tmp_path / "a-home"
    (home / ".poisson" / "repairs").mkdir(parents=True)
    (home / ".poisson" / "repairs" / "prices.toml").write_text(PRICES, encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HOME", str(home))
        patch.setenv("USERPROFILE", str(home))
        priced = made.cost(cwd=here)["releases"][0]
    assert (priced["usd"], basis(priced)) == (15.0, (1, 0, 1, 0, 0))


# --- price tables that are refused ----------------------------------------------------------------------------------------

GOOD = {"input": "15.0", "output": "75.0", "cache_read": "1.5", "cache_write": "18.75"}
BAD_PRICE_KEYS = "the prices file holds a model's table that does not have exactly the four prices: input, output, cache_read and cache_write."
BAD_PRICE = "the prices file holds a price that is not a finite number of 0 or more."


def table(model: str, values: dict[str, str]) -> str:
    return f'[prices."{model}"]\n' + "".join(f"{key} = {value}\n" for key, value in values.items())


def refuse(tmp_path: Path, prices: str, *, out: bool = True) -> str:
    made = lv.Case(tmp_path)
    number = made.land()["pr"]
    made.tag("v0.1.0", 0)
    made.log(S[1], pulls=[lv.ref("acme/shop", number)], models={"claude-fable-5-2": (MILLION, 0, 0, 0), lv.OPUS: (MILLION, 0, 0, 0)})
    config = made.folder / "repairs.toml"
    config.write_text(prices, encoding="utf-8")
    target = made.folder / "cost.json"
    target.write_text("the old file\n")
    args = made.args()
    before = lv.names_of(made.folder)
    done = lv.run("cost", *args, "--config", config, *(["--out", target] if out else []), cwd=made.folder)
    sentence = lv.refused(done)
    assert target.read_text() == "the old file\n" and lv.names_of(made.folder) == before, "nothing is written"
    return sentence


BAD_TABLES = [
    ("a missing key", {key: value for key, value in GOOD.items() if key != "cache_read"}, "cache_read"),
    ("another missing key", {key: value for key, value in GOOD.items() if key != "input"}, "input"),
    ("an extra key", {**GOOD, "batch": "7.5"}, "batch"),
    ("a negative value", {**GOOD, "output": "-75.0"}, "output"),
    ("a negative whole number", {**GOOD, "input": "-1"}, "input"),
    ("a bool", {**GOOD, "cache_write": "true"}, "cache_write"),
    ("false", {**GOOD, "cache_read": "false"}, "cache_read"),
    ("inf", {**GOOD, "output": "inf"}, "output"),
    ("+inf", {**GOOD, "input": "+inf"}, "input"),
    ("nan", {**GOOD, "cache_read": "nan"}, "cache_read"),
    ("a text", {**GOOD, "input": '"15.0"'}, "input"),
    ("a list", {**GOOD, "output": "[75.0]"}, "output"),
]


@pytest.mark.parametrize("name, values, key", BAD_TABLES, ids=[name for name, _, _ in BAD_TABLES])
def test_c8_73_a_bad_price_table_is_refused_in_fixed_text_naming_no_model_and_no_key_of_the_file(tmp_path: Path, name: str, values: dict[str, str], key: str) -> None:
    for out in (True, False):
        sentence = refuse(tmp_path, table(lv.OPUS, GOOD) + "\n" + table("claude-fable-5-2", values), out=out)
        assert "claude-fable-5-2" not in sentence and lv.OPUS not in sentence, sentence
        assert sentence in (BAD_PRICE_KEYS, BAD_PRICE) and (key in GOOD or key not in sentence), sentence


def test_c8_73_a_price_of_zero_and_a_whole_number_are_taken(tmp_path: Path) -> None:
    prices = table(lv.OPUS, {"input": "0", "output": "0.0", "cache_read": "2", "cache_write": "0"})
    _, row = one_release(tmp_path, [{"models": {lv.OPUS: (5 * MILLION, 5 * MILLION, 3 * MILLION, 5 * MILLION)}}], prices=prices)
    assert (row["usd"], basis(row), row["at_least"]) == (6.0, (1, 0, 1, 0, 0), False)
