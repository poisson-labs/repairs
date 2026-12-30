"""The schema file the package ships for the result document, and the test's own checker
against it (C8.119)."""

from __future__ import annotations

import copy
import json
from importlib import resources
from typing import Any, Callable

import pytest

import repairs_action as a
import repairs_report as r
import test_c8_result_document as documents


def full() -> dict[str, Any]:
    """A document with a value in every place: every family, a comparison, links, an escape."""
    doc = r.result(r.mixed_case(), inferred=True, earlier="")
    assert doc["comparisons"] and doc["new_links"] and doc["by_node"] and doc["inferred"]["interval"] and doc["labeled"]["rate"]
    assert any(type(link["escape"]) is str for link in doc["new_links"]) and doc["escapes"]["labeled"]["releases"]
    assert doc["comparisons"][0]["difference"] is not None and doc["periods"][0]["rate"] is not None
    return doc


# --- the file -------------------------------------------------------------------------------------------


def test_c8_119_the_installed_package_holds_the_schema_file_and_it_is_json() -> None:
    found = resources.files("poisson_repairs").joinpath("schemas/result-1.schema.json")
    assert found.is_file()
    data = found.read_bytes()
    value = json.loads(data.decode("utf-8"))
    assert isinstance(value, dict) and value == a.schema()
    assert data.endswith(b"\n")


def test_c8_119_it_names_draft_2020_12_and_describes_an_object() -> None:
    schema = a.schema()
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["type"] == "object"
    assert sorted(schema["properties"]) == sorted(documents.KEYS)
    assert schema["properties"]["schema"].get("const") == "poisson-repairs.result/1" or schema["properties"]["schema"].get("enum") == ["poisson-repairs.result/1"]
    assert all(place.count("$schema") == 0 for place, _ in a.subschemas(schema)[1:])


def test_c8_119_it_uses_no_keyword_outside_the_stated_list() -> None:
    assert a.KEYWORDS == ("$schema", "$id", "$defs", "$ref", "type", "properties", "required", "additionalProperties", "items", "enum", "const", "minimum", "maximum", "pattern")
    schema = a.schema()
    seen = a.subschemas(schema)
    assert len(seen) > 40
    for place, rule in seen:
        assert set(rule) <= set(a.KEYWORDS), (place, sorted(set(rule) - set(a.KEYWORDS)))
        if "type" in rule:
            names = [rule["type"]] if isinstance(rule["type"], str) else rule["type"]
            assert isinstance(names, list) and names and all(name in a.TYPES for name in names), place
        if "$ref" in rule:
            assert rule["$ref"].startswith("#/$defs/") and rule["$ref"][len("#/$defs/"):] in schema["$defs"], place
        for name in ("items", "additionalProperties"):
            assert name not in rule or isinstance(rule[name], (dict, bool)), place
        assert "required" not in rule or (isinstance(rule["required"], list) and all(isinstance(key, str) for key in rule["required"])), place
    # Nothing the walk above does not reach: every object in the file is one of the schemas seen.
    def objects(value: Any) -> int:
        if isinstance(value, dict):
            return 1 + sum(objects(inner) for inner in value.values())
        if isinstance(value, list):
            return sum(objects(inner) for inner in value)
        return 0

    holders = sum(1 for _, rule in seen for name in ("$defs", "properties") if name in rule)
    assert objects(schema) == len(seen) + holders


def allows_objects(rule: dict[str, Any]) -> bool:
    names = [rule["type"]] if isinstance(rule.get("type"), str) else rule.get("type", [])
    return "object" in names or "properties" in rule or "required" in rule


def test_c8_119_every_object_requires_each_of_its_properties_and_allows_no_other() -> None:
    schema = a.schema()
    found = [(place, rule) for place, rule in a.subschemas(schema) if allows_objects(rule)]
    assert len(found) >= 12
    open_ones = []
    for place, rule in found:
        if "properties" not in rule:
            open_ones.append(place)
            continue
        assert rule.get("additionalProperties") is False, place
        assert len(rule.get("required", [])) == len(set(rule.get("required", []))), place
        if place == "#/properties/inferred":
            # The one object with two forms, `{"on": false}` and the four keys: it lists the
            # four, allows no other, and requires the one both forms have.
            assert sorted(rule["properties"]) == ["high", "interval", "low", "on"] and rule.get("required") == ["on"]
            continue
        assert sorted(rule.get("required", [])) == sorted(rule["properties"]), place
    # The one object whose keys are not fixed is `by_node`, keyed by the names of the system's
    # parts: it lists no property, and every value under it is the pair of rates.
    assert len(open_ones) == 1, open_ones
    (place,) = open_ones
    rule = dict(a.subschemas(schema))[place]
    assert place == "#/properties/by_node" or (schema["properties"]["by_node"].get("$ref") == place and place.startswith("#/$defs/"))
    inner = rule.get("additionalProperties")
    assert isinstance(inner, dict)
    while "$ref" in inner:
        inner = schema["$defs"][inner["$ref"][len("#/$defs/"):]]
    assert sorted(inner["properties"]) == ["confirmed", "labeled", "revert"] == sorted(inner["required"]) and inner["additionalProperties"] is False
    assert "type" in schema["properties"]["by_node"] or "$ref" in schema["properties"]["by_node"]
    assert "$ref" not in schema["properties"]["inferred"], "the object with two forms is written in place"
    # No schema is left without a type, a fixed value or a reference: nothing is allowed to be anything.
    for where, one in a.subschemas(schema):
        assert any(key in one for key in ("type", "$ref", "const", "enum")), where


