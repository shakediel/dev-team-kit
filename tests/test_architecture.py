"""The architecture file's module map: the rules drawn as Mermaid, and the block that holds them."""

import re

import pytest

from devteam.architecture import (MAP_END, MAP_START, BlockError, block_matches, dependency_block, find_block,
                                  replace_block, rules_diagram)


def arrows(diagram):
    return [line.strip() for line in diagram.splitlines() if "-->" in line]


def box_ids(diagram):
    return re.findall(r"^\s*subgraph (\S+?)\[", diagram, flags=re.M)


def node_ids(diagram):
    return re.findall(r'^\s*(\S+?)\["', diagram, flags=re.M)


# --- the diagram -----------------------------------------------------------------------------------

def test_the_diagram_draws_every_watched_module_and_one_arrow_per_allowed_import():
    diagram = rules_diagram(("app.a", "app.b", "lib"), {"app.a": ["app.b", "lib"]})
    assert diagram.splitlines()[0] == "flowchart TD"
    assert arrows(diagram) == ["m_app.a --> m_app.b", "m_app.a --> m_lib"]
    # lib has no entry in the rules: it is still drawn, as a module that imports nothing.
    assert re.search(r'^\s*m_lib\["lib"\]$', diagram, flags=re.M)


def test_a_module_named_like_a_mermaid_keyword_gets_an_id_no_keyword_starts():
    # Mermaid reads graph.core, end or click as keywords when they open a node id; GitHub then draws nothing.
    universe = ("graph.core", "graph.io", "end", "click", "style.x")
    diagram = rules_diagram(universe, {"graph.core": ["graph.io", "click"], "end": ["style.x"]})
    ids = [i for i in node_ids(diagram) if i not in box_ids(diagram)]
    assert sorted(ids) == sorted("m_" + module for module in universe)
    assert arrows(diagram) == ["m_end --> m_style.x", "m_graph.core --> m_click",
                               "m_graph.core --> m_graph.io"]


def test_modules_of_one_package_share_a_box_and_a_lone_module_keeps_its_full_name():
    lines = [line.strip() for line in rules_diagram(("app.a", "app.b", "solo.x"), {}).splitlines()]
    boxes = [i for i, line in enumerate(lines) if line.startswith("subgraph ")]
    assert len(boxes) == 1 and lines[boxes[0]].endswith('["app"]')
    end = lines.index("end", boxes[0])
    assert lines[boxes[0] + 1:end] == ['m_app.a["a"]', 'm_app.b["b"]']
    assert lines.count("end") == 1 and 'm_solo.x["solo.x"]' in lines[end + 1:]


def test_a_box_id_never_equals_a_module_id():
    universe = ("app", "app.a", "app.b")
    diagram = rules_diagram(universe, {"app.a": ["app"]})
    (box,) = box_ids(diagram)
    assert box not in universe and box not in node_ids(diagram)[1:] and "m_app" in node_ids(diagram)


def test_a_private_module_is_outlined_dashed():
    diagram = rules_diagram(("pkg.pub", "pkg._priv"), {"pkg.pub": ["pkg._priv"]})
    assert re.search(r'^\s*m_pkg\._priv\["_priv"\]:::private$', diagram, flags=re.M)
    assert re.search(r'^\s*m_pkg\.pub\["pub"\]$', diagram, flags=re.M)
    classdefs = [line for line in diagram.splitlines() if line.strip().startswith("classDef")]
    assert len(classdefs) == 1 and "classDef private" in classdefs[0] and "stroke-dasharray" in classdefs[0]
    assert "classDef" not in rules_diagram(("pkg.pub", "pkg.__init__x"), {})


def test_the_diagram_is_the_same_whatever_order_the_rules_are_written_in():
    one = rules_diagram(("b.y", "a.x", "a.z"), {"a.x": ["b.y", "a.z"], "a.z": ["b.y"]})
    two = rules_diagram(("a.x", "a.z", "b.y"), {"a.z": ["b.y"], "a.x": ["a.z", "b.y"]})
    assert one == two


# --- the block -------------------------------------------------------------------------------------

UNIVERSE = ("app.a", "app.b")
RULES = {"app.a": ["app.b"]}
FILE = (f"# Architecture\n\n## Module map\n\nDrawn by the tool.\n\n{MAP_START}\n{MAP_END}\n\n"
        "## Patterns\n\nNone.\n")


def test_the_block_is_the_diagram_fenced_between_the_markers():
    block = dependency_block(UNIVERSE, RULES)
    lines = block.split("\n")
    assert lines[0] == MAP_START and lines[-1] == MAP_END and lines[1] == "```mermaid" and lines[-2] == "```"
    assert "python -m devteam architecture" in lines[2] and lines[2].startswith("%%")
    assert "\n".join(lines[3:-2]) == rules_diagram(UNIVERSE, RULES)
    assert "\r\n" in dependency_block(UNIVERSE, RULES, newline="\r\n")


def test_with_no_rules_the_block_is_the_two_markers_alone():
    assert dependency_block(UNIVERSE, {}) == f"{MAP_START}\n{MAP_END}"
    assert dependency_block(UNIVERSE, {}, newline="\r\n") == f"{MAP_START}\r\n{MAP_END}"
    assert dependency_block(UNIVERSE, {"app.a": [], "app.b": []}) != f"{MAP_START}\n{MAP_END}"   # rules


def test_replace_block_rewrites_only_between_the_markers():
    block = dependency_block(UNIVERSE, RULES)
    text = replace_block(FILE, block)
    assert text.startswith("# Architecture\n\n## Module map\n\nDrawn by the tool.\n\n" + block)
    assert text.endswith(block + "\n\n## Patterns\n\nNone.\n")
    assert replace_block(text, block) == text
    start, end = find_block(text)
    assert text[start:end] == block


def test_block_matches_folds_crlf_and_refuses_a_changed_arrow():
    block = dependency_block(UNIVERSE, RULES)
    text = replace_block(FILE, block)
    assert block_matches(text, block)
    assert block_matches(text.replace("\n", "\r\n"), block)
    assert not block_matches(FILE, block)
    assert not block_matches(text, dependency_block(UNIVERSE, {}))


@pytest.mark.parametrize("text, advice", [
    (f"{MAP_START}\nno end\n", "copy the ## Module map section"),
    (f"{MAP_START}\n{MAP_START}\n{MAP_END}\n", "keep one pair"),
    (f"{MAP_START}\n{MAP_END}\n{MAP_END}\n", "keep one pair"),
    (f"{MAP_END}\n{MAP_START}\n", "start marker above"),
    ("no markers at all\n", "copy the ## Module map section"),
], ids=["missing-end", "doubled-start", "doubled-end", "end-above-start", "none"])
def test_broken_markers_raise_a_block_error_naming_them_and_the_remedy(text, advice):
    with pytest.raises(BlockError, match="devteam:module-map") as raised:
        find_block(text)
    assert advice in str(raised.value)
    # Copying the section again would add a pair: only a missing marker is mended that way.
    assert ("copy" in str(raised.value)) == ("copy" in advice)
    with pytest.raises(BlockError):
        replace_block(text, dependency_block(UNIVERSE, RULES))
    with pytest.raises(BlockError):
        block_matches(text, dependency_block(UNIVERSE, RULES))
