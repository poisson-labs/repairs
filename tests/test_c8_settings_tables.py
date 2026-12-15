"""The settings file's top level: a key or a table there that no command reads is refused by
every command that reads the branch, so a misspelled table or a key written outside its table
never leaves a default in force with nothing said. The two loaders still pass over a table they
do not own; the check is made once, where the branch is read."""

from __future__ import annotations

from pathlib import Path

import pytest

import repairs_hub as hubs
import repairs_report as r
import repairs_world as w

SETTINGS = ".poisson/repairs.toml"
SENTENCE = (
    "the settings file .poisson/repairs.toml at the head holds a key or a table at its top level that no command reads; "
    "its tables are [paths], [releases], [report] and [[process_change]]."
)
EVERY_TABLE = (
    '[report]\nwindow_days = 45\nmin_lines = 2\n\n[[process_change]]\nname = "review at merge"\nat = 2023-11-17T00:00:00Z\n\n'
    '[paths]\nignore = ["vendor/**"]\n\n[releases]\ntag = "v[0-9]+"\n'
)

UNREAD = {
    "a misspelled report table": "[reports]\nwindow_days = 14\n",
    "window_days outside its table": "window_days = 14\n",
    "min_lines outside its table, beside a good one": "min_lines = 3\n\n[report]\nwindow_days = 14\n",
    "a misspelled process change": '[[process_changes]]\nname = "x"\nat = 2026-12-10T00:00:00Z\n',
    "a misspelled paths table": '[path]\nignore = ["vendor/**"]\n',
    "a misspelled releases table": '[release]\ntag = "v[0-9]+"\n',
    "a price table": '[prices."claude-fable-5-2"]\ninput = 1.0\noutput = 2.0\ncache_read = 3.0\ncache_write = 4.0\n',
    "a key of someone else's": 'title = "kept by someone else"\n',
    "a table of someone else's after every good one": EVERY_TABLE + "\n[something_else]\nkey = 1\n",
}


def refused(done: w.Done) -> None:
    assert w.refused(done) == SENTENCE


@pytest.mark.parametrize("name", sorted(UNREAD))
def test_every_command_that_reads_the_branch_refuses_a_top_level_key_or_table_no_command_reads(tmp_path: Path, name: str) -> None:
    repo = r.street(tmp_path / "shop", files={SETTINGS: UNREAD[name]})
    out, results = tmp_path / "landings.json", tmp_path / "results.jsonl"
    refused(r.cli("collect", "--offline", "--out", out, cwd=repo.root))
    refused(r.cli("report", "--offline", cwd=repo.root))
    refused(r.cli("report", "--offline", "--json", cwd=repo.root))
    refused(r.cli("candidates", "--offline", cwd=repo.root))
    with hubs.Hub() as hub:
        r.serve_street(hub, repo)
        env = {"GITHUB_API_URL": hub.url, "GITHUB_TOKEN": "a-token"}
        refused(r.cli("report", cwd=repo.root, env=env))
        refused(r.cli("append", "--to", f"file:{results}", cwd=repo.root, env=env))
    assert not out.exists() and not results.exists()


def test_the_calls_refuse_it_with_the_reason_config(tmp_path: Path) -> None:
    import poisson_repairs.collect as c

    repo = r.street(tmp_path / "shop", files={SETTINGS: UNREAD["a misspelled report table"]})
    with pytest.raises(c.CollectError) as caught:
        c.collect(repo.root, repo=None, branch=None, github=None)
    assert caught.value.reason == "config" and str(caught.value) == SENTENCE
    with pytest.raises(c.CollectError) as caught:
        r.rp().gather(repo.root, repo=None, branch=None, github=None)
    assert caught.value.reason == "config" and str(caught.value) == SENTENCE


def test_a_file_with_all_four_tables_and_no_other_is_read(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop", files={SETTINGS: EVERY_TABLE})
    doc = r.json_line(r.cli("report", "--offline", "--json", cwd=repo.root))
    assert (doc["window_days"], doc["min_lines"]) == (45, 2)


def test_the_template_init_writes_is_read_with_any_one_line_set(tmp_path: Path) -> None:
    import poisson_repairs.action._templates as templates

    lines = templates.CONFIG_TEXT.split("\n")
    table, key = lines.index("# [report]"), lines.index("# window_days = 30  # the days a landing is given to be repaired, 1 to 3650")
    both = list(lines)
    both[table], both[key] = "[report]", "window_days = 30"
    alone = list(lines)
    alone[key] = "window_days = 30"
    read = r.street(tmp_path / "read", files={SETTINGS: "\n".join(both)})
    assert r.cli("report", "--offline", cwd=read.root).code == 0
    # The key set without its table's line is at the top level, where nothing reads it.
    unread = r.street(tmp_path / "unread", files={SETTINGS: "\n".join(alone)})
    refused(r.cli("report", "--offline", cwd=unread.root))


def test_a_file_that_is_not_toml_keeps_its_own_refusal(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop", files={SETTINGS: "[report\n"})
    sentence = w.refused(r.cli("report", "--offline", cwd=repo.root))
    assert sentence != SENTENCE and "TOML" in sentence


def test_confirm_which_reads_no_settings_is_not_refused(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop", files={SETTINGS: UNREAD["a misspelled report table"]})
    ids = repo.first_parent()
    assert r.cli("confirm", ids[2], ids[1], cwd=repo.root).code == 0