# --- the checker ----------------------------------------------------------------------------------------


def test_the_checker_checks_each_keyword_of_the_list() -> None:
    root = {
        "$defs": {"pair": {"type": "object", "properties": {"k": {"type": "integer", "minimum": 0, "maximum": 9}}, "required": ["k"], "additionalProperties": False}},
        "type": "object",
        "properties": {
            "one": {"$ref": "#/$defs/pair"}, "word": {"enum": ["up", "down"]}, "fixed": {"const": 1}, "text": {"type": ["string", "null"], "pattern": "^a+$"},
            "list": {"type": "array", "items": {"type": "number"}}, "any": {"type": "object", "additionalProperties": {"type": "boolean"}},
        },
        "required": ["one"], "additionalProperties": False,
    }

    def bad(value: Any) -> bool:
        return a.problems(value, root, root) != []

    good = {"one": {"k": 3}, "word": "up", "fixed": 1, "text": "aa", "list": [1, 2.5], "any": {"x": True}}
    assert not bad(good) and not bad({"one": {"k": 0}, "text": None})
    for change in (
        {"one": {"k": -1}}, {"one": {"k": 10}}, {"one": {"k": True}}, {"one": {"k": "3"}}, {"one": {"k": 1.5}}, {"one": {}}, {"one": {"k": 1, "j": 1}}, {"one": None},
        {"word": "sideways"}, {"fixed": 2}, {"fixed": True}, {"fixed": 1.0}, {"text": "ab"}, {"text": 5}, {"list": [1, "2"]}, {"list": [True]}, {"list": {}},
        {"any": {"x": 1}}, {"more": 1},
    ):
        assert bad({**good, **change}), change
    assert bad({key: value for key, value in good.items() if key != "one"}) and bad([]) and bad(None)
    with pytest.raises(AssertionError):
        a.problems({}, {"type": "object", "oneOf": []}, root)


@pytest.mark.parametrize("case", sorted(documents.RUNS))
def test_c8_119_the_checker_passes_every_kind_of_document(case: str) -> None:
    assert a.valid(r.document(documents.made(case))) == []


def test_c8_119_the_checker_passes_the_document_with_a_value_in_every_place() -> None:
    assert a.valid(full()) == []
    assert a.valid(json.loads(json.dumps(full()))) == []


