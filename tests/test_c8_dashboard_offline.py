"""No network and no program: what importing the dashboard loads, when the command line loads
it, and a whole run with sockets and programs made to raise (C8.142)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import repairs_dashboard as db
import repairs_local as lv
import repairs_world as w
from test_c8_offline import NO_SOCKETS

#: The module that holds the check on where a private file may be written, and the whole-file write.
CHECK_MODULE = "poisson_repairs._local"

LOADED = """
import json, sys
before = set(sys.modules)
{imports}
print(json.dumps({{"new": sorted(set(sys.modules) - before), "all": sorted(sys.modules)}}))
"""

#: Makes every way of opening a connection or starting a program raise, by name.
PATCHED = '''
import socket, subprocess
def _refuse(*args, **more):
    raise RuntimeError("the dashboard reached for a socket or a program")
socket.socket = _refuse
socket.create_connection = _refuse
socket.getaddrinfo = _refuse
subprocess.Popen = _refuse
'''


def loaded(imports: str) -> dict[str, list[str]]:
    return w.probe(LOADED.format(imports=imports))


def ours(names: list[str]) -> set[str]:
    return {name for name in names if name == "poisson_repairs" or name.startswith("poisson_repairs.")}


def under(names: list[str], top: str) -> list[str]:
    return [name for name in names if name == top or name.startswith(top + ".")]


def test_c8_142_the_module_that_holds_the_checkout_check_is_the_one_named_here() -> None:
    import importlib

    module = importlib.import_module(CHECK_MODULE)
    assert callable(module.check_out) and callable(module.write_whole)
    assert CHECK_MODULE not in ("poisson_repairs.cli", "poisson_repairs.bymodel")
    seen = loaded(f"import {CHECK_MODULE}")
    assert under(seen["all"], "poisson_prove") == [] and "poisson_repairs.bymodel" not in seen["all"] and "poisson_repairs.cli" not in seen["all"]


def test_c8_142_importing_the_dashboard_loads_no_network_module_and_not_prove() -> None:
    seen = loaded("import poisson_repairs.dashboard")
    assert "poisson_repairs.dashboard" in seen["all"]
    assert [name for name in seen["all"] if name in w.NETWORK_MODULES] == []
    for name in ("select", "selectors", "socket", "ssl", "subprocess", "asyncio"):
        assert name not in seen["all"], name
    assert under(seen["all"], "poisson_prove") == []
    for name in ("numpy", "scipy", "pyarrow"):
        assert under(seen["all"], name) == [], name


def test_c8_142_of_the_package_it_loads_itself_and_only_what_the_report_and_the_check_load() -> None:
    seen = loaded("import poisson_repairs.dashboard")
    allowed = loaded(f"import poisson_repairs.report\nimport {CHECK_MODULE}")
    assert ours(seen["all"]) - ours(allowed["all"]) == {"poisson_repairs.dashboard"}
    assert ours(seen["all"]) <= ours(allowed["all"]) | {"poisson_repairs.dashboard"}
    for name in ("poisson_repairs.cli", "poisson_repairs.bymodel", "poisson_repairs.cost", "poisson_repairs.sessions", "poisson_repairs.records", "poisson_repairs.action"):
        assert name not in seen["all"], name
    # Of Graph it loads no more than those two do either.
    assert set(under(seen["all"], "poisson_graph")) <= set(under(allowed["all"], "poisson_graph"))


def test_c8_142_using_the_three_calls_loads_no_more(tmp_path: Path) -> None:
    made = db.Files(tmp_path, [db.rich(0), db.rich(1)], by_model=db.by_model(), cost=db.cost())
    code = f"""
