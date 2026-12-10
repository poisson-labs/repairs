"""The diff's own settings and a user's attributes file are set aside too (C8.122).

Each setting is shown, on this history, to change what plain git says; the collector's document
is the same with it and without it.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from poisson_graph import defects as d

import repairs_world as w

#: Three files and their rewrites, each with every old line from earlier landings:
#: - `flow.py`, where Myers says the last landing touches two old lines and histogram three;
#: - `mix.py`, where Myers says five and patience seven;
#: - `slide.py`, whose deleted block can slide over lines two landings wrote: with the indent
#:   heuristic the old lines are two of the second landing's and one of the first's; without
#:   it, one and two.
FLOW = (["start", "step", "pass", "pass", "pass", "stop", "pass"],
        ["start", "pass", "pass", "step", "step", "pass", "start", "pass", "step"])
MIX = (["pass", "stop", "stop", "step", "stop", "pass", "pass", "pass", "start"],
       ["stop", "start", "pass", "pass", "pass"])
SLIDE_FIRST = "    return x\n    if x:\ndef f():\n        y()\n"
SLIDE_SECOND = "    if x:\n        y()\n" + SLIDE_FIRST
SLIDE_LAST = "    if x:\ndef f():\n        y()\n"

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? ", re.M)


def text(words: list[str]) -> str:
    return "".join(f"    {word}()\n" for word in words)


def build(root: Path) -> tuple[w.Repo, list[str]]:
    repo = w.Repo(root)
    ids = [repo.commit("Start the shop", {
        "src/flow.py": text(FLOW[0]), "src/mix.py": text(MIX[0]), "src/slide.py": SLIDE_FIRST,
        "docs/guide.md": w.lines("guide", 4),
    })]
    ids.append(repo.commit("Add a branch to the slide", {"src/slide.py": SLIDE_SECOND}))
    ids.append(repo.commit("Rework the flow", {
        "src/flow.py": text(FLOW[1]), "src/mix.py": text(MIX[1]), "src/slide.py": SLIDE_LAST,
        "docs/guide.md": w.lines("guide", 3),
    }))
    return repo, ids


def old_lines(repo: w.Repo, ids: list[str], path: str, *settings: str) -> list[int]:
    """The old lines plain git says the last landing touched in one file, under `settings`."""
    out = repo.git(*settings, "diff", "-U0", ids[1], ids[2], "--", path)
    found: list[int] = []
    for start, count in HUNK.findall(out):
        found += list(range(int(start), int(start) + (1 if count == "" else int(count))))
    return found


SETTINGS = [
    ("diff.algorithm", "histogram"),
    ("diff.algorithm", "patience"),
    ("diff.indentHeuristic", "false"),
    ("core.attributesFile", "ATTRIBUTES"),
]


def attributes(tmp_path: Path) -> str:
    """An attributes file of the user's own that marks every file binary."""
    path = tmp_path / "every-file-binary"
    path.write_text("* binary\n", encoding="utf-8")
    return str(path)


def test_c8_122_the_history_is_one_where_the_settings_disagree(tmp_path: Path) -> None:
    repo, ids = build(tmp_path / "shop")
    myers = ("-c", "diff.algorithm=myers")
    assert len(old_lines(repo, ids, "src/flow.py", *myers)) == 2
    assert len(old_lines(repo, ids, "src/flow.py", "-c", "diff.algorithm=histogram")) == 3
    assert len(old_lines(repo, ids, "src/mix.py", *myers)) == 5
    assert len(old_lines(repo, ids, "src/mix.py", "-c", "diff.algorithm=patience")) == 7
    assert old_lines(repo, ids, "src/slide.py", *myers, "-c", "diff.indentHeuristic=true") == [1, 2, 3]
    assert old_lines(repo, ids, "src/slide.py", *myers, "-c", "diff.indentHeuristic=false") == [2, 3, 4]


def test_c8_122_the_plain_document_counts_myers_lines_with_the_heuristic(tmp_path: Path) -> None:
    repo, ids = build(tmp_path / "shop")
    document = w.collect(repo).document
    assert document.landings[2].rewrites == (
        d.Rewrite(target=ids[0], cls="product", lines=2 + 5 + 1),
        d.Rewrite(target=ids[0], cls="docs", lines=1),
        d.Rewrite(target=ids[1], cls="product", lines=2),
    )
    assert document.skipped_files == 0


@pytest.mark.parametrize(("key", "value"), SETTINGS, ids=[f"{k}={v}" for k, v in SETTINGS])
def test_c8_122_each_setting_in_the_repo_config_changes_nothing(tmp_path: Path, key: str, value: str) -> None:
    repo, _ = build(tmp_path / "shop")
    plain = d.to_json(w.collect(repo).document)
    repo.config(key, attributes(tmp_path) if value == "ATTRIBUTES" else value)
    assert d.to_json(w.collect(repo).document) == plain


def test_c8_122_every_setting_at_once_in_the_users_config_changes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, _ = build(tmp_path / "shop")
    plain = d.to_json(w.collect(repo).document)
    user = tmp_path / "user.gitconfig"
    user.write_text(
        "[diff]\n\talgorithm = histogram\n\tindentHeuristic = false\n"
        f"[core]\n\tattributesFile = {attributes(tmp_path)}\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(user))
    assert d.to_json(w.collect(repo).document) == plain


def test_c8_122_settings_given_in_the_environment_change_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, _ = build(tmp_path / "shop")
    plain = d.to_json(w.collect(repo).document)
    pairs = [("diff.algorithm", "histogram"), ("diff.indentHeuristic", "false"), ("core.attributesFile", attributes(tmp_path))]
    monkeypatch.setenv("GIT_CONFIG_COUNT", str(len(pairs)))
    for n, (key, value) in enumerate(pairs):
        monkeypatch.setenv(f"GIT_CONFIG_KEY_{n}", key)
        monkeypatch.setenv(f"GIT_CONFIG_VALUE_{n}", value)
    monkeypatch.setenv("GIT_CONFIG_PARAMETERS", "'diff.algorithm'='histogram'")
    assert d.to_json(w.collect(repo).document) == plain


def test_c8_122_the_command_holds_to_the_same(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "shop")
    first, second = tmp_path / "plain.json", tmp_path / "set.json"
    assert w.command("collect", "--out", first, "--offline", cwd=repo.root).code == 0
    repo.config("diff.algorithm", "histogram")
    repo.config("diff.indentHeuristic", "false")
    repo.config("core.attributesFile", attributes(tmp_path))
    done = w.command("collect", "--out", second, "--offline", cwd=repo.root)
    assert done.code == 0, done.err
    assert second.read_bytes() == first.read_bytes()
