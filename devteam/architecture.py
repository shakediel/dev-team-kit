"""The architecture file's module map: ``[map.may_import]`` drawn as Mermaid, between two markers.

The rules say which watched module may import which, as data; this draws them, so a reader sees the
repository's dependency direction at a glance instead of reading a table. The drawing is *generated*:
``python -m devteam architecture`` writes it into the architecture file, and ``check-all`` refuses a file
whose drawing no longer matches the rules. A hand-kept copy would drift from the rules on the first change
nobody redrew, and a stale picture of the structure is worse than none.

What the drawing shows:

* every watched module, and one arrow per import the rules allow;
* the modules of one package in a box, when the package holds two or more of them; a module alone in its
  package keeps its full name and no box;
* a private module (a name part starting with ``_``) outlined dashed.

With no rules there is nothing to draw, and the block is the two markers alone: a drawing of rules that no
longer exist would be the stale picture this module is here to prevent.

Every node's Mermaid id is the dev map's :func:`~devteam.devmap.mermaid_id`, labelled with the module's name,
so a module has the same id in both drawings and no Mermaid keyword can open it.

Pure, text in, text out, and deterministic: the same rules give the same bytes, so a diff in the block is a
change in the rules. It takes the universe and the rules as plain values; from the rest of the kit it takes
only the dev map's Mermaid header and node ids.
"""

from __future__ import annotations

from typing import Dict, List, Mapping, Sequence, Tuple

from devteam.devmap import MERMAID_HEADER, mermaid_id

MAP_START = "<!-- devteam:module-map:start -->"
MAP_END = "<!-- devteam:module-map:end -->"
_NOTE = ("%% Drawn by python -m devteam architecture from [map.may_import]: change the rules, then run it "
         "again.")
_INDENT = "    "
_ADVICE_MISSING = "copy the ## Module map section from the kit's templates/architecture.md"


class BlockError(ValueError):
    """The module map's markers are missing, doubled, or out of order."""


def _is_private(module: str) -> bool:
    return any(part.startswith("_") and not part.startswith("__") for part in module.split("."))


def _node(module: str, label: str) -> str:
    return f'{mermaid_id(module)}["{label}"]' + (":::private" if _is_private(module) else "")


def rules_diagram(universe: Sequence[str], may_import: Mapping[str, Sequence[str]]) -> str:
    """The Mermaid source for the rules: no fences, ``\\n``-joined, no trailing newline."""
    packages: Dict[str, List[str]] = {}
    for module in universe:
        packages.setdefault(module.rpartition(".")[0], []).append(module)
    boxed = {package: sorted(members) for package, members in packages.items()
             if package and len(members) > 1}
    in_box = {module for members in boxed.values() for module in members}

    # Boxes and lone modules, sorted together by name. A box's id starts with a digit, which no Python
    # module name can, so it never collides with a node's id (a package can be watched as well as its
    # children).
    entries = sorted([(package, "box") for package in boxed]
                     + [(module, "node") for module in universe if module not in in_box])
    numbers = {package: n for n, package in enumerate(sorted(boxed), start=1)}
    lines = [MERMAID_HEADER]
    for name, kind in entries:
        if kind == "node":
            lines.append(_INDENT + _node(name, name))
            continue
        lines.append(f'{_INDENT}subgraph 0pkg{numbers[name]}["{name}"]')
        lines += [_INDENT * 2 + _node(m, m[len(name) + 1:]) for m in boxed[name]]
        lines.append(_INDENT + "end")
    lines += [f"{_INDENT}{mermaid_id(source)} --> {mermaid_id(target)}"
              for source in sorted(may_import) for target in sorted(set(may_import[source]))]
    if any(_is_private(module) for module in universe):
        lines.append(f"{_INDENT}classDef private stroke-dasharray: 5 4")
    return "\n".join(lines)


def dependency_block(universe: Sequence[str], may_import: Mapping[str, Sequence[str]],
                     newline: str = "\n") -> str:
    """The whole block, markers included, joined with ``newline`` and with no trailing one. With no rules,
    the two markers alone."""
    if not may_import:
        return newline.join([MAP_START, MAP_END])
    return newline.join([MAP_START, "```mermaid", _NOTE, *rules_diagram(universe, may_import).split("\n"),
                         "```", MAP_END])


def find_block(text: str) -> Tuple[int, int]:
    """The block's start and end offsets in ``text``, markers included. The error names the remedy:
    copying the section mends a missing marker, and would add a third to a doubled one."""
    starts, ends = text.count(MAP_START), text.count(MAP_END)
    if starts != 1 or ends != 1:
        remedy = (_ADVICE_MISSING if 0 in (starts, ends) else
                  "keep one pair: a marker quoted anywhere else in the file counts too")
        raise BlockError(f"the module map needs one {MAP_START} line and one {MAP_END} line below it; "
                         f"found {starts} and {ends}; {remedy}")
    start, end = text.index(MAP_START), text.index(MAP_END)
    if end < start:
        raise BlockError(f"the module map's {MAP_END} line is above its {MAP_START} line; put the start "
                         f"marker above the end marker")
    return start, end + len(MAP_END)


def replace_block(text: str, block: str) -> str:
    """``text`` with its block replaced by ``block``; everything outside the markers is kept."""
    start, end = find_block(text)
    return text[:start] + block + text[end:]


def block_matches(text: str, block: str) -> bool:
    """Whether ``text``'s block is ``block``, line endings aside."""
    start, end = find_block(text)
    return text[start:end].replace("\r\n", "\n") == block.replace("\r\n", "\n")