import poisson_repairs.dashboard as m
m.write({str(made.source)!r}, out={str(made.out)!r}, by_model={str(made.by_model)!r}, cost={str(made.cost)!r}, repo=None, branch=None)
m.render(m.load_results(open({str(made.source)!r}, "rb").read(), repo="acme/shop", branch="main"), by_model=None, cost=None)
"""
    seen = loaded(code)
    allowed = loaded(f"import poisson_repairs.report\nimport {CHECK_MODULE}")
    assert made.out.stat().st_size > 0
    assert [name for name in seen["all"] if name in w.NETWORK_MODULES] == [] and under(seen["all"], "poisson_prove") == []
    assert "subprocess" not in seen["all"]
    assert ours(seen["all"]) - ours(allowed["all"]) == {"poisson_repairs.dashboard"}


def test_c8_142_the_command_line_loads_the_dashboard_only_when_it_runs(tmp_path: Path) -> None:
    seen = loaded("import poisson_repairs.cli")
    assert under(seen["all"], "poisson_repairs.dashboard") == []
    done, seen = w.fresh_command("--version", cwd=tmp_path, report=tmp_path / "version.json")
    assert done.code == 0 and seen["code"] == 0 and done.out.startswith("poisson-repairs ")
    assert under(seen["all"], "poisson_repairs.dashboard") == []
    done, seen = w.fresh_command("--help", cwd=tmp_path, report=tmp_path / "help.json")
    assert done.code == 0 and under(seen["all"], "poisson_repairs.dashboard") == []
    # Another command, run whole, does not load it either.
    made = lv.Inputs(tmp_path / "local")
    done, seen = w.fresh_command(*(str(arg) for arg in made.args("cost")), cwd=made.root, report=tmp_path / "cost.json", env={"HOME": str(tmp_path), "USERPROFILE": str(tmp_path)})
    assert done.code == 0 and under(seen["all"], "poisson_repairs.dashboard") == []


PRIVATE: dict[str, dict[str, Any]] = {"public": {}, "private": {"by_model": db.by_model(), "cost": db.cost()}}


def whole(tmp_path: Path, case: str, preamble: str) -> tuple[w.Done, dict[str, Any], db.Files]:
    made = db.Files(tmp_path / "work", [db.rich(0), db.rich(1, window_days=45), db.rich(2)], **PRIVATE[case])
    home = tmp_path / "home"
    home.mkdir()
    done, seen = w.fresh_command(
        *made.args(), cwd=made.root, report=tmp_path / "seen.json", preamble=preamble,
        env={"HOME": str(home), "USERPROFILE": str(home), "PATH": str(tmp_path / "no-programs-here")},
    )
    return done, seen, made


@pytest.mark.parametrize("case", sorted(PRIVATE))
def test_c8_142_run_whole_the_command_loads_none_of_those_modules_and_starts_no_program(tmp_path: Path, case: str) -> None:
    done, seen, made = whole(tmp_path, case, NO_SOCKETS + lv.NO_PROGRAMS)
    assert done.code == 0 and seen["code"] == 0 and done.raw_err == b"", done.err
    assert done.out == (db.WROTE_PRIVATE if case == "private" else db.WROTE).format(n=3)
    assert made.out.read_bytes() == db.html_of([db.rich(0), db.rich(1, window_days=45), db.rich(2)], **PRIVATE[case]).encode("ascii")
    assert "poisson_repairs.dashboard" in seen["all"]
    assert [name for name in seen["all"] if name in w.NETWORK_MODULES] == []
    for name in ("select", "selectors", "socket", "ssl", "subprocess"):
        assert name not in seen["all"], name
    assert under(seen["all"], "poisson_prove") == [] and "poisson_repairs.bymodel" not in seen["all"]


@pytest.mark.parametrize("case", sorted(PRIVATE))
def test_c8_142_run_whole_with_sockets_and_programs_patched_to_raise_the_command_writes_its_page(tmp_path: Path, case: str) -> None:
    done, seen, made = whole(tmp_path, case, PATCHED)
    assert done.code == 0 and seen["code"] == 0 and done.raw_err == b"", done.err
    assert made.out.read_bytes() == db.html_of([db.rich(0), db.rich(1, window_days=45), db.rich(2)], **PRIVATE[case]).encode("ascii")
    # The preamble itself loaded `socket` and `subprocess`; the run loaded nothing more of the network, and no Prove.
    assert [name for name in seen["new"] if name in w.NETWORK_MODULES] == []
    assert under(seen["all"], "poisson_prove") == []


def test_c8_142_the_patches_do_stop_a_socket_and_a_program() -> None:
    # The control: under the same preamble, each of the four raises.
    for use in ("socket.socket()", "socket.create_connection(('localhost', 9))", "socket.getaddrinfo('localhost', 9)", "subprocess.Popen(['true'])", "subprocess.run(['true'])"):
        code = "import sys\n" + PATCHED + f"\ntry:\n    {use}\nexcept RuntimeError as error:\n    print('{{\"stopped\": true}}')\n"
        assert w.probe(code) == {"stopped": True}, use


@pytest.mark.parametrize("case", ("checkout", "out", "missing"))
def test_c8_142_a_refusal_run_whole_starts_no_program_either(tmp_path: Path, case: str) -> None:
    made = db.Files(tmp_path / "work", [db.rich(0)], cost=db.cost())
    folder = tmp_path / "shop"
    (folder / ".git").mkdir(parents=True)
    words = {
        "checkout": made.args(out=folder / "page.html"),
        "out": made.args(out=made.out.parent / "new" / "page.html"),
        "missing": [*made.args()[:2], made.inputs / "gone.jsonl", *made.args()[3:]],
    }[case]
    done, seen = w.fresh_command(*words, cwd=made.root, report=tmp_path / "seen.json", preamble=NO_SOCKETS + lv.NO_PROGRAMS, env={"HOME": str(tmp_path), "PATH": ""})
    assert done.code == 1 and seen["code"] == 1 and done.out == ""
    assert done.err.startswith("poisson-repairs: ") and "RuntimeError" not in done.err
    assert "subprocess" not in seen["all"] and [name for name in seen["all"] if name in w.NETWORK_MODULES] == []
    assert json.loads((tmp_path / "seen.json").read_text(encoding="utf-8"))["code"] == 1
