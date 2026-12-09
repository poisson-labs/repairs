"""git settings that would change what is read are set aside (C8.90)."""

from __future__ import annotations

from pathlib import Path

from poisson_graph import defects as d

import repairs_world as w


def build(root: Path) -> tuple[w.Repo, list[str]]:
    repo = w.Repo(root)
    app = w.lines("app", 12)
    ids = [repo.commit("Start the shop", {"src/app.py": app, "src/naïve dir/a b.py": w.lines("odd", 6), "src/twin.py": w.lines("twin", 9)})]
    ids.append(repo.commit("Corrige l'élan".encode("latin-1"), {"src/app.py": app.replace("app 3\n", "edit 3\n")}))
    ids.append(repo.commit("Copy a file and change the odd one", {
        "src/copy.py": w.lines("twin", 9), "src/naïve dir/a b.py": w.lines("odd", 4),
    }))
    repo.move("src/twin.py", "src/moved.py")
    ids.append(repo.commit("Move a file"))
    ids.append(repo.commit("Fix the app", {"src/app.py": app.replace("app 3\n", "edit 3\n").replace("app 7\n", "edit 7\n"), "src/moved.py": w.lines("twin", 7)}))
    repo.tag("v0.1.0", ids[2])
    return repo, ids


def test_c8_90_the_document_is_the_same_with_the_settings_and_without(tmp_path: Path) -> None:
    repo, ids = build(tmp_path / "shop")
    plain = d.to_json(w.collect(repo).document)

    every = repo.git("rev-list", "--all")
    (repo.root / ".git" / "ignored-revs").write_text(every + "\n", encoding="utf-8")
    repo.config("blame.ignoreRevsFile", ".git/ignored-revs")
    repo.config("blame.markIgnoredLines", "true")
    repo.config("diff.renames", "copies")
    repo.config("diff.renameLimit", "1")
    repo.config("core.quotePath", "true")
    repo.config("i18n.logOutputEncoding", "latin1")
    repo.git("replace", ids[1], ids[0])
    assert repo.git("rev-parse", f"{ids[1]}^{{tree}}") == repo.git("rev-parse", f"{ids[0]}^{{tree}}")

    assert d.to_json(w.collect(repo).document) == plain


def test_c8_90_the_plain_document_reads_the_history_as_it_is(tmp_path: Path) -> None:
    repo, ids = build(tmp_path / "shop")
    document = w.collect(repo).document
    assert [landing.rewrites for landing in document.landings] == [
        (),
        (d.Rewrite(target=ids[0], cls="product", lines=1),),
        (d.Rewrite(target=ids[0], cls="product", lines=2),),
        (),
        (d.Rewrite(target=ids[0], cls="product", lines=3),),
    ]
    assert [landing.paths.product for landing in document.landings] == [3, 1, 2, 1, 2]
    assert [landing.fix_signal for landing in document.landings] == [False, False, False, False, True]


def test_c8_90_each_setting_alone_changes_nothing(tmp_path: Path) -> None:
    repo, ids = build(tmp_path / "shop")
    plain = d.to_json(w.collect(repo).document)
    (repo.root / ".git" / "ignored-revs").write_text(repo.git("rev-list", "--all") + "\n", encoding="utf-8")
    for key, value in (
        ("blame.ignoreRevsFile", ".git/ignored-revs"), ("diff.renames", "copies"), ("diff.renames", "false"),
        ("core.quotePath", "true"), ("i18n.logOutputEncoding", "latin1"),
    ):
        repo.config(key, value)
        assert d.to_json(w.collect(repo).document) == plain, key
        repo.git("config", "--unset", key)
    repo.git("replace", ids[4], ids[3])
    assert d.to_json(w.collect(repo).document) == plain, "a replace ref"


def test_c8_90_an_external_diff_program_is_not_run(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "shop")
    plain = d.to_json(w.collect(repo).document)
    ran = tmp_path / "ran.txt"
    program = tmp_path / "external-diff"
    program.write_text(f"#!/bin/sh\necho ran >> '{ran}'\necho '@@ -1,99 +1,99 @@'\n", encoding="utf-8")
    program.chmod(0o755)
    repo.config("diff.external", str(program))
    assert d.to_json(w.collect(repo).document) == plain
    assert not ran.exists()


def test_c8_90_a_textconv_driver_is_not_used(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "shop")
    plain = d.to_json(w.collect(repo).document)
    ran = tmp_path / "ran.txt"
    program = tmp_path / "to-text"
    program.write_text(f"#!/bin/sh\necho ran >> '{ran}'\necho one line for every file\n", encoding="utf-8")
    program.chmod(0o755)
    (repo.root / ".git" / "info").mkdir(exist_ok=True)
    (repo.root / ".git" / "info" / "attributes").write_text("*.py diff=shout\n", encoding="utf-8")
    repo.config("diff.shout.textconv", str(program))
    assert d.to_json(w.collect(repo).document) == plain
    assert not ran.exists()


def test_c8_90_a_grafts_file_changes_nothing(tmp_path: Path) -> None:
    repo, ids = build(tmp_path / "shop")
    plain = d.to_json(w.collect(repo).document)
    (repo.root / ".git" / "info").mkdir(exist_ok=True)
    (repo.root / ".git" / "info" / "grafts").write_text(f"{ids[4]} {ids[0]}\n", encoding="utf-8")
    assert repo.git("rev-list", "--count", "main") == "2"
    assert d.to_json(w.collect(repo).document) == plain
