"""What a pull request checks before a release has to: the files are built and checked as the
release builds and checks them, CHANGELOG.md has a dated entry for the package's version, and the
README names that version and the Action's commit where it says how a repository moves up."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"


def build_commands(name: str) -> list[str]:
    """The lines the workflow's `build` job runs, without the one that prints the files' sums."""
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    job = re.search(r"^  build:\n(.*?)(?=^  \S|\Z)", text, flags=re.M | re.S)
    assert job is not None, f"{name} has no build job"
    script = re.search(r"^        run: \|\n((?:          .*\n)+)", job.group(1), flags=re.M)
    assert script is not None, f"{name}'s build job runs nothing"
    return [line.strip() for line in script.group(1).splitlines() if not line.strip().startswith("sha256sum ")]


def pinned(name: str) -> dict[str, str]:
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    return dict(re.findall(r'^  (BUILD_VERSION|TWINE_VERSION): "([^"]+)"$', text, flags=re.M))


def test_a_pull_request_builds_and_checks_the_files_as_the_release_does() -> None:
    commands = build_commands("ci.yml")
    assert "twine check --strict dist/*" in commands
    assert any(line.startswith("git archive ") and " HEAD " in line for line in commands), "built from the committed files alone"
    assert commands == build_commands("release.yml")
    assert set(pinned("ci.yml")) == {"BUILD_VERSION", "TWINE_VERSION"}
    assert pinned("ci.yml") == pinned("release.yml")


def test_the_changelog_has_a_dated_entry_for_the_packages_version() -> None:
    with open(ROOT / "pyproject.toml", "rb") as file:
        version = tomllib.load(file)["project"]["version"]
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    dated = re.compile(rf"^## {re.escape(version)} [—-] \d{{4}}-\d{{2}}-\d{{2}}$", re.MULTILINE)
    assert dated.search(changelog), f"CHANGELOG.md has no dated entry '## {version} — YYYY-MM-DD'"


def test_the_readme_names_the_version_the_action_installs_and_the_commit_to_move_to() -> None:
    from poisson_repairs import __version__
    from poisson_repairs.action import ACTION_COMMIT

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert re.findall(r"The Action installs `poisson-repairs==([^`]+)`", readme) == [__version__]
    old, new = re.findall(r"^    uses: poisson-labs/repairs@([0-9a-f]{40})$", readme, flags=re.M)
    assert new == ACTION_COMMIT != old
