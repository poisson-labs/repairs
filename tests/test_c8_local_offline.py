"""The local commands and the network: three of them load no network module and not Prove;
`by-model` loads Prove and runs with sockets made to raise; none loads the collector, and each
command's module is imported only when that command runs (C8.54)."""

from __future__ import annotations

from pathlib import Path

import pytest

import repairs_local as lv
import repairs_world as w
from test_c8_offline import NO_SOCKETS

MODULES = {
    "sessions collect": "poisson_repairs.sessions",
    "records collect": "poisson_repairs.records",
    "by-model": "poisson_repairs.bymodel",
    "cost": "poisson_repairs.cost",
}
NO_PROVE = ("sessions collect", "records collect", "cost")


def loaded(seen: dict[str, list[str]], name: str) -> list[str]:
    return [found for found in seen["all"] if found == name or found.startswith(name + ".")]


def fresh(tmp_path: Path, command: str, *, preamble: str = "", out: bool = True) -> tuple[w.Done, dict[str, list[str]], Path]:
    made = lv.Inputs(tmp_path)
    target = tmp_path / "out.json"
    home = tmp_path / "home"
    home.mkdir()
    done, seen = w.fresh_command(
        *(str(arg) for arg in made.args(command)), *(["--out", str(target)] if out else []), cwd=made.root, report=tmp_path / "seen.json",
        preamble=preamble, env={"HOME": str(home), "USERPROFILE": str(home)},
    )
    assert done.code == 0 and seen["code"] == 0, done.err
    assert done.raw_err == b""
    return done, seen, target


@pytest.mark.parametrize("command", NO_PROVE)
def test_c8_54_the_command_loads_no_network_module_and_not_prove(tmp_path: Path, command: str) -> None:
    done, seen, target = fresh(tmp_path, command, preamble=NO_SOCKETS)
    assert target.stat().st_size > 0, "the run did its work"
    assert [name for name in seen["all"] if name in w.NETWORK_MODULES] == []
    assert loaded(seen, "poisson_prove") == []
    assert MODULES[command] in seen["all"]


@pytest.mark.parametrize("command", ("cost",))
def test_c8_54_printing_loads_no_more_than_writing(tmp_path: Path, command: str) -> None:
    done, seen, _ = fresh(tmp_path, command, preamble=NO_SOCKETS, out=False)
    assert "at list prices" in done.out
    assert [name for name in seen["all"] if name in w.NETWORK_MODULES] == [] and loaded(seen, "poisson_prove") == []


def test_c8_54_cost_with_a_price_table_loads_no_network_module_and_not_prove(tmp_path: Path) -> None:
    made = lv.Inputs(tmp_path)
    made.sessions.write_text(made.sessions.read_text(encoding="utf-8").replace('"cost_usd": 1.5', '"cost_usd": null'), encoding="utf-8")
    config = made.root / "repairs.toml"
    config.write_text(f'[prices."{lv.OPUS}"]\ninput = 1000000\noutput = 0\ncache_read = 0\ncache_write = 0\n', encoding="utf-8")
    target = tmp_path / "out.json"
    done, seen = w.fresh_command(*(str(arg) for arg in made.args("cost")), "--config", str(config), "--out", str(target), cwd=made.root, report=tmp_path / "seen.json", preamble=NO_SOCKETS)
    assert done.code == 0 and seen["code"] == 0, done.err
    assert lv.document(target)["releases"][0]["by_price_table"] == 1
    assert [name for name in seen["all"] if name in w.NETWORK_MODULES] == [] and loaded(seen, "poisson_prove") == []


@pytest.mark.parametrize("out", (True, False), ids=("document", "table"))
def test_c8_54_by_model_runs_with_sockets_made_to_raise(tmp_path: Path, out: bool) -> None:
    done, seen, target = fresh(tmp_path, "by-model", preamble=NO_SOCKETS, out=out)
    assert loaded(seen, "poisson_prove"), "by-model takes its intervals from Prove"
    if out:
        assert lv.document(target)["rows"][0]["rate"] is not None
    else:
        assert done.out.startswith(lv.FIRST)


def test_c8_54_the_socket_guard_does_stop_a_socket() -> None:
    code = "import sys\n" + NO_SOCKETS + "import socket\nsocket.socket()\n"
    done = w.subprocess.run([w.sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False)
    assert done.returncode != 0 and "a socket was used" in done.stderr


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_54_the_command_does_not_load_the_collector(tmp_path: Path, command: str) -> None:
    _, seen, _ = fresh(tmp_path, command)
    assert loaded(seen, "poisson_repairs.collect") == []


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_54_a_command_s_module_is_imported_only_when_that_command_runs(tmp_path: Path, command: str) -> None:
    _, seen, _ = fresh(tmp_path, command)
    assert MODULES[command] in seen["all"]
    if command in ("sessions collect", "records collect"):
        # (`by-model` and `cost` share the join, wherever it is kept, so nothing is held of those two here.)
        assert [name for other, name in MODULES.items() if other != command and name in seen["all"]] == []


def test_c8_54_importing_the_command_line_loads_no_command_s_module() -> None:
    module, _ = w.entry_point()
    seen = w.probe(f"import sys, json\nimport {module}\nprint(json.dumps({{'all': sorted(sys.modules)}}))\n")
    for name in (*MODULES.values(), "poisson_repairs.collect", "poisson_prove"):
        assert loaded(seen, name) == [], name
    assert [name for name in seen["all"] if name in w.NETWORK_MODULES] == []


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_54_the_command_starts_no_program(tmp_path: Path, command: str) -> None:
    fresh(tmp_path, command, preamble=lv.NO_PROGRAMS)


def test_c8_54_the_program_guard_does_stop_a_program() -> None:
    code = "import sys\n" + lv.NO_PROGRAMS + "import subprocess\nsubprocess.run([sys.executable, '-c', 'pass'])\n"
    done = w.subprocess.run([w.sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False)
    assert done.returncode != 0 and "a program was started" in done.stderr
