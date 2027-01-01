"""When `poisson.toml` at the measured commit does not load, the report says so in one fixed line and
names the command that tells what is wrong with it. A file that is missing, and one that loads, say
nothing of the kind (C8.170)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from poisson_graph import map as graph_map

import repairs_action as a
import repairs_dashboard as db
import repairs_report as r
import repairs_world as w
from test_c8_nodes import BROKEN, SETUP, build
from test_c8_other_repo_named import OTHERS
hub = a.hub  # the stand-in GitHub, as a fixture

HEADING = "By part of the system"
SAID = (
    "poisson.toml at the measured commit does not load, so there are no rates by part. To see what is wrong with it, run "
    "poisson-graph downstream --working-tree in its folder."
)
ROOT = Path(__file__).resolve().parent.parent

#: What `poisson init` of poisson-labs 0.1.5 wrote for a small agent, byte for byte.
INIT = (ROOT / "tests" / "fixtures" / "poisson_init_0_1_5.toml").read_bytes()

#: One slip in a key of the pricing service.
MISSPELLED = SETUP.replace('paths = ["services/pricing"]', 'pahts = ["services/pricing"]')

WRONG = {
    "a misspelled key": MISSPELLED, "the agent named otherwise than the system": BROKEN, "no system name": "[system]\n", "not TOML": "not toml [",
    "a kind there is not": '[system]\nname = "shop"\n\n[depends.shop]\nkind = "nope"\n', "no byte": "", "not UTF-8": b"\xff\xfe[system]\n",
}


def text_of(repo: w.Repo, *args: str) -> str:
    done = r.cli("report", "--offline", "--repo", "acme/shop", *args, cwd=repo.root)
    assert done.code == 0 and done.raw_err == b"", done.err
    return done.out


def said(repo: w.Repo) -> list[str] | None:
    return r.blocks(text_of(repo)).get(HEADING)


@pytest.mark.parametrize("case", WRONG)
def test_c8_170_a_file_that_does_not_load_gives_the_one_line(tmp_path: Path, case: str) -> None:
    setup: Any = WRONG[case]
    assert graph_map.check_setup(setup) != ()
    repo, _ = build(tmp_path / "shop", setup=setup)
    text = text_of(repo)
    assert r.blocks(text)[HEADING] == [SAID]
    assert text.count("poisson.toml") == 1
    # Its place is the table's: after the classes and before the limits.
    assert f"\n\n{HEADING}\n{SAID}\n\nLimits\n" in text and text.index("By class") < text.index(HEADING)


def test_c8_170_a_file_that_is_missing_or_loads_does_not_give_it(tmp_path: Path) -> None:
    for number, (setup, block) in enumerate(((None, False), ('[system]\nname = "shop"\n', False), (SETUP, True), (OTHERS, True))):
        repo, _ = build(tmp_path / str(number), setup=setup)
        text = text_of(repo)
        assert "does not load" not in text and "poisson-graph" not in text
        assert (HEADING in r.blocks(text)) == block, setup
    repo, _ = build(tmp_path / "dropped", setup=MISSPELLED)
    repo.commit("Drop the setup file", {"poisson.toml": None})
    assert said(repo) is None


def test_c8_170_the_file_poisson_init_writes_loads(tmp_path: Path) -> None:
    assert graph_map.check_setup(INIT) == ()
    repo = w.Repo(tmp_path / "parcel-desk")
    repo.commit("Start the desk", {"agent.py": "x\n", "poisson.toml": INIT})
    done = r.cli("report", "--offline", "--repo", "acme/parcel-desk", cwd=repo.root)
    lines = r.blocks(done.out)[HEADING]
    assert SAID not in done.out and lines[0].startswith("parcel-desk, reverts: ")


def test_c8_170_the_measured_commit_decides_and_not_the_working_tree(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "wrong", setup=MISSPELLED)
    # Mended and not committed, staged or not, or deleted: the commit still holds the slip.
    repo.write("poisson.toml", SETUP)
    assert said(repo) == [SAID]
    repo.git("add", "poisson.toml")
    assert said(repo) == [SAID]
    repo.path("poisson.toml").unlink()
    assert said(repo) == [SAID]
    repo.commit("Mend the setup file", {"poisson.toml": SETUP})
    lines = said(repo)
    assert lines is not None and SAID not in lines and any(line.startswith("pricing, reverts") for line in lines)

    repo, _ = build(tmp_path / "right")
    before = said(repo)
    repo.write("poisson.toml", MISSPELLED)
    assert said(repo) == before and before is not None and SAID not in before
    repo, _ = build(tmp_path / "none", setup=None)
    repo.write("poisson.toml", MISSPELLED)
    assert said(repo) is None


def test_c8_170_the_command_it_names_says_the_table_and_the_key(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "shop", setup=MISSPELLED)
    command = re.search(r"run (poisson-graph .*) in its folder", SAID)
    assert command is not None
    program, *args = command.group(1).split()
    done = subprocess.run([str(Path(sys.executable).parent / program), *args], cwd=repo.root, capture_output=True, text=True, check=False)
    assert done.returncode != 0 and "[depends.pricing]" in done.stderr and "pahts" in done.stderr
    repo.write("poisson.toml", SETUP)
    done = subprocess.run([str(Path(sys.executable).parent / program), *args], cwd=repo.root, capture_output=True, text=True, check=False)
    assert "pahts" not in done.stderr and "refused" not in done.stderr


def test_c8_170_nothing_of_the_file_is_printed(tmp_path: Path, hub: Any) -> None:
    secret = "qxsecret"
    setup = SETUP + f'\n[depends.{secret}-table]\nkind = "service"\n{secret}_key = "{secret} value"\n# {secret} comment\n'
    assert any(secret in str(problem) for problem in graph_map.check_setup(setup.encode()))
    repo, origin = a.world(tmp_path, files_at={0: {"poisson.toml": setup}})
    a.serve(hub, repo.ids)
    shown = [r.cli("report", *more, cwd=repo.root, env=a.env_for(hub)) for more in ((), ("--json",), ("--inferred",))]
    shown.append(a.append(repo, hub))
    for done in shown:
        assert done.code == 0 and done.raw_err == b""
        assert secret.encode() not in done.raw_out.lower()
    assert secret.encode() not in (origin.file() or b"").lower()


def test_c8_170_append_says_it_and_no_document_or_page_does(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path, files_at={0: {"poisson.toml": MISSPELLED}})
    a.serve(hub, repo.ids)
    assert r.blocks(r.cli("report", cwd=repo.root, env=a.env_for(hub)).out)[HEADING] == [SAID]
    assert r.blocks(a.appended(a.append(repo, hub)))[HEADING] == [SAID]
    data = origin.file()
    (line,) = a.rows(data)
    assert line["by_node"] is None and sorted(line) == sorted(r.RESULT_KEYS) and a.valid(line) == []
    page = db.html_of(data)
    for text in (data.decode("ascii"), page, r.cli("report", "--json", cwd=repo.root, env=a.env_for(hub)).out):
        assert "poisson.toml" not in text and "does not load" not in text and HEADING not in text


def test_c8_170_the_record_is_what_it_was(tmp_path: Path) -> None:
    repo, ids = build(tmp_path / "shop", setup=MISSPELLED)
    got = w.collect(repo, slug="acme/shop")
    assert [landing.nodes for landing in got.document.landings] == [()] * len(ids)
    plain = type(got)(document=got.document, github=got.github, near_misses=got.near_misses, tags_skipped=got.tags_skipped)
    assert got == plain and repr(got) == repr(plain) and hash(got) == hash(plain)


def test_c8_170_a_record_built_by_hand_says_nothing_of_the_file() -> None:
    assert HEADING not in r.blocks(r.plain(r.inputs([r.landing(0, r.BASE, pr=1)], repo="acme/shop")))


def test_c8_170_the_readme_has_the_line_and_says_which_file_each_command_reads() -> None:
    text = re.sub(r"\s+", " ", (ROOT / "README.md").read_text(encoding="utf-8"))
    assert f"`{SAID}`" in text
    assert "That command reads the working tree and `report` reads the commit, so a file that is mended and not committed still gives this line." in text
