"""With `--offline` nothing of the network is loaded or opened, and only then (C8.34)."""

from __future__ import annotations

from pathlib import Path

from poisson_graph import defects as d

import repairs_hub as hubs
import repairs_world as w

#: Makes every use of a socket raise, without importing a network module to do it: the
#: interpreter reports each socket call to this hook before it happens.
NO_SOCKETS = '''
def _no_sockets(event, args):
    if event == "socket" or event.startswith("socket."):
        raise RuntimeError("a socket was used")
sys.addaudithook(_no_sockets)
'''


def shop(root: Path) -> w.Repo:
    repo = w.Repo(root)
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 4)})
    repo.commit("Fix the total", {"src/app.py": w.lines("app", 5)}, body="Repairs #1\nRepairs #2\nrepairs #3\n")
    repo.commit("Merge pull request #7 from acme/topic", {"src/app.py": w.lines("app", 6)}, body="Repairs #1\n")
    return repo


def test_c8_34_the_guard_does_stop_a_socket(tmp_path: Path) -> None:
    # The control: under the same guard, a program that opens a socket fails.
    code = "import sys\n" + NO_SOCKETS + "import socket\nsocket.socket()\n"
    done = w.subprocess.run([w.sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False)
    assert done.returncode != 0
    assert "a socket was used" in done.stderr


def test_c8_34_offline_loads_no_network_module_and_opens_no_connection(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    out = tmp_path / "landings.json"
    with hubs.Hub() as hub:
        env = {"GITHUB_API_URL": hub.url, "GITHUB_TOKEN": "a-token-that-is-set"}
        done, seen = w.fresh_command(
            "collect", "--out", out, "--offline", cwd=repo.root, report=tmp_path / "report.json", preamble=NO_SOCKETS, env=env,
        )
        asked = hub.targets()
    assert done.code == 0, done.err
    assert seen["code"] == 0
    assert "poisson_repairs.collect" in seen["all"] and "poisson_graph.defects" in seen["all"]
    assert [name for name in seen["all"] if name in w.NETWORK_MODULES_AFTER_GIT] == []
    assert asked == []

    line = done.line()
    assert line["github"] == "not_read"
    assert (line["with_pr"], line["near_misses"], line["landings"]) == (0, 0, 3)
    document = d.from_json(out.read_text(encoding="ascii"))
    assert [landing.pr for landing in document.landings] == [None, None, None]
    assert [landing.repairs for landing in document.landings] == [(), (), ()]
    assert [landing.fix_signal for landing in document.landings] == [False, True, False]
    assert document.known == ()


def test_c8_34_the_call_with_no_github_reads_nothing(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    got = w.collect(repo, github=None)
    assert got.github == "not_read"
    assert got.near_misses == 0
    assert [landing.pr for landing in got.document.landings] == [None, None, None]
    assert [landing.repairs for landing in got.document.landings] == [(), (), ()]
    assert got.document.known == ()


def test_c8_34_without_offline_and_without_a_token_the_read_is_still_made(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    ids = repo.first_parent()
    out = tmp_path / "landings.json"
    with hubs.Hub() as hub:
        hub.pulls = [hubs.pull(7, merged=ids[2], title="Add the list", body="Repairs #1\n")]
        hub.issues = {1: hubs.issue(1)}
        done = w.command("collect", "--out", out, cwd=repo.root, env={"GITHUB_API_URL": hub.url})
        seen = list(hub.requests)
    line = done.line()
    assert line["github"] == "read" and line["with_pr"] == 1
    assert len(hub.pages()) == 1
    assert [request.target for request in seen if "authorization" in request.headers] == []
    document = d.from_json(out.read_text(encoding="ascii"))
    assert document.landings[2].pr == 7 and document.known == ((1, "issue"),)


def test_c8_34_without_offline_a_read_that_cannot_be_made_is_refused_not_skipped(tmp_path: Path) -> None:
    # No token is set and nothing answers at the configured address: the run is refused. It does
    # not fall back to a document without GitHub.
    repo = shop(tmp_path / "shop")
    out = tmp_path / "landings.json"
    done = w.command("collect", "--out", out, cwd=repo.root)
    w.refused(done, out=out)
    reason, _ = w.reason_of(lambda: w.collect(repo, github=w.access("http://127.0.0.1:9")))
    assert reason == "github_failed"
