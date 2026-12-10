"""No connection without a GitHub read: what importing the report module loads, and what the
three commands load and open when GitHub is not read (C8.104)."""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any

import pytest

import repairs_hub as hubs
import repairs_report as r
import repairs_world as w
from test_c8_offline import NO_SOCKETS

IMPORT_PROBE = """
import json, sys
before = set(sys.modules)
import poisson_repairs.report
print(json.dumps({"new": sorted(set(sys.modules) - before)}))
"""

#: Connecting and name lookup raise. Prove loads `socket` itself, so a report cannot be held to
#: loading no network module; it is held to opening no connection.
NO_CONNECTIONS = '''
import socket
def _refuse(*args, **more):
    raise ConnectionRefusedError("a connection was tried")
socket.socket.connect = _refuse
socket.socket.connect_ex = _refuse
socket.create_connection = _refuse
socket.getaddrinfo = _refuse
'''


@functools.cache
def loaded() -> list[str]:
    return w.probe(IMPORT_PROBE)["new"]


def under(names: list[str], top: str) -> list[str]:
    return [name for name in names if name == top or name.startswith(top + ".")]


def test_c8_104_importing_the_module_loads_no_network_module() -> None:
    assert "poisson_repairs.report" in loaded()
    assert [name for name in loaded() if name in w.NETWORK_MODULES] == []


def test_c8_104_importing_the_module_loads_the_engine_and_not_prove() -> None:
    assert "poisson_graph.defects" in loaded()
    assert under(loaded(), "poisson_prove") == []
    assert under(loaded(), "numpy") == [] and under(loaded(), "scipy") == []


def test_c8_104_importing_the_module_does_not_read_the_installed_metadata() -> None:
    # `importlib.metadata` loads `email`, which loads `socket` on Python 3.11 and 3.12.
    assert under(loaded(), "importlib.metadata") == []


def test_c8_104_the_guards_do_stop_a_connection() -> None:
    code = "import sys\n" + NO_CONNECTIONS + "import urllib.request\nurllib.request.urlopen('http://127.0.0.1:9/')\n"
    done = w.subprocess.run([w.sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False)
    assert done.returncode != 0 and "a connection was tried" in done.stderr


def whole(tmp_path: Path, repo: w.Repo, *args: Any, preamble: str) -> tuple[w.Done, dict[str, Any], list[str]]:
    with hubs.Hub() as hub:
        r.serve_street(hub, repo)
        env = {"GITHUB_API_URL": hub.url, "GITHUB_TOKEN": "a-token-that-is-set"}
        done, seen = w.fresh_command(*args, cwd=repo.root, report=tmp_path / f"seen-{len(list(tmp_path.iterdir()))}.json", preamble=preamble, env=env)
        asked = hub.targets()
    return done, seen, asked


def test_c8_104_confirm_loads_no_network_module_and_not_prove(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    done, seen, asked = whole(tmp_path, repo, "confirm", ids[2], ids[1], preamble=NO_SOCKETS)
    assert done.code == 0 and seen["code"] == 0, done.err
    assert done.out.startswith("Recorded.")
    assert "poisson_repairs.report" in seen["all"]
    assert [name for name in seen["all"] if name in w.NETWORK_MODULES_AFTER_GIT] == []
    assert under(seen["all"], "poisson_prove") == [] and under(seen["all"], "numpy") == [] and under(seen["all"], "scipy") == []
    assert asked == []
    again, seen, asked = whole(tmp_path, repo, "confirm", ids[2], ids[1], preamble=NO_SOCKETS)
    assert again.out == "Already recorded.\n" and asked == []
    assert [name for name in seen["all"] if name in w.NETWORK_MODULES_AFTER_GIT] == []


def test_c8_104_a_refused_confirm_loads_none_either(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    done, seen, asked = whole(tmp_path, repo, "confirm", ids[1], ids[2], preamble=NO_SOCKETS)
    assert done.code == 1 and seen["code"] == 1
    assert [name for name in seen["all"] if name in w.NETWORK_MODULES_AFTER_GIT] == []
    assert under(seen["all"], "poisson_prove") == [] and asked == []


def test_c8_104_candidates_offline_loads_no_network_module_and_not_prove(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop", files={".poisson/repairs.toml": r.PROCESS})
    done, seen, asked = whole(tmp_path, repo, "candidates", "--offline", preamble=NO_SOCKETS)
    assert done.code == 0 and seen["code"] == 0, done.err
    assert done.out.count("\n") == 2
    assert "poisson_repairs.report" in seen["all"] and "poisson_graph.defects" in seen["all"]
    assert [name for name in seen["all"] if name in w.NETWORK_MODULES_AFTER_GIT] == []
    assert under(seen["all"], "poisson_prove") == [] and under(seen["all"], "numpy") == [] and under(seen["all"], "scipy") == []
    assert asked == []


@pytest.mark.parametrize("more", [[], ["--json"], ["--inferred"], ["--json", "--inferred"]])
def test_c8_104_report_offline_runs_to_the_end_with_connecting_patched_to_raise(tmp_path: Path, more: list[str]) -> None:
    repo = r.street(tmp_path / "shop", files={".poisson/repairs.toml": r.PROCESS})
    results = tmp_path / "results.jsonl"
    results.write_bytes(b"")
    done, seen, asked = whole(tmp_path, repo, "report", "--offline", "--results", results, *more, preamble=NO_CONNECTIONS)
    assert done.code == 0 and seen["code"] == 0, done.err
    assert done.raw_err == b""
    assert asked == []
    # The control: the report did compute intervals, with Prove.
    assert under(seen["all"], "poisson_prove") != []
    assert [name for name in seen["all"] if name in ("ssl", "http.client", "urllib.request")] == []
    plain = r.cli("report", "--offline", "--results", results, *more, cwd=repo.root)
    assert done.out == plain.out
    if "--json" in more:
        doc = r.json_line(done)
        assert doc["github"] == "not_read" and doc["revert"]["rate"] == r.rate(1, 5)
    else:
        assert "Defect rate: " + r.rate_line(1, 5) in r.blocks(done.out)["Reverts"]


def test_c8_104_report_offline_opens_no_socket_at_all(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    for more in ([], ["--json"]):
        done, seen, asked = whole(tmp_path, repo, "report", "--offline", *more, preamble=NO_SOCKETS)
        assert done.code == 0 and seen["code"] == 0, done.err
        assert asked == []


def test_c8_104_without_offline_the_read_is_made_and_the_guard_refuses_it(tmp_path: Path) -> None:
    # The control for the whole file: the same run without --offline does try to connect.
    repo = r.street(tmp_path / "shop")
    for args in (["report"], ["report", "--json"], ["candidates"]):
        done, seen, asked = whole(tmp_path, repo, *args, preamble=NO_CONNECTIONS)
        assert done.code == 1 and done.raw_out == b"", args
        assert done.err.startswith("poisson-repairs: ")
        assert asked == []
    done, seen, asked = whole(tmp_path, repo, "report", "--json", preamble="")
    assert done.code == 0 and asked != []
    assert r.json_line(done)["github"] == "read"
