"""The parts of the system each landing's paths belong to, from `poisson.toml` at the head.

Graph's map is asked by its public names only. A setup file that is missing, or that Graph's
own reader finds any problem with, gives no nodes to any landing.
"""

from __future__ import annotations

import datetime as dt
import tomllib
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from ._records import is_name

if TYPE_CHECKING:
    from poisson_graph.map import SystemMap

#: The map's time. Nothing the collector asks of the map depends on it.
AS_OF = dt.datetime(2000, 1, 1, tzinfo=dt.UTC)

SETUP_FILE = "poisson.toml"


def node_reader(setup: bytes | None, *, repo: str) -> _Nodes | None:
    """A reader of node names for the repo's paths, or None when the setup file at the head is
    missing or is not one Graph's reader loads."""
    if setup is None:
        return None
    from poisson_graph import map as graph_map

    if graph_map.check_setup(setup) != ():
        return None
    parsed = tomllib.loads(setup.decode("utf-8"))
    built = graph_map.from_setup(
        system=parsed["system"]["name"],
        environment="local",
        depends=parsed.get("depends", {}),
        scenarios=[entry["id"] for entry in parsed.get("scenarios", [])],
        granted=(repo,),
        as_of=AS_OF,
    )
    return _Nodes(built, repo=repo, parts=parsed.get("depends", {}))


class _Nodes:
    def __init__(
        self, built: SystemMap, *, repo: str, parts: Mapping[str, Mapping[str, Any]]
    ) -> None:
        self._built = built
        self._repo = repo
        self._parts = parts

    def elsewhere(self) -> tuple[str, ...] | None:
        """The repos the file's parts name, when it has a part and none is in this repo."""
        named = {part["repo"] for part in self._parts.values() if "repo" in part}
        return tuple(sorted(named)) if self._parts and self._repo not in named else None

    def names(self, paths: Sequence[str]) -> tuple[str, ...]:
        """The distinct node names of the paths, in text order."""
        if not paths:
            return ()
        # Called through the module, so that the map's function is the one in force now.
        from poisson_graph import map as graph_map

        touch = graph_map.PathTouch(
            repo=self._repo, paths=tuple(dict.fromkeys(paths)), renamed_from=(), whole=False
        )
        items, _ = graph_map.changed_from_paths(self._built, touches=(touch,), services=())
        return tuple(
            sorted({item.name for item in items if is_name(item.name) and item.name != "(none)"})
        )
