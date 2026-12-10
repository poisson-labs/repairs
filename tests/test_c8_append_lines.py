"""The results file over several heads: one line per head for good, earlier lines never
touched, lines that build on each other, and a history that was rewritten (C8.48, C8.116,
C8.120)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
hub = a.hub  # the stand-in GitHub, as a fixture

LATER = "c0ffee" + "0" * 34
EARLIER = "decade" + "0" * 34
#: Two lines whose order in the file is not their order in time.
OUT_OF_ORDER = a.made_line(head=LATER, as_of="2023-11-16T00:00:00Z") + a.made_line(head=EARLIER, as_of="2023-11-15T00:00:00Z")

TARGETS = ("branch", "file")


class Kept:
    """A results file on a branch of origin or on disk, read the same way."""

    def __init__(self, kind: str, tmp_path: Path, origin: a.Origin) -> None:
        self.kind, self.origin = kind, origin
        self.path = tmp_path / "results.jsonl"
        self.to = "branch:poisson-repairs" if kind == "branch" else f"file:{self.path}"

    def start(self, data: bytes) -> None:
        if self.kind == "branch":
            self.origin.put({"results.jsonl": data})
        else:
            self.path.write_bytes(data)

    def read(self) -> bytes:
        if self.kind == "branch":
            found = self.origin.file()
            assert found is not None
            return found
        return self.path.read_bytes()


# --- C8.48 ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", TARGETS)
def test_c8_48_appending_twice_at_one_head_leaves_one_line_and_the_second_run_asks_github_nothing(tmp_path: Path, hub: Any, kind: str) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    kept = Kept(kind, tmp_path, origin)
    a.appended(a.append(repo, hub, "--to", kept.to))
    first, refs = kept.read(), origin.refs()
    assert len(a.rows(first)) == 1
    asked = len(hub.requests)
    assert asked > 0
    a.already(a.append(repo, hub, "--to", kept.to))
    assert len(hub.requests) == asked
    assert kept.read() == first and origin.refs() == refs
    # The same from the call: nothing written, and the line it returns is the one in the file.
    done = a.call(repo, hub, to=kept.to)
    assert (done.head, done.written, done.line.encode("ascii") + b"\n") == (repo.ids[-1], False, first)
    assert len(hub.requests) == asked and kept.read() == first


@pytest.mark.parametrize("kind", TARGETS)
def test_c8_48_the_call_returns_the_line_it_wrote_without_its_newline(tmp_path: Path, hub: Any, kind: str) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    kept = Kept(kind, tmp_path, origin)
    done = a.call(repo, hub, to=kept.to)
    assert (done.head, done.written) == (repo.ids[-1], True)
    assert isinstance(done.line, str) and "\n" not in done.line
    assert kept.read() == done.line.encode("ascii") + b"\n"


@pytest.mark.parametrize("kind", TARGETS)
def test_c8_48_a_head_that_has_a_line_among_others_gets_no_second_one(tmp_path: Path, hub: Any, kind: str) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    kept = Kept(kind, tmp_path, origin)
    for place in (2, 3, 4):
        a.stand_at(repo, place)
        a.appended(a.append(repo, hub, "--to", kept.to))
    held = kept.read()
    asked = len(hub.requests)
    # Back at a head whose line is in the middle of the file.
    a.stand_at(repo, 3)
    a.already(a.append(repo, hub, "--to", kept.to))
    assert kept.read() == held and len(hub.requests) == asked
    done = a.call(repo, hub, to=kept.to)
    assert not done.written and done.line.encode("ascii") == a.raw_rows(held)[1]


@pytest.mark.parametrize("kind", TARGETS)
def test_c8_48_earlier_lines_are_unchanged_byte_for_byte_and_stay_in_the_order_appended(tmp_path: Path, hub: Any, kind: str) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    kept = Kept(kind, tmp_path, origin)
    # A first line whose `as_of` is later than the second's.
    kept.start(OUT_OF_ORDER)
    a.stand_at(repo, 3)
    a.appended(a.append(repo, hub, "--to", kept.to))
    data = kept.read()
    assert data.startswith(OUT_OF_ORDER)
    assert [line["head"] for line in a.rows(data)] == [LATER, EARLIER, repo.ids[3]]
    a.stand_at(repo, 5)
    a.appended(a.append(repo, hub, "--to", kept.to))
    again = kept.read()
    assert again.startswith(data)
    lines = a.rows(again)
    assert [line["head"] for line in lines] == [LATER, EARLIER, repo.ids[3], repo.ids[5]]
    # The file is in the order appended, which here is not the order of time.
    assert [line["as_of"] for line in lines] != sorted(line["as_of"] for line in lines)


@pytest.mark.parametrize("kind", TARGETS)
def test_c8_48_a_line_for_another_repo_or_another_branch_does_not_stand_for_this_head(tmp_path: Path, hub: Any, kind: str) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    kept = Kept(kind, tmp_path, origin)
    head = repo.ids[-1]
    others = a.made_line("acme/other", head=head, as_of="2023-11-15T00:00:00Z") + a.made_line(branch="release", head=head, as_of="2023-11-15T00:00:00Z")
    kept.start(others)
    a.appended(a.append(repo, hub, "--to", kept.to))
    data = kept.read()
    assert data.startswith(others) and len(a.rows(data)) == 3
    assert (a.rows(data)[2]["repo"], a.rows(data)[2]["branch"], a.rows(data)[2]["head"]) == ("acme/shop", "main", head)


# --- C8.120 ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", TARGETS)
def test_c8_120_lines_build_on_each_other_over_three_heads(tmp_path: Path, hub: Any, kind: str) -> None:
    # The process change is declared at the second head: the settings file comes with landing 2.
    repo, origin = a.world(tmp_path, files_at={2: {".poisson/repairs.toml": a.PROCESS}})
    a.serve(hub, repo.ids)
    kept = Kept(kind, tmp_path, origin)
    for place in (1, 2, 3):
        a.stand_at(repo, place)
        a.appended(a.append(repo, hub, "--to", kept.to))
    one, two, three = a.rows(kept.read())
    assert [line["head"] for line in (one, two, three)] == [repo.ids[1], repo.ids[2], repo.ids[3]]
    link = (repo.ids[2], repo.ids[1], "labeled")
    # The second head introduces one link and the third none.
    assert a.links_of(one) == [] and a.links_of(two) == [link] and a.links_of(three) == []
    assert (two["new_links"][0]["from_pr"], two["new_links"][0]["to_pr"]) == (2, 1)
    # The union of the three lines' new links is every link of the third run.
    alone = a.report_json(repo, hub)
    assert a.links_of(one) + a.links_of(two) + a.links_of(three) == a.links_of(alone) == [link]
    # The change has the second line's `as_of` as `first_seen` in the second and third lines.
    assert one["comparisons"] == []
    assert [found["after"] for found in two["comparisons"]] == ["review at merge"] == [found["after"] for found in three["comparisons"]]
    assert two["comparisons"][0]["at"] == a.PROCESS_AT == three["comparisons"][0]["at"]
    assert two["comparisons"][0]["first_seen"] == two["as_of"] == "2023-11-16T22:13:20Z"
    assert three["comparisons"][0]["first_seen"] == two["as_of"] != three["as_of"]
    # No line of `append` has a null there, as a report with no results file has.
    assert two["comparisons"][0]["hindsight"] is False and three["comparisons"][0]["hindsight"] is False
    assert alone["comparisons"][0]["first_seen"] is None
    # Each line carries the full counts as of its own head.
    assert [line["landings"]["all"] for line in (one, two, three)] == [2, 3, 4]
    assert [line["labeled"]["repairing"] for line in (one, two, three)] == [0, 1, 1]


def test_c8_120_a_later_head_lists_only_the_links_no_earlier_line_listed(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    for place in (2, 4, 5):
        a.stand_at(repo, place)
        a.appended(a.append(repo, hub))
    two, four, five = a.rows(origin.file())
    labeled, revert = (repo.ids[2], repo.ids[1], "labeled"), (repo.ids[4], repo.ids[3], "revert")
    assert (a.links_of(two), a.links_of(four), a.links_of(five)) == ([labeled], [revert], [])
    assert sorted(a.links_of(two) + a.links_of(four) + a.links_of(five)) == sorted(a.links_of(a.report_json(repo, hub)))
    # The counts are not cut down with the links: the last line still counts both.
    assert five["labeled"]["repaired"] == 1 and five["revert"]["repaired"] == 1


# --- C8.116 ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", TARGETS)
def test_c8_116_after_the_history_is_rewritten_old_lines_stay_and_the_new_head_gets_its_line(tmp_path: Path, hub: Any, kind: str) -> None:
    files = {0: {".poisson/repairs.toml": a.PROCESS}}
    repo, origin = a.world(tmp_path, files_at=files)
    a.serve(hub, repo.ids)
    kept = Kept(kind, tmp_path, origin)
    for place in (2, 4):
        a.stand_at(repo, place)
        a.appended(a.append(repo, hub, "--to", kept.to))
    held = kept.read()
    first, second = a.rows(held)
    old = list(repo.ids)

    # The same history again under new commit ids, as a rebase of the whole branch leaves it.
    again = a.town(tmp_path / "rewritten", files_at=files, first="Start the shop, reworded")
    new = again.ids
    assert set(new).isdisjoint(old) and [again.time_of(one) for one in new] == [repo.time_of(one) for one in old]
    repo.git("fetch", "-q", str(again.root), "refs/heads/main")
    a.stand_at(repo, repo.git("rev-parse", "FETCH_HEAD"))
    a.serve(hub, new)
    assert repo.first_parent() == new

    a.appended(a.append(repo, hub, "--to", kept.to))
    data = kept.read()
    assert data.startswith(held)
    lines = a.rows(data)
    assert len(lines) == 3 and lines[:2] == [first, second]
    third = lines[2]
    assert third["head"] == new[5] and third["head"] not in (first["head"], second["head"])
    # Its links have new ids, so they are listed again under them.
    assert a.links_of(first) + a.links_of(second) == [(old[2], old[1], "labeled"), (old[4], old[3], "revert")]
    assert sorted(a.links_of(third)) == sorted([(new[2], new[1], "labeled"), (new[4], new[3], "revert")])
    # The process change keeps the first line's `as_of` as its `first_seen`.
    assert first["comparisons"][0]["first_seen"] == first["as_of"]
    assert third["comparisons"][0]["first_seen"] == first["as_of"] != third["as_of"]
    assert third["comparisons"][0]["at"] == first["comparisons"][0]["at"] == a.PROCESS_AT


def test_c8_116_a_rewritten_head_that_is_earlier_in_time_is_appended_after_the_later_lines(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    a.stand_at(repo, 5)
    a.appended(a.append(repo, hub))
    again = a.town(tmp_path / "rewritten", first="Start the shop, reworded")
    repo.git("fetch", "-q", str(again.root), "refs/heads/main")
    a.serve(hub, again.ids)
    a.stand_at(repo, again.ids[3])
    a.appended(a.append(repo, hub))
    first, second = a.rows(origin.file())
    assert (first["head"], second["head"]) == (repo.ids[5], again.ids[3])
    assert second["as_of"] < first["as_of"]
    assert len(origin.commits()) == 2