def objects_in(value: Any, at: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    """Where every object of a document is."""
    found: list[tuple[Any, ...]] = []
    if isinstance(value, dict):
        found.append(at)
        for key, inner in value.items():
            found += objects_in(inner, (*at, key))
    elif isinstance(value, list):
        for number, inner in enumerate(value):
            found += objects_in(inner, (*at, number))
    return found


def reach(doc: Any, at: tuple[Any, ...]) -> Any:
    for step in at:
        doc = doc[step]
    return doc


def test_c8_119_a_key_removed_fails_wherever_it_is() -> None:
    doc = full()
    places = objects_in(doc)
    assert len(places) > 40
    tried = 0
    for at in places:
        if at == ("by_node",):
            continue  # its keys are the names of the system's parts, any of which may be absent
        for key in list(reach(doc, at)):
            if at == ("inferred",) and key != "on":
                continue  # with inference off the object is `{"on": false}` alone
            changed = copy.deepcopy(doc)
            del reach(changed, at)[key]
            assert a.valid(changed) != [], (at, key)
            tried += 1
    assert tried > 200
    for key in documents.KEYS:
        assert a.valid({name: value for name, value in doc.items() if name != key}) != [], key


def test_c8_119_a_key_added_fails_wherever_it_is() -> None:
    doc = full()
    for at in objects_in(doc):
        for value in (None, 0, "x", {}):
            changed = copy.deepcopy(doc)
            reach(changed, at)["model"] = value
            if at == ("by_node",) and value == {}:
                assert a.valid(changed) != []  # a part's value is the pair of rates, nothing else
            assert a.valid(changed) != [], (at, value)
    for key in ("tokens", "cost", "authors", "titles", "paths"):
        assert a.valid({**doc, key: 1}) != [], key


def rates_in(doc: Any) -> list[tuple[Any, ...]]:
    return [at for at in objects_in(doc) if set(documents.RATE) <= set(reach(doc, at))]


def test_c8_119_a_rates_share_as_a_text_fails() -> None:
    doc = full()
    places = rates_in(doc)
    assert len(places) >= 12
    for at in places:
        for value in ("0.25", "", None, True, [0.25]):
            changed = copy.deepcopy(doc)
            reach(changed, at)["share"] = value
            assert a.valid(changed) != [], (at, value)
        for key, value in (("k", "1"), ("k", 1.5), ("n", True), ("n", None), ("lo", "0"), ("hi", None), ("level", "0.95"), ("method", "exact"), ("method", None)):
            changed = copy.deepcopy(doc)
            reach(changed, at)[key] = value
            assert a.valid(changed) != [], (at, key, value)


def test_c8_119_a_word_outside_words_fails() -> None:
    doc = full()
    words = r.rp().WORDS
    assert len(words) == 4
    for word in ("better", "", "Fell", words[0].upper(), words[0] + " ", None, 1, True, [words[0]]):
        changed = copy.deepcopy(doc)
        changed["comparisons"][0]["word"] = word
        assert a.valid(changed) != [], word
    for word in words:
        changed = copy.deepcopy(doc)
        changed["comparisons"][0]["word"] = word
        assert a.valid(changed) == [], word


def test_c8_119_an_escape_of_true_fails() -> None:
    doc = full()
    for number in range(len(doc["new_links"])):
        for value in (True, False, 1, ["v1.0.0"], {}):
            changed = copy.deepcopy(doc)
            changed["new_links"][number]["escape"] = value
            assert a.valid(changed) != [], (number, value)
        for value in (None, "v9.9.9"):
            changed = copy.deepcopy(doc)
            changed["new_links"][number]["escape"] = value
            assert a.valid(changed) == []


CHANGES: dict[str, Callable[[dict[str, Any]], Any]] = {
    "another schema name": lambda doc: doc.update(schema="poisson-repairs.result/2"),
    "github outside the two": lambda doc: doc.update(github="maybe"),
    "a head that is not forty hex": lambda doc: doc.update(head="abc123"),
    "a head in capitals": lambda doc: doc.update(head=doc["head"].upper().replace("0", "A")),
    "as_of with an offset": lambda doc: doc.update(as_of="2024-04-11T00:00:00+00:00"),
    "as_of as a number": lambda doc: doc.update(as_of=1712793600),
    "window_days as a text": lambda doc: doc.update(window_days="30"),
    "window_days as a bool": lambda doc: doc.update(window_days=True),
    "a count as a text": lambda doc: doc["landings"].update(all="40"),
    "a count below zero": lambda doc: doc["landings"].update(matured=-1),
    "a count as a bool": lambda doc: doc["revert"].update(repairing=True),
    "an unresolved reason added": lambda doc: doc["revert"]["unresolved"].update(other=0),
    "an unresolved count as null": lambda doc: doc["labeled"]["unresolved"].update(issue=None),
    "inferred on as a text": lambda doc: doc["inferred"].update(on="true"),
    "a basis outside the list": lambda doc: doc["new_links"][0].update(basis="guessed"),
    "a class outside the list": lambda doc: doc["new_links"][0].update({"class": "other"}),
    "days as a text": lambda doc: doc["new_links"][0].update(days="1.0"),
    "from_pr as a text": lambda doc: doc["new_links"][0].update(from_pr="#2"),
    "a link's from cut short": lambda doc: doc["new_links"][0].update({"from": doc["new_links"][0]["from"][:12]}),
    "the curve's family another one": lambda doc: doc["curve"].update(family="revert"),
    "a curve day as a text": lambda doc: doc["curve"].update(days=["0"]),
    "hindsight as a text": lambda doc: doc["comparisons"][0].update(hindsight="no"),
    "p as a text": lambda doc: doc["comparisons"][0].update(p="0.5"),
    "a comparison's at without a time": lambda doc: doc["comparisons"][0].update(at="2024-03-21"),
    "a period's name as null": lambda doc: doc["periods"][0].update(name=None),
    "a release's held as a text": lambda doc: doc["escapes"]["revert"]["releases"][0].update(held="0"),
    "a version as a number": lambda doc: doc["versions"].update({"poisson-graph": 0.1}),
    "by_class as null": lambda doc: doc.update(by_class=None),
    "by_class with a class added": lambda doc: doc["by_class"].update(other={"labeled": None, "revert": None}),
    "a part's value as a rate": lambda doc: doc["by_node"].update(agent=doc["revert"]["rate"]),
    "a part's value as null": lambda doc: doc["by_node"].update(agent=None),
    "new_links as null": lambda doc: doc.update(new_links=None),
    "revert as null": lambda doc: doc.update(revert=None),
    "landings as a list": lambda doc: doc.update(landings=[]),
    "the document as a list of itself": lambda doc: None,
}


@pytest.mark.parametrize("what", sorted(CHANGES))
def test_c8_119_a_value_of_the_wrong_kind_fails(what: str) -> None:
    doc = full()
    CHANGES[what](doc)
    if what == "the document as a list of itself":
        root = a.schema()
        assert a.problems([doc], root, root) != [] and a.problems(json.dumps(doc), root, root) != []
        return
    assert a.valid(doc) != [], what
