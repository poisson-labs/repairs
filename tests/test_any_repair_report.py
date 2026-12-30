"""The report's second block says in one line how many changes needed a repair: the sentence of the
run's own state to the letter, and no other."""

from __future__ import annotations

import pytest

import repairs_counted as counted
import repairs_dashboard as db
import repairs_report as r

STATES = counted.STATES


@pytest.mark.parametrize("state", STATES, ids=str)
def test_the_block_is_the_sentence_of_its_state_to_the_letter(state: counted.State) -> None:
    text = r.plain(counted.branch(state))
    assert counted.said(text) == [state.text]
    # Second of the blocks, one heading and one line between two blank ones.
    assert text.split("\n\n")[1] == f"{counted.HEADING}\n{state.text}"
    assert list(r.blocks(text))[:3] == ["Repairs report", counted.HEADING, "Labeled repairs"]
    assert text.count(state.text) == 1 and "At least 0" not in text


@pytest.mark.parametrize("inferred", [False, True], ids=["no guess", "the guess on"])
def test_it_stands_second_with_every_block_there_is(inferred: bool) -> None:
    given = r.mixed_case()
    given = r.rp().Inputs(collected=given.collected, settings=given.settings, confirmed=given.confirmed, suggestions=((r.ident(3), r.ident(2)),))
    text = r.plain(given, inferred=inferred)
    assert list(r.blocks(text)) == [heading for heading in r.HEADINGS if inferred or heading != "Inferred from code alone"]
    assert counted.said(text) == [
        "At least 13 of the 25 changes at least 30 days old needed a repair within 30 days. Each is counted once, whether a Repairs line, a revert or a "
        "confirmed pair shows it, and the count is only as complete as the team's records."
    ]


def test_changes_repaired_only_later_are_not_said_to_have_no_repair_on_record() -> None:
    # Three of the changes old enough were repaired, 33, 34 and 59 days after they landed.
    at = [0, 0, 0, 33, 34, 59, 100]
    repairs = {3: [1], 4: [2], 5: [3]}
    built = [r.landing(n, r.BASE + day * r.DAY, pr=n + 1, repairs=repairs.get(n, ())) for n, day in enumerate(at)]
    text = r.plain(r.inputs(built))
    assert counted.said(text) == ["No repair within 30 days is on record for the 6 changes at least 30 days old. That is only as complete as the team's records."]
    assert len([line for line in r.blocks(text)["Labeled repairs"] if " repaired " in line]) == 3, "the same report lists the three"


@pytest.mark.parametrize("source", [counted.READ, counted.OFFLINE, counted.NO_PULL])
@pytest.mark.parametrize("kind", ["labeled", "revert", "confirmed"])
def test_a_repair_that_one_kind_alone_shows_is_said_and_never_none(kind: str, source: str) -> None:
    pulls = source == counted.READ
    built = [r.landing(n, r.BASE + n * r.DAY, pr=n + 1 if pulls else None) for n in range(4)]
    built.append(r.landing(4, r.BASE + 4 * r.DAY, pr=5 if pulls else None, repairs=[1] if kind == "labeled" and pulls else (), reverts=[0] if kind == "revert" else ()))
    built.append(r.landing(5, r.BASE + 60 * r.DAY, pr=6 if pulls else None))
    given = r.inputs(built, confirmed=[(4, 0)] if kind == "confirmed" else [])
    made = r.run(r.offline(given) if source == counted.OFFLINE else given)
    seen = kind != "labeled" or pulls
    start = {
        (True, True): "At least 1 of the 5 changes at least 30 days old needed a repair within 30 days. Each is counted once, whether a Repairs line, a revert or a confirmed pair shows it,",
        (True, False): "At least 1 of the 5 changes at least 30 days old needed a repair within 30 days. Each is counted once, whether a revert or a confirmed pair shows it,",
        (False, False): "No revert or confirmed pair within 30 days is on record for the 5 changes at least 30 days old.",
    }[(seen, pulls)]
    (line,) = counted.said(r.rp().render(made))
    assert line.startswith(start)
    assert counted.shown(db.page(made.line + "\n")) == line


def test_no_state_gives_a_percentage() -> None:
    for state in STATES:
        assert "%" not in "".join(counted.said(r.plain(counted.branch(state)))), state


def test_the_states_hold_every_row_both_reasons_the_singular_forms_and_other_windows() -> None:
    # The list the two tests of the sentences go through, held to what it must cover.
    assert len({(state.source, state.known, state.matured, state.window) for state in STATES}) == len(STATES)
    for source in (counted.READ, counted.OFFLINE, counted.NO_PULL):
        own = [state for state in STATES if state.source == source]
        for some in (True, False):
            row = [state for state in own if state.matured and (state.known > 0) == some]
            assert {state.window for state in row} == {1, 30, 45}
            assert {state.matured == 1 for state in row} == {True, False}
            assert any(state.matured == 1 and state.window == 1 for state in row)
        assert {state.window for state in own if state.matured == 0} >= {30}
        assert len({state.text for state in own}) == len(own)
    for state in STATES:
        assert ("this run did not read GitHub" in state.text) == (state.source == counted.OFFLINE and state.matured > 0)
        assert ("tied to a pull request" in state.text) == (state.source == counted.NO_PULL and state.matured > 0)
        assert ("a Repairs line, a revert" in state.text) == (state.source == counted.READ and state.known > 0)
