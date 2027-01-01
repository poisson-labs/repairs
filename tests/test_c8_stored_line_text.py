"""The line of a head that is already in the file is given back as it stands there, letters outside
ASCII included: another tool may have written the file again with them unescaped."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import repairs_action as a

hub = a.hub  # the stand-in GitHub, as a fixture

CHANGE = '[[process_change]]\nname = "Überprüfung 審査"\nat = 2023-11-17T00:00:00Z\n'


@pytest.mark.parametrize("target", ["file", "branch"])
def test_a_stored_line_with_letters_outside_ascii_is_found(tmp_path: Path, hub: Any, target: str) -> None:
    repo, origin = a.world(tmp_path, files_at={0: {a.CONFIG_PATH: CHANGE}})
    a.serve(hub, repo.ids)
    file = tmp_path / "results.jsonl"
    first = a.call(repo, hub, to=f"file:{file}")
    assert first.written and first.line.isascii()
    stored = json.dumps(json.loads(first.line), sort_keys=True, ensure_ascii=False)
    assert "Überprüfung 審査" in stored
    data = stored.encode("utf-8") + b"\n"
    file.write_bytes(data)
    origin.put({a.FILE: data})
    to = f"file:{file}" if target == "file" else f"branch:{a.TARGET}"
    again = a.call(repo, hub, to=to)
    assert (again.head, again.written, again.line) == (repo.ids[5], False, stored)
    a.already(a.append(repo, hub, "--to", to))
    assert (file.read_bytes() if target == "file" else origin.file()) == data
