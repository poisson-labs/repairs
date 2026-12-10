"""One small history, the same every time it is built, for the tests that compare a whole
landings document byte for byte with a file written by hand.

Five landings on `main`: a first commit, a merge that brings two commits, a fix, a revert of the
fix, and a change to a vendored file, a binary file and one line the merge brought. Two release
tags, one tag that is no release and one that points at a tree. Every time is fixed, so every id
is too: they are the ids written in `fixtures/c8_landings_*.json`.
"""

from __future__ import annotations

from pathlib import Path

import repairs_hub as hubs
import repairs_world as w

SETUP = """[system]
name = "shop"

[depends.shop]
kind = "agent"
repo = "shop"
paths = ["agent"]
version_from = "git"
deploys = "branch"
tools = ["quote"]
cited = ["shop:agent/main.py:1"]

[depends.pricing]
kind = "service"
repo = "shop"
paths = ["services/pricing"]
tools = ["quote"]
version_from = "git"
deploys = "branch"
cited = ["shop:services/pricing/app.py:1"]

[[scenarios]]
id = "refund_request"
"""

RULES = '[paths]\nignore = ["vendor/**"]\n'
PICTURE = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x01\x02\x03"

#: The ids of the five landings, oldest first, and of the two commits the merge brought, in the order made.
LANDINGS = (
    "0d010076742d148f232e29c6fda3dc637ee68a24",
    "fe2d4eaf3c80cab974f1609f360b16924948bfd8",
    "95b7bdea72b1c2a53f76fcdf9b065d935e8802b4",
    "6677e9daf460cc0217667fa8e00be045a50f8c4e",
    "e575bcab565769dcd4a85a1f1c8b4b7c223c7b44",
)
BROUGHT = (
    "f6c236f2920a26def561a61f452f9c005ed6d052",
    "d27e2c9aeb528e60d1b09157c7490de3cc1b87b0",
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def build(root: Path) -> w.Repo:
    repo = w.Repo(root)
    pricing = w.lines("price", 6)
    readme = "The shop\n\nHow to run it.\n"
    cart = w.lines("cart", 5)
    repo.commit("Start the shop", {
        "poisson.toml": SETUP, ".poisson/repairs.toml": RULES, "agent/main.py": w.lines("agent", 6),
        "services/pricing/app.py": pricing, "tests/test_app.py": w.lines("check", 4), "README.md": readme,
        "docs/pic.png": PICTURE, "vendor/lib.js": w.lines("lib", 4),
    })
    repo.branch("cart")
    repo.commit("Add the cart", {"agent/cart.py": cart})
    repo.commit("Fix the cart total", {"agent/cart.py": cart.replace("cart 2\n", "total 2\n"), "tests/test_cart.py": "check\n"})
    repo.checkout("main")
    repo.merge("cart", "Merge the cart")
    fix = repo.commit("Fix the pricing crash", {
        "services/pricing/app.py": pricing.replace("price 3\n", "guard 3\n").replace("price 4\n", "guard 4\n"),
        "README.md": readme.replace("How to run it.\n", "How to run it today.\n"),
    })
    repo.commit('Revert "Fix the pricing crash"', {"services/pricing/app.py": pricing, "README.md": readme},
                body=f"This reverts commit {fix}.")
    repo.commit("Update vendored code and the cart", {
        "vendor/lib.js": w.lines("lib", 2), "docs/pic.png": PICTURE + b"\x00\x04",
        "agent/cart.py": cart.replace("cart 2\n", "total 2\n").replace("cart 5\n", "sum 5\n"),
    })
    ids = repo.first_parent()
    repo.tag("v0.1.0", ids[1])
    repo.tag("v0.2.0", ids[3], annotated_at=w.T0 + 30 * w.DAY)
    repo.tag("v0.3.0-rc1", ids[4])
    repo.git("update-ref", "refs/tags/v7.0.0", repo.git("rev-parse", f"{ids[0]}^{{tree}}"))
    return repo


def serve(hub: hubs.Hub) -> None:
    """GitHub's side of the same history: three merged pull requests and one still open."""
    hub.pulls = [
        hubs.pull(1, merged=LANDINGS[1], title="Add the cart", body="Repairs #40\n"),
        hubs.pull(2, merged=LANDINGS[2], title="Pricing: handle empty baskets", body="Repairs #1\nRepairs other/tool#3\nrepairs #5\n"),
        hubs.pull(3, title="Still open", body="Repairs #1\n"),
        hubs.pull(4, merged=LANDINGS[3], title='Revert "Fix the pricing crash"', body="Repairs #2\nRepairs #3\n"),
    ]
    hub.issues = {40: hubs.issue(40)}
